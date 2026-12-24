"""
Termiņa notikumi centrālajam reģistram (dokregistrs): TerminsNoteikts, TerminsPagarinats,
EskalacijaUzsakta, TerminsKavets ar Termins bloku (bez personas datiem).
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


async def submit_event(doc: dict, event_type: str, termins: dict) -> bool:
    did = doc.get("doc_did")
    if not did:
        return False
    from opendms.sdk_client import _request
    res = await _request("POST", f"/api/documents/{did}/events",
                         json_body={"eventType": event_type, "termins": termins},
                         include_error_payload=True)
    status = (res or {}).get("_meta", {}).get("status_code", 502)
    if status not in (200, 201):
        logger.info("reģistrs nepieņēma %s (%s): HTTP %s", event_type, did, status)
    reg = (res or {}).get("registry") or {}
    ok = status in (200, 201) and not reg.get("error")
    if ok and doc.get("id"):
        try:   # DVS notikumu atzīmē kā parakstītu un glabā VC kopiju (cilne "Audits")
            import json as _json
            from opendms.database import get_pool
            pool = await get_pool()
            await pool.execute(
                """UPDATE document_events SET vc_submitted = TRUE, vc_json = $3::jsonb
                    WHERE id = (SELECT id FROM document_events WHERE document_id = $1 AND event_type = $2
                                  AND NOT vc_submitted ORDER BY id DESC LIMIT 1)""",
                int(doc["id"]), event_type, _json.dumps(res.get("vc")) if res.get("vc") else None)
        except Exception as e:
            logger.info("termiņa notikumu neizdevās atzīmēt kā parakstītu: %s", e)
    return ok
