"""Partijas ievade — dokumentu kopa no mapes konektora.

E-pasts un tiešsaistes forma ienes pa vienam dokumentam tad, kad sūtītājs to
iedod. Partija ienes kopu, kas jau ir nolikta vienuviet, un izlaiž to cauri tam
pašam `service.ingest`, kas apkalpo pārējos kanālus — tātad reģistrācija,
klasifikācija un virzība notiek tieši tāpat, nevis pa savu ceļu.

IDEMPOTENCE. Ieraksta atsauce ir datnes **satura** jaucējsumma, ne nosaukums.
Partiju var palaist atkārtoti un papildināt: jau ievadītās datnes tiek atpazītas
un izlaistas. Tā pati datne ar citu nosaukumu nav jauns dokuments.

KĀPĒC NE AUTOMĀTISKI. Mape netiek aptaujāta pēc grafika. Partiju palaiž cilvēks,
redzot sarakstu un to, kas no tā jau ir sistēmā. Mape parasti ir kāda cita darba
izvads, un klusa automātiska ievade nozīmētu, ka lietvedībā parādās dokumenti,
par kuriem neviens nav pieņēmis lēmumu.
"""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Any, Optional

from opendms.connectors import get_driver
from opendms.connectors.secrets import get_secret
from opendms.database import get_pool
from opendms.intake import service

logger = logging.getLogger(__name__)

DRIVER_KIND = "file_store"
CHANNEL_KIND = "mape"

_MIME = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".rtf": "application/rtf",
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".xml": "application/xml",
    ".eml": "message/rfc822",
    ".edoc": "application/vnd.etsi.asic-e+zip",
    ".asice": "application/vnd.etsi.asic-e+zip",
}


def _mime(name: str) -> str:
    return _MIME.get(Path(name).suffix.lower(), "application/octet-stream")


def channel_id(connection_id: int) -> str:
    return f"mape:{connection_id}"


def _channel(row: dict) -> dict:
    """Kanāla apraksts ingest() vajadzībām. Apstiprinājums izslēgts: mapei nav
    sūtītāja, kam to nosūtīt."""
    return {
        "id": channel_id(row["id"]),
        "veids": CHANNEL_KIND,
        "nosaukums": row["name"],
        "apstiprinajums": {"ieslegts": False},
    }


def _config(row: dict) -> dict[str, Any]:
    import json
    cfg = row.get("config") or {}
    return json.loads(cfg) if isinstance(cfg, str) else dict(cfg)


async def _row(connection_id: int) -> Optional[dict]:
    pool = await get_pool()
    async with pool.acquire() as conn:
        r = await conn.fetchrow(
            "SELECT * FROM connections WHERE id = $1 AND kind = $2", connection_id, DRIVER_KIND)
    return dict(r) if r else None


async def sources() -> list[dict]:
    """Mapes konektori, ko var izvēlēties partijai."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, name, description, config, is_enabled, status, last_verified_at
               FROM connections WHERE kind = $1 ORDER BY name""", DRIVER_KIND)
    out = []
    for r in rows:
        cfg = _config(dict(r))
        out.append({
            "connection_id": r["id"],
            "nosaukums": r["name"],
            "apraksts": r["description"],
            "cels": cfg.get("path"),
            "ieslegts": r["is_enabled"],
            "statuss": r["status"],
            "parbaudits": r["last_verified_at"],
        })
    return out


async def _already(cid: str, hashes: list[str]) -> dict[str, dict]:
    if not hashes:
        return {}
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT i.external_ref, i.document_id, i.status, d.registration_number
               FROM intake_items i LEFT JOIN documents d ON d.id = i.document_id
               WHERE i.channel_id = $1
                 AND split_part(i.external_ref, ':', 1) = ANY($2::text[])
               ORDER BY i.id""", cid, hashes)
    # a file imported again as a new submission has the reference "<sha256>:<n>"; the latest import is shown
    out: dict[str, dict] = {}
    for r in rows:
        d = dict(r)
        h = d["external_ref"].split(":", 1)[0]
        d["reizes"] = out.get(h, {}).get("reizes", 0) + 1
        out[h] = d
    return out


async def listing(connection_id: int) -> dict[str, Any]:
    """Mapes saturs ar atzīmi, kas jau ir sistēmā."""
    row = await _row(connection_id)
    if row is None:
        return {"ok": False, "reason": "savienojums nav atrasts vai nav mapes konektors"}
    driver = get_driver(DRIVER_KIND)
    cfg = _config(row)
    res = await driver.invoke("list_files", cfg, await get_secret(row.get("secret_ref")),
                              {"with_digest": True}, {"source": "partija"})
    if not res.ok:
        return {"ok": False, "reason": res.reason}

    files = res.data.get("files", [])
    cid = channel_id(connection_id)
    seen = await _already(cid, [f["sha256"] for f in files if f.get("sha256")])
    items = []
    for f in files:
        prev = seen.get(f.get("sha256") or "")
        items.append({
            **f,
            "jau_ievadits": bool(prev),
            "dokumenta_id": (prev or {}).get("document_id"),
            "registracijas_nr": (prev or {}).get("registration_number"),
            "ievadits_reizes": (prev or {}).get("reizes", 0),
        })
    return {
        "ok": True,
        "connection_id": connection_id,
        "nosaukums": row["name"],
        "cels": res.data.get("path"),
        "kopa": len(items),
        "jauni": sum(1 for i in items if not i["jau_ievadits"] and not i.get("too_large")),
        "jau_ievaditi": sum(1 for i in items if i["jau_ievadits"]),
        "par_lieli": sum(1 for i in items if i.get("too_large")),
        "datnes": items,
    }


async def ingest_batch(connection_id: int, names: Optional[list[str]] = None,
                       limit: Optional[int] = None, as_new: bool = False,
                       extra: Optional[dict] = None) -> dict[str, Any]:
    """as_new: a file that is already in the system is imported again as a completely new submission
    (new registration number, full registration and routing). Used to test with the same set of files."""
    """Ievada partiju. `names` — tikai šīs datnes (relatīvais ceļš vai nosaukums)."""
    row = await _row(connection_id)
    if row is None:
        return {"ok": False, "reason": "savienojums nav atrasts vai nav mapes konektors"}
    if not row["is_enabled"]:
        return {"ok": False, "reason": "savienojums ir izslēgts"}

    driver = get_driver(DRIVER_KIND)
    cfg = _config(row)
    secret = await get_secret(row.get("secret_ref"))
    ch = _channel(row)
    prefix = str(cfg.get("batch_prefix") or "partija")

    index = await listing(connection_id)
    if not index.get("ok"):
        return index

    chosen = index["datnes"]
    if names:
        want = {str(n).strip() for n in names}
        chosen = [f for f in chosen if f["name"] in want or f["relative_path"] in want]
    chosen = [f for f in chosen if not f.get("too_large") and (as_new or not f["jau_ievadits"])]
    if limit:
        chosen = chosen[: int(limit)]

    results: list[dict[str, Any]] = []
    in_batch: dict[str, int] = {}          # identical files in one batch are separate submissions too
    for f in chosen:
        try:
            k = in_batch.get(f["sha256"], 0)
            in_batch[f["sha256"]] = k + 1
            n = int(f.get("ievadits_reizes") or 0) + k + 1
            ref = f"{f['sha256']}:{n}" if (f["jau_ievadits"] or k) else f["sha256"]
            got = await driver.invoke("fetch_file", cfg, secret,
                                      {"sha256": f["sha256"]}, {"source": "partija"})
            if not got.ok or not got.data.get("content_b64"):
                results.append({"datne": f["name"], "ok": False,
                                "iemesls": got.reason or "saturu neizdevās nolasīt"})
                continue
            data = base64.b64decode(got.data["content_b64"])
            r = await service.ingest(
                ch,
                external_ref=ref,
                sender={},
                subject=f["name"],
                body="",
                attachments=[{"file_name": f["name"], "mime_type": _mime(f["name"]), "data": data}],
                extra={**(extra or {}), "partija": {"prefikss": prefix, "savienojums": connection_id,
                                   "cels": f["relative_path"], "sha256": f["sha256"]}},
            )
            results.append({
                "datne": f["name"], "ok": True,
                "dokumenta_id": r.get("documentId"),
                "registracijas_nr": r.get("registrationNumber"),
                "dublikats": bool(r.get("dublikats")),
            })
        except Exception as exc:  # viena datne nedrīkst apturēt partiju
            logger.exception("partija %s: datne %s neizdevās", connection_id, f["name"])
            results.append({"datne": f["name"], "ok": False, "iemesls": str(exc)})

    ok = sum(1 for r in results if r["ok"])
    return {
        "ok": True,
        "connection_id": connection_id,
        "kanals": ch["id"],
        "izveleti": len(chosen),
        "ievaditi": ok,
        "neizdevas": len(results) - ok,
        "rezultati": results,
    }
