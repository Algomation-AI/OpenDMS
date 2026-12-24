"""ProcessGit access for the content settings screen.

Reads go through the repository archive (any branch), which the gateway already
allows for this host. Writes use the ProcessGit contents API with a separate
write token (OPENDMS_PROCESSGIT_WRITE_TOKEN), limited on the ProcessGit side to
the repositories this organisation's settings live in.

Drafts live on the branch DRAFT; publishing copies the changed files to main
in one commit per repository and removes the draft branch.
"""

from __future__ import annotations

import base64
import io
import logging
import ssl
import zipfile
from typing import Optional

import httpx

from opendms.config import get_settings

logger = logging.getLogger(__name__)

DRAFT = "melnraksts"
MAIN = "main"


class WriteNotConfigured(RuntimeError):
    pass


def _verify():
    s = get_settings()
    if s.processgit_ca_file:
        ctx = ssl.create_default_context()
        ctx.load_verify_locations(s.processgit_ca_file)
        return ctx
    return True


def _base() -> str:
    return get_settings().processgit_url.rstrip("/")


def _read_headers() -> dict:
    t = get_settings().processgit_token
    return {"Authorization": f"token {t}"} if t else {}


def _write_headers() -> dict:
    t = getattr(get_settings(), "processgit_write_token", None)
    if not t:
        raise WriteNotConfigured("Saglabāšana ProcessGit nav ieslēgta (nav rakstīšanas piekļuves).")
    return {"Authorization": f"token {t}", "Content-Type": "application/json"}


def write_enabled() -> bool:
    return bool(getattr(get_settings(), "processgit_write_token", None))


async def archive(repo: str, ref: str = MAIN) -> Optional[bytes]:
    """The repository at a branch as a zip; None if the branch does not exist."""
    async with httpx.AsyncClient(timeout=60.0, verify=_verify()) as c:
        r = await c.get(f"{_base()}/api/v1/repos/{repo}/archive/{ref}.zip", headers=_read_headers())
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.content


def files_of(zip_bytes: Optional[bytes]) -> dict[str, bytes]:
    """{path-in-repo: content} of an archive (the archive's top folder stripped)."""
    if not zip_bytes:
        return {}
    out = {}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as z:
        for n in z.namelist():
            if n.endswith("/"):
                continue
            out[n.split("/", 1)[-1]] = z.read(n)
    return out


async def read(repo: str, path: str, ref: str = MAIN) -> Optional[bytes]:
    return files_of(await archive(repo, ref)).get(path)


async def read_draft_or_main(repo: str, path: str) -> tuple[Optional[bytes], str]:
    """The file as the administrator sees it: from the draft if there is one, else from main."""
    draft = await archive(repo, DRAFT)
    if draft is not None:
        f = files_of(draft).get(path)
        if f is not None:
            return f, DRAFT
    return await read(repo, path, MAIN), MAIN


async def changed_files(repo: str) -> list[str]:
    """Paths that differ between the draft branch and main."""
    draft = await archive(repo, DRAFT)
    if draft is None:
        return []
    d, m = files_of(draft), files_of(await archive(repo, MAIN))
    return sorted(p for p in set(d) | set(m) if d.get(p) != m.get(p))


async def _sha(c: httpx.AsyncClient, repo: str, path: str, ref: str) -> Optional[str]:
    r = await c.get(f"{_base()}/api/v1/repos/{repo}/contents/{path}", params={"ref": ref}, headers=_write_headers())
    if r.status_code == 404:
        return None
    r.raise_for_status()
    return r.json().get("sha")


async def _ensure_draft(c: httpx.AsyncClient, repo: str) -> None:
    r = await c.get(f"{_base()}/api/v1/repos/{repo}/branches/{DRAFT}", headers=_write_headers())
    if r.status_code == 200:
        return
    r = await c.post(f"{_base()}/api/v1/repos/{repo}/branches", headers=_write_headers(),
                     json={"new_branch_name": DRAFT, "old_ref_name": MAIN})
    r.raise_for_status()


async def commit(repo: str, files: dict[str, Optional[bytes]], message: str, author: dict, branch: str = DRAFT) -> str:
    """Write several files in one commit on a branch (the draft unless told otherwise)."""
    async with httpx.AsyncClient(timeout=60.0, verify=_verify()) as c:
        if branch == DRAFT:
            await _ensure_draft(c, repo)
        ops = []
        for path, content in files.items():
            sha = await _sha(c, repo, path, branch)
            if content is None:                      # remove the file from this branch
                if sha:
                    ops.append({"operation": "delete", "path": path, "sha": sha})
                continue
            op = {"operation": "update" if sha else "create", "path": path,
                  "content": base64.b64encode(content).decode()}
            if sha:
                op["sha"] = sha
            ops.append(op)
        if not ops:
            return ""
        r = await c.post(f"{_base()}/api/v1/repos/{repo}/contents", headers=_write_headers(),
                         json={"branch": branch, "message": message, "files": ops,
                               "author": author, "committer": author})
        if r.status_code >= 400:
            raise RuntimeError(f"ProcessGit nepieņēma izmaiņas ({r.status_code}): {r.text[:300]}")
        return (r.json().get("commit") or {}).get("sha", "")


async def publish(repo: str, message: str, author: dict) -> Optional[str]:
    """Copy the draft's changed files to main in one commit. Afterwards the draft equals main."""
    paths = await changed_files(repo)
    if not paths:
        return None
    draft = files_of(await archive(repo, DRAFT))
    return await commit(repo, {p: draft.get(p) for p in paths}, message, author, branch=MAIN)


async def discard(repo: str, author: Optional[dict] = None) -> None:
    """Throw the draft away: put main's version of every changed file back on the draft branch."""
    paths = await changed_files(repo)
    if not paths:
        return
    main = files_of(await archive(repo, MAIN))
    await commit(repo, {p: main.get(p) for p in paths}, "Melnraksts atmests",
                 author or {"name": "OpenDMS", "email": "opendms@localhost"}, branch=DRAFT)
