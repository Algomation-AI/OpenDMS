"""
Iestādes lietvedības soļu parakstīšana (DID/VC).

Katru būtisku DVS notikumu (saņemts, reģistrēts, nodots izskatīšanai, lēmums, vīza,
paraksts DVS, rezolūcija, pārsūtīšana) iestādes VeriDocs SDK paraksta ar iestādes
atslēgu (did:web:<iestāde>#key-1) un nodod centrālajam reģistram (dokregistrs) kā
notikumu ar aprite.xml nosaukumu. Prasībā ir tikai fakti bez personas datiem:
struktūrvienība, lēmums, numurs, kanāls, laiks, datņu SHA-256.

Parakstītā VC kopija paliek DVS (document_events.vc_json), lai DVS pati var pierādīt
savu vēsturi. Darbojas fonā: ik minūti paraksta vēl neparakstītos notikumus.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# DVS notikums -> reģistra (aprite.xml) notikuma tips
MAP = {
    "DocumentReceived": "DokumentsSanemts",
    "DokumentsRegistrets": "DokumentsRegistrets",
    "uapf.review.requested": "DokumentsIzskatisana",
    "uapf.review.decided": "DokumentsLemums",
    "Vizets": "DokumentsVizets",
    "ParakstitsDVS": "DokumentsParakstits",
    "Rezolucija": "DokumentsLemums",
    "ForwardingRequested": "DokumentsParsutits",
}
_failed: dict[int, str] = {}      # notikuma id -> pēdējā kļūda (atkārto pēc restartēšanas)


def _iso(v) -> str:
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).isoformat()
    return str(v or "")


def claims(ev: dict) -> dict:
    """Tikai nepersoniski fakti. Vārdus, e-pastus un brīvo tekstu neiekļauj."""
    d = ev.get("details") or {}
    if isinstance(d, str):
        d = json.loads(d or "{}")
    t = ev["event_type"]
    n = {"notikumaLaiks": _iso(ev.get("created_at")), "dvsNotikums": ev.get("std_id") or f"DVS-{ev['id']}"}
    if t == "DocumentReceived":
        k = (d.get("veids") or str(d.get("kanals") or "").split(":")[0]).strip()
        if k: n["kanals"] = k
    elif t == "DokumentsRegistrets":
        if d.get("registration_number"): n["registracijasNumurs"] = d["registration_number"]
    elif t in ("uapf.review.requested", "uapf.review.decided"):
        p = d.get("proposal") or {}
        dept = d.get("department") or p.get("department")
        if dept: n["strukturvieniba"] = dept
        if d.get("role") or p.get("role"): n["loma"] = d.get("role") or p.get("role")
        if t == "uapf.review.decided" and d.get("status"): n["lemums"] = d["status"]
    elif t in ("Vizets", "Rezolucija", "ParakstitsDVS"):
        per = d.get("persona") or {}
        if per.get("strukturvieniba"): n["strukturvieniba"] = per["strukturvieniba"]
        if "agent" in str(per.get("lietotajaId", "")): n["izpilditajaVeids"] = "MIAgents"
        if d.get("rezultats"): n["lemums"] = d["rezultats"]
        if t == "Rezolucija": n["veids"] = "rezolucija"; n["uzdevumi"] = len(d.get("uzdevumi") or [])
        if t == "ParakstitsDVS":
            n["datnuSha256"] = [f.get("sha256") for f in d.get("datnes") or [] if f.get("sha256")]
            n["parakstaVeids"] = "DVS apstiprinājums (OIDC), nav drošs e-paraksts"
    elif t == "ForwardingRequested":
        if d.get("adresats"): n["adresats"] = d["adresats"]
        if d.get("iemesls"): n["iemesls"] = d["iemesls"]
    return n


async def sign_pending(limit: int = 50) -> dict:
    from opendms.database import get_pool
    from opendms.sdk_client import _request
    pool = await get_pool()
    rows = await pool.fetch(
        """SELECT e.id, e.event_type, e.details, e.created_at, e.std_id, d.doc_did
             FROM document_events e JOIN documents d ON d.id = e.document_id
            WHERE e.event_type = ANY($1::text[]) AND NOT e.vc_submitted
              AND d.doc_did LIKE 'did:web:%' AND NOT (e.id = ANY($2::bigint[]))
            ORDER BY e.id LIMIT $3""",
        list(MAP), list(_failed), limit)
    ok = fail = 0
    for r in rows:
        ev = dict(r)
        res = await _request("POST", f"/api/documents/{ev['doc_did']}/events",
                             json_body={"eventType": MAP[ev["event_type"]], "notikums": claims(ev)},
                             include_error_payload=True)
        status = (res or {}).get("_meta", {}).get("status_code", 502)
        reg = (res or {}).get("registry") or {}
        if status in (200, 201) and res.get("vc") and not reg.get("error"):
            await pool.execute("UPDATE document_events SET vc_submitted = TRUE, vc_json = $1::jsonb WHERE id = $2",
                               json.dumps(res["vc"]), ev["id"])
            ok += 1
        else:
            _failed[ev["id"]] = str(reg.get("error") or (res or {}).get("detail") or status)[:300]
            fail += 1
            logger.info("parakstīšana neizdevās (notikums %s, %s): %s", ev["id"], ev["event_type"], _failed[ev["id"]])
    return {"parakstiti": ok, "neizdevas": fail, "atlikusi": len(rows) - ok - fail}


async def run_forever(interval: int = 60) -> None:
    await asyncio.sleep(20)
    while True:
        try:
            r = await sign_pending()
            if r["parakstiti"] or r["neizdevas"]:
                logger.info("iestādes paraksti: %s", r)
        except asyncio.CancelledError:
            raise
        except Exception as e:     # nekad neaptur API
            logger.warning("parakstīšanas cikls: %s", e)
        await asyncio.sleep(interval)
