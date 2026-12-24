"""Manuāla klasificēšana reģistrācijas procesā.

Ja reģistrācijas lēmumu tabula dokumenta veidu un nomenklatūras lietu nenosaka (jaklasifice = true),
process apstājas lietotāja uzdevumā KlasificetManuali. Lietvedis izvēlas lietu no aktīvās apstiprinātās
lietu klasifikācijas shēmas un dokumenta veidu no dokumentu veidu klasifikatora; process turpinās ar
šīm vērtībām (virsraksts, identifikators, pakotne, lieta). Lieta netiek piešķirta pēc noklusējuma:
lietā ievieto tikai pēc satura atbilstošus dokumentus (MK 282 21. p.), lietas veido pēc klasifikācijas
shēmas (31. p.).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from opendms.database import get_pool

RIGA = ZoneInfo("Europe/Riga")
# Dokumentu veidu klasifikators vienotajā formātā (dvs/klasifikatoru-standarts), iestādes ProcessGit repozitorijā.
DOC_TYPES_REF = "example/temu-klasifikators/dvs/dokumentu-veidi.xml"


class ClassifyError(Exception):
    pass


def _meta(v) -> dict:
    if isinstance(v, str):
        try:
            return json.loads(v or "{}")
        except ValueError:
            return {}
    return dict(v or {})


async def request(document_id: int, session_id: str, step_id: str, inp: dict) -> dict:
    """task.request@1 — reģistrācijas process gaida, kamēr cilvēks klasificē dokumentu."""
    task = {"status": "gaida", "sessionId": session_id, "stepId": step_id,
            "requestedAt": datetime.now(timezone.utc).isoformat(),
            "ievade": {"ienakosaDokumentaTips": inp.get("ienakosaDokumentaTips")}}
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                           json.dumps({"klasifikacija": task}), int(document_id))
        await conn.execute(
            """INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
               VALUES ($1, 'KlasifikacijaNepieciesama', NULL, FALSE, $2)""",
            int(document_id), json.dumps({"iemesls": "Reģistrācijas noteikumi nenosaka dokumenta veidu un lietu",
                                          "sesija": session_id}))
    return {"output": {"status": "pending", "reviewTaskId": f"{session_id}:{step_id}"}}


async def _doc_types() -> list[dict]:
    from opendms.uapf.learning import classifier_entries, fetch_file
    k = classifier_entries(await fetch_file(DOC_TYPES_REF))
    return [{"kods": c, "nosaukums": e["nosaukums"]} for c, e in k["vienibas"].items() if e.get("izvelams")]


async def _entries(org_id: int, year: int) -> tuple[Optional[dict], list[dict]]:
    from opendms.archive.scheme import active_scheme
    s = await active_scheme(org_id, date(year, 6, 30))
    if not s:
        return None, []
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT idx, name, retention_kind, retention_years, retention_text, disposition FROM scheme_entries
                WHERE scheme_id = $1 AND kind = 'lieta' ORDER BY sort_order, idx""", s["id"])
    return dict(s), [dict(r) for r in rows]


async def _load(doc_id: int) -> dict:
    pool = await get_pool()
    async with pool.acquire() as conn:
        d = await conn.fetchrow("SELECT id, org_id, created_at, metadata FROM documents WHERE id = $1", doc_id)
    if not d:
        raise ClassifyError("Dokuments nav atrasts")
    return dict(d) | {"metadata": _meta(d["metadata"])}


async def options(org: dict, doc_id: int) -> dict:
    d = await _load(doc_id)
    task = d["metadata"].get("klasifikacija")
    out = {"uzdevums": task}
    if not task or task.get("status") != "gaida":
        return out
    year = d["created_at"].astimezone(RIGA).year
    s, entries = await _entries(org["id"], year)
    out["shema"] = {"id": s["id"], "nosaukums": s.get("title"), "versija": s.get("version"), "statuss": s.get("status")} if s else None
    out["gads"] = year
    out["lietas"] = entries
    try:
        out["veidi"] = await _doc_types()
    except Exception as e:   # klasifikators nav pieejams — lietotājs to redz, nevis tukšu sarakstu
        out["veidi"] = []
        out["veiduKluda"] = str(e)[:200]
    return out


async def decide(org: dict, doc_id: int, idx: str, type_code: str, who: str, actor_id: Optional[int]) -> dict:
    from opendms.archive import engine as eng
    d = await _load(doc_id)
    task = d["metadata"].get("klasifikacija") or {}
    if task.get("status") != "gaida":
        raise ClassifyError("Dokuments negaida klasificēšanu")
    year = d["created_at"].astimezone(RIGA).year
    s, entries = await _entries(org["id"], year)
    if not s:
        raise ClassifyError(f"{year}. gadam nav apstiprinātas lietu klasifikācijas shēmas")
    entry = next((e for e in entries if e["idx"] == idx), None)
    if not entry:
        raise ClassifyError(f"Lieta {idx!r} nav {year}. gada klasifikācijas shēmā")
    dtype = next((t for t in await _doc_types() if t["kods"] == type_code), None)
    if not dtype:
        raise ClassifyError(f"Dokumenta veids {type_code!r} nav dokumentu veidu klasifikatorā")
    output = {"jaklasifice": False, "decision": "klasificets", "klasificeja": who,
              "lietasIndekss": entry["idx"], "lietasNosaukums": entry["name"],
              "dokumentaVeidaKods": dtype["kods"], "dokumentaVeidaNosaukums": dtype["nosaukums"]}
    task = {**task, "status": "klasificets", "decidedBy": who, "decidedAt": datetime.now(timezone.utc).isoformat(),
            "lietasIndekss": entry["idx"], "dokumentaVeidaKods": dtype["kods"]}
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                           json.dumps({"klasifikacija": task}), doc_id)
        await conn.execute(
            """INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
               VALUES ($1, 'KlasificetsManuali', $2, FALSE, $3)""",
            doc_id, actor_id, json.dumps({"kas": who, "lietasIndekss": entry["idx"], "lieta": entry["name"],
                                          "dokumentaVeids": dtype["kods"], "shema": s["id"]}))
    try:
        r = await eng.resume(task["sessionId"], output)
    except RuntimeError as e:
        task["status"] = "kluda"; task["kluda"] = str(e)[:400]
        async with pool.acquire() as conn:
            await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                               json.dumps({"klasifikacija": task}), doc_id)
        raise ClassifyError(f"Process netika turpināts: {e}")
    return {"klasifikacija": task, "process": r}
