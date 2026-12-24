"""
Bridge — fires UAPF processes in response to OpenDMS document lifecycle events.

Public API:
  - on_document_event(event_type, doc_id) — call this from documents.py
    after a lifecycle transition succeeds. Looks up matching triggers and
    dispatches each to uapf-engine in the background.
"""

import asyncio
import json
import logging
from typing import Optional

from opendms.config import get_settings
from opendms.database import get_pool
from opendms.uapf.client import UapfClient
from opendms.uapf.manifest import build_host_manifest
from opendms.uapf.triggers import find_matching_triggers

logger = logging.getLogger(__name__)


async def on_document_event(event_type: str, doc_id: int,
                            exclude_package: Optional[str] = None,
                            source_package: Optional[str] = None) -> None:
    """
    Hook called after a document lifecycle transition succeeds.

    event_type: one of "document.created", "document.received", "document.assigned"
                 (mirrors the values stored in process_triggers.trigger_event)
    doc_id:     the affected document's primary key
    """
    s = get_settings()
    if not s.uapf_enabled:
        return

    pool = await get_pool()
    async with pool.acquire() as conn:
        doc_row = await conn.fetchrow(
            """SELECT id, doc_did, title, registration_number, status, org_id,
                      register_id, classification_id, metadata
                 FROM documents WHERE id = $1""",
            doc_id,
        )
    if not doc_row:
        logger.warning("on_document_event: document %s not found", doc_id)
        return

    document = dict(doc_row)
    if isinstance(document.get("metadata"), (str, bytes)):
        try:
            document["metadata"] = json.loads(document["metadata"])
        except Exception:
            document["metadata"] = {}

    # The process that just finished, so a trigger can say "after package X"
    # (match_condition {"source_package": "..."}).
    document["source_package"] = source_package
    triggers = await find_matching_triggers(event_type, document)
    # A process finishing must not re-start itself (e.g. approval → decided).
    if exclude_package:
        triggers = [t for t in triggers if t["package_id"] != exclude_package]
    if not triggers:
        return

    logger.info(
        "UAPF: %s on doc %s matched %d trigger(s): %s",
        event_type, doc_id, len(triggers),
        [t["name"] for t in triggers],
    )

    # Dispatch each matching trigger as a background task so the originating
    # HTTP request is not blocked on uapf-engine round-trips.
    for trigger in triggers:
        asyncio.create_task(_dispatch_trigger(trigger, document))


async def abort_open_sessions(document_id: int, package_id: str, reason: str) -> int:
    """Close a document's earlier runs of one package that still wait (e.g. before routing it again).
    The engine may no longer hold an old session (restart); the record is closed either way."""
    from opendms.database import get_pool
    s = get_settings()
    client = UapfClient(s.uapf_engine_url, s.uapf_engine_auth_token)
    pool = await get_pool()
    async with pool.acquire() as c:
        rows = await c.fetch("""SELECT session_id FROM uapf_sessions
                                 WHERE document_id=$1 AND package_id=$2 AND state IN ('suspended','running')""",
                             int(document_id), package_id)
    n = 0
    for r in rows:
        try:
            await client.abort_session(r["session_id"], reason)
        except Exception as e:
            logger.warning("abort %s: %s", r["session_id"], e)
        async with pool.acquire() as c:
            await c.execute("""UPDATE uapf_sessions SET state='aborted', error_message=$2, completed_at=NOW()
                                WHERE session_id=$1""", r["session_id"], reason[:200])
        n += 1
    return n


# Queue per process package: a batch of documents must not start every AI-heavy process at once
# (they all wait for the same LLM gateway and time out). Waiting runs show as "Rindā".
_SEMS: dict[str, "asyncio.Semaphore"] = {}


def _sem(package_id: str) -> "asyncio.Semaphore":
    import os as _os
    if package_id not in _SEMS:
        _SEMS[package_id] = asyncio.Semaphore(max(1, int(_os.environ.get("OPENDMS_PROCESS_CONCURRENCY", "4"))))
    return _SEMS[package_id]


async def _dispatch_trigger(trigger: dict, document: dict) -> None:
    """Invoke uapf-engine for one trigger, at most OPENDMS_PROCESS_CONCURRENCY per package at a time."""
    from opendms.uapf import runs as _runs
    sem = _sem(trigger["package_id"])
    if sem.locked():
        await _runs.queue([document["id"]], trigger["package_id"], trigger.get("name"), "process", None)
    async with sem:
        await _dispatch_trigger_now(trigger, document)


async def _dispatch_trigger_now(trigger: dict, document: dict) -> None:
    """Invoke uapf-engine for one trigger. Persists session record + errors."""
    s = get_settings()
    client = UapfClient(s.uapf_engine_url, s.uapf_engine_auth_token)

    input_payload = {
        "documentId": document["id"],
        "documentDid": document.get("doc_did"),
        "title": document.get("title"),
        "registrationNumber": document.get("registration_number"),
    }
    # Chaining: a process started after another one gets that one's decisions
    # (e.g. P2 response draft starts from the approved P1 outcome/topic).
    prev = (document.get("metadata") or {}).get("uapf_result") or {}
    from opendms.uapf.handlers import PROCESS_RESULT_KEYS
    for k in PROCESS_RESULT_KEYS:
        if prev.get(k) is not None and k not in ("decision", "comment"):
            input_payload.setdefault(k, prev[k])

    from opendms.uapf import runs as _runs
    run_id = await _runs.start(document["id"], trigger["package_id"], trigger.get("name"))
    if run_id:
        input_payload["procesaGaita"] = run_id      # lets capability calls bind the engine session to this run
    session_id = None
    state = "starting"
    output = None
    error = None

    try:
        result = await client.start_session(
            package_id=trigger["package_id"],
            process_id=trigger["process_id"],
            input_payload=input_payload,
            host_manifest=build_host_manifest(),
            package_version=trigger.get("package_version"),
        )
        session_id = result.get("sessionId")
        state = result.get("state", "unknown")
        output = result.get("output")
        logger.info(
            "UAPF session %s state=%s for trigger %s on doc %s",
            session_id, state, trigger["name"], document["id"],
        )
    except Exception as e:
        state = "failed"
        error = str(e)
        logger.exception(
            "UAPF start-session failed for trigger %s on doc %s",
            trigger["name"], document["id"],
        )

    await _runs.finish(run_id, session_id, state, error, document["id"])

    # Persist whatever we know about the session
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """INSERT INTO uapf_sessions
                 (session_id, document_id, trigger_id, package_id, process_id,
                  state, input_payload, output_payload, error_message,
                  completed_at)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,
                       CASE WHEN $6 IN ('completed','failed','aborted') THEN NOW() ELSE NULL END)
               ON CONFLICT (session_id) DO UPDATE SET
                 state = EXCLUDED.state,
                 trigger_id = EXCLUDED.trigger_id,
                 package_id = EXCLUDED.package_id,
                 process_id = EXCLUDED.process_id,
                 output_payload = EXCLUDED.output_payload,
                 error_message = EXCLUDED.error_message,
                 completed_at = CASE WHEN EXCLUDED.state IN ('completed','failed','aborted')
                                     THEN NOW() ELSE uapf_sessions.completed_at END""",
            session_id or f"sess_pending_{document['id']}",
            document["id"],
            trigger["id"],
            trigger["package_id"],
            trigger["process_id"],
            state,
            json.dumps(input_payload),
            json.dumps(output) if output is not None else None,
            error,
        )
