"""Failu mape — dokumentu partija no mapes.

Trešais ievades ceļš blakus e-pastam un tiešsaistes formai. E-pasts un forma
ienes pa vienam dokumentam tad, kad sūtītājs to iedod; šis konektors ienes kopu,
kas jau ir nolikta vienuviet — testa kopu, skenēšanas izvadi, pārņemtu arhīvu —
un ļauj to ievadīt ar kopīgu partijas identifikatoru, lai rezultātus pēc tam var
atskaitīt kopā.

ROBEŽA, KAS NAV IZVĒLE. Mapes ceļš nāk no GUI, tāpēc bez ierobežojuma šis
konektors būtu patvaļīga servera datņu lasīšana caur tīmekļa saskarni. Ceļam
jābūt zem kādas no saknēm, ko nosaka vide (OPENDMS_FILE_STORE_ROOTS, pēc
noklusējuma /data/ievade). Sakne ir izvietojuma lēmums, nevis lietotāja; GUI to
nevar paplašināt.

DUBLIKĀTI. Datni identificē satura jaucējsumma, ne nosaukums. Tā pati datne ar
citu nosaukumu ir tas pats dokuments, un divas reizes ievadīta partija neizveido
divas lietas. Nosaukums paliek metadatos, bet neizšķir.
"""

from __future__ import annotations

import base64
import fnmatch
import hashlib
import os
from pathlib import Path
from typing import Any, Iterator

from opendms.connectors.base import Field, Operation, Result, missing_fields

KIND = "file_store"
DISPLAY_NAME = "Failu mape"
IMPLEMENTED = True
SUMMARY = "Dokumentu kopa no mapes — saraksts, satura izgūšana un ievade ar dokumentu kopas identifikatoru."

_DEFAULT_ROOTS = "/data/ievade"
_DEFAULT_PATTERN = "*.docx,*.doc,*.odt,*.rtf,*.pdf,*.txt,*.eml"
_DEFAULT_MAX_MB = 25
_INLINE_LIMIT_MB = 8

CONFIG_FIELDS = (
    Field("protocol", "Protokols", kind="select", choices=("local",),
          help="Pagaidām tikai mape, kas konteinerim ir piemontēta. SMB, WebDAV "
               "un S3 pievienojami te, nemainot pārējo saskarni."),
    Field("path", "Mapes ceļš", placeholder="/data/ievade/tb-testa-kopa",
          help="Jābūt zem atļautās saknes (OPENDMS_FILE_STORE_ROOTS)."),
    Field("pattern", "Datņu maska", required=False, placeholder=_DEFAULT_PATTERN,
          help="Vairākas maskas atdala ar komatu. Tukšs — noklusējuma saraksts."),
    Field("recursive", "Arī apakšmapes", required=False, kind="bool"),
    Field("max_mb", "Lielākā datne (MB)", required=False, kind="number",
          placeholder=str(_DEFAULT_MAX_MB),
          help="Lielākas datnes sarakstā paliek, bet atzīmētas kā par lielu."),
    Field("batch_prefix", "Dokumentu kopas prefikss", required=False, placeholder="partija",
          help="Ar to sākas dokumentu kopas identifikators ievades ierakstos."),
)

SECRET_FIELDS: tuple[Field, ...] = ()

OPERATIONS = (
    Operation("list_files", "connector/mape.list-files",
              "Uzskaitīt mapes datnes ar izmēru un satura jaucējsummu.",
              direction="inbound"),
    Operation("fetch_file", "connector/mape.fetch-file",
              "Izgūt vienas datnes saturu pēc tās jaucējsummas vai ceļa.",
              direction="inbound"),
)

SPEC: tuple[str, ...] = ()


# --- robežas ---------------------------------------------------------------

def _roots() -> list[Path]:
    raw = os.environ.get("OPENDMS_FILE_STORE_ROOTS", _DEFAULT_ROOTS)
    out: list[Path] = []
    for part in raw.split(":"):
        part = part.strip()
        if part:
            try:
                out.append(Path(part).resolve())
            except OSError:
                continue
    return out


def _resolve(raw: str) -> tuple[Path | None, str]:
    """Atgriež (ceļš, kļūda). Ceļš ir None, ja tas ir ārpus atļautās saknes."""
    if not str(raw or "").strip():
        return None, "mapes ceļš nav norādīts"
    try:
        p = Path(str(raw).strip()).resolve()
    except OSError as exc:
        return None, f"ceļu nevar atrisināt: {exc}"
    roots = _roots()
    if not any(p == r or r in p.parents for r in roots):
        allowed = ", ".join(str(r) for r in roots) or "(nav)"
        return None, f"ceļš ir ārpus atļautās saknes; atļauts zem: {allowed}"
    return p, ""


def _masks(config: dict) -> list[str]:
    raw = str(config.get("pattern") or "").strip() or _DEFAULT_PATTERN
    return [m.strip() for m in raw.split(",") if m.strip()]


def _matches(name: str, masks: list[str]) -> bool:
    low = name.lower()
    return any(fnmatch.fnmatch(low, m.lower()) for m in masks)


def _max_bytes(config: dict) -> int:
    try:
        mb = float(config.get("max_mb") or _DEFAULT_MAX_MB)
    except (TypeError, ValueError):
        mb = _DEFAULT_MAX_MB
    return int(mb * 1024 * 1024)


def _truthy(value: Any) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "ja", "jā", "on")


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest()


def _walk(base: Path, masks: list[str], recursive: bool) -> Iterator[Path]:
    it = base.rglob("*") if recursive else base.glob("*")
    for p in sorted(it):
        if p.is_file() and not p.name.startswith(".") and _matches(p.name, masks):
            yield p


def _entry(p: Path, base: Path, max_bytes: int, with_digest: bool) -> dict[str, Any]:
    size = p.stat().st_size
    item: dict[str, Any] = {
        "name": p.name,
        "relative_path": str(p.relative_to(base)),
        "path": str(p),
        "size": size,
        "too_large": size > max_bytes,
    }
    if with_digest and size <= max_bytes:
        item["sha256"] = _digest(p)
    return item


# --- draivera saskarne -----------------------------------------------------

async def test(config: dict, secret: dict) -> Result:
    missing = missing_fields(CONFIG_FIELDS, config)
    if missing:
        return Result.fail("trūkst obligāto lauku: " + ", ".join(missing))

    protocol = str(config.get("protocol") or "local").strip()
    if protocol != "local":
        return Result.fail(f"protokols {protocol} vēl nav ieviests; pagaidām tikai local")

    base, err = _resolve(config.get("path", ""))
    if base is None:
        return Result.fail(err)
    if not base.exists():
        return Result.fail(f"mape neeksistē: {base}")
    if not base.is_dir():
        return Result.fail(f"ceļš nav mape: {base}")
    if not os.access(base, os.R_OK | os.X_OK):
        return Result.fail(f"mape nav nolasāma: {base}")

    masks = _masks(config)
    recursive = _truthy(config.get("recursive"))
    max_bytes = _max_bytes(config)
    names: list[str] = []
    total = 0
    oversize = 0
    for p in _walk(base, masks, recursive):
        size = p.stat().st_size
        total += size
        if size > max_bytes:
            oversize += 1
        if len(names) < 5:
            names.append(p.name)
    count = sum(1 for _ in _walk(base, masks, recursive))
    return Result.good(
        path=str(base),
        files=count,
        bytes=total,
        oversize=oversize,
        sample=names,
        masks=masks,
        recursive=recursive,
    )


async def invoke(operation: str, config: dict, secret: dict, inputs: dict, ctx: dict) -> Result:
    base, err = _resolve(config.get("path", ""))
    if base is None:
        return Result.fail(err)
    if not base.is_dir():
        return Result.fail(f"mape nav pieejama: {base}")

    masks = _masks(config)
    recursive = _truthy(config.get("recursive"))
    max_bytes = _max_bytes(config)

    if operation == "list_files":
        with_digest = _truthy(inputs.get("with_digest", True)) or inputs.get("with_digest") is None
        items = [_entry(p, base, max_bytes, with_digest) for p in _walk(base, masks, recursive)]
        return Result.good(
            path=str(base),
            count=len(items),
            files=items,
            batch_prefix=str(config.get("batch_prefix") or "partija"),
        )

    if operation == "fetch_file":
        want_hash = str(inputs.get("sha256") or "").strip().lower()
        want_rel = str(inputs.get("relative_path") or inputs.get("name") or "").strip()
        if not want_hash and not want_rel:
            return Result.fail("jānorāda sha256 vai relative_path")
        for p in _walk(base, masks, recursive):
            size = p.stat().st_size
            if size > max_bytes:
                continue
            if want_rel and str(p.relative_to(base)) != want_rel and p.name != want_rel:
                continue
            digest = _digest(p)
            if want_hash and digest != want_hash:
                continue
            data: dict[str, Any] = {
                "name": p.name,
                "relative_path": str(p.relative_to(base)),
                "path": str(p),
                "size": size,
                "sha256": digest,
            }
            if size <= _INLINE_LIMIT_MB * 1024 * 1024:
                data["content_b64"] = base64.b64encode(p.read_bytes()).decode("ascii")
            else:
                data["content_b64"] = None
                data["note"] = "datne par lielu iekļaušanai atbildē; izmantojiet path"
            return Result.good(**data)
        return Result.fail("datne mapē nav atrasta")

    return Result.fail(f"nezināma darbība: {operation}")
