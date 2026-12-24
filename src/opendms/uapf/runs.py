"""Procesu gaita — what is running on which document, which step it is on, and the result.

One row per process run (one trigger on one document). Rows are created when a run is
queued or starts, bound to the engine session by the first capability call (the run id
travels in the process variables as `procesaGaita`), moved along by the engine's audit
events (step entered, waiting for a person, completed, failed) and closed when the
host learns the outcome. The UI polls GET /api/procesi/gaita.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

from opendms.database import get_pool

logger = logging.getLogger(__name__)
# the process whose result is shown for a document (routing)
_MAIN = os.environ.get("OPENDMS_SATURS_PACKAGE", "lv.example.iesnieguma-virzisana")
_ready = False

STATE = {"completed": "pabeigts", "suspended": "gaida-cilveku", "failed": "kluda", "aborted": "kluda"}
RESULT_KEYS = ("kods", "kodaNosaukums", "visiKodi", "department", "vieniba", "priority", "responseDays",
               "outcome", "iesniegumaVeids", "virzibasPamats", "klasifikacijasIndekss", "klasifikacijasNosaukums")


async def _schema(conn) -> None:
    global _ready
    if _ready:
        return
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS process_runs (
            id BIGSERIAL PRIMARY KEY,
            document_id BIGINT REFERENCES documents(id) ON DELETE CASCADE,
            package_id TEXT NOT NULL,
            name TEXT,
            kind TEXT,
            session_id TEXT,
            state TEXT NOT NULL DEFAULT 'gaida',
            step TEXT,
            steps INT NOT NULL DEFAULT 0,
            waiting_for TEXT,
            result JSONB,
            error TEXT,
            created_by BIGINT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at TIMESTAMPTZ,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            finished_at TIMESTAMPTZ
        );
        CREATE INDEX IF NOT EXISTS process_runs_recent ON process_runs (updated_at DESC);
        CREATE INDEX IF NOT EXISTS process_runs_session ON process_runs (session_id);
        CREATE INDEX IF NOT EXISTS process_runs_doc ON process_runs (document_id, created_at DESC);
    """)
    _ready = True


async def queue(document_ids: list[int], package_id: str, name: str, kind: str, user_id: Optional[int]) -> None:
    """Show runs as waiting before they start (a batch is worked through a few at a time)."""
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            await _schema(c)
            for d in document_ids:
                # one waiting entry per document and process
                await c.execute("""INSERT INTO process_runs (document_id, package_id, name, kind, created_by)
                                   SELECT $1,$2,$3,$4,$5
                                    WHERE NOT EXISTS (SELECT 1 FROM process_runs
                                                       WHERE document_id=$1 AND package_id=$2 AND state='gaida')""",
                                d, package_id, name, kind, user_id)
    except Exception as e:
        logger.warning("process_runs queue: %s", e)


async def start(document_id: int, package_id: str, name: str, kind: str = "process") -> Optional[int]:
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            await _schema(c)
            rid = await c.fetchval("""UPDATE process_runs SET state='notiek', started_at=NOW(), updated_at=NOW()
                                       WHERE id = (SELECT id FROM process_runs WHERE document_id=$1 AND package_id=$2
                                                     AND state='gaida' ORDER BY created_at LIMIT 1)
                                       RETURNING id""", document_id, package_id)
            if rid:
                return rid
            return await c.fetchval("""INSERT INTO process_runs (document_id, package_id, name, kind, state, started_at)
                                       VALUES ($1,$2,$3,$4,'notiek',NOW()) RETURNING id""",
                                    document_id, package_id, name, kind)
    except Exception as e:
        logger.warning("process_runs start: %s", e)
        return None


async def bind(run_id: Any, session_id: Optional[str]) -> None:
    if not run_id or not session_id:
        return
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            await c.execute("UPDATE process_runs SET session_id=$2 WHERE id=$1 AND session_id IS NULL",
                            int(run_id), session_id)
    except Exception as e:
        logger.warning("process_runs bind: %s", e)


async def event(session_id: Optional[str], etype: str, data: dict) -> None:
    """Audit event from the engine for a bound session."""
    if not session_id:
        return
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            await _schema(c)
            if etype.endswith("step.entered"):
                await c.execute("""UPDATE process_runs SET step=$2, steps=steps+1, updated_at=NOW(),
                                          state = CASE WHEN state='gaida-cilveku' THEN 'notiek' ELSE state END
                                    WHERE session_id=$1""", session_id, data.get("nodeName") or data.get("nodeId"))
            elif etype.endswith("session.suspended"):
                await c.execute("""UPDATE process_runs SET state='gaida-cilveku', waiting_for=$2, updated_at=NOW()
                                    WHERE session_id=$1""", session_id, data.get("waitingFor"))
            elif etype.endswith("session.completed"):
                await c.execute("""UPDATE process_runs SET state='pabeigts', finished_at=NOW(), updated_at=NOW()
                                    WHERE session_id=$1""", session_id)
            elif etype.endswith("session.failed"):
                await c.execute("""UPDATE process_runs SET state='kluda', error=$2, finished_at=NOW(), updated_at=NOW()
                                    WHERE session_id=$1""", session_id, json.dumps(data, ensure_ascii=False)[:500])
    except Exception as e:
        logger.warning("process_runs event: %s", e)


async def finish(run_id: Optional[int], session_id: Optional[str], engine_state: str, error: Optional[str],
                 document_id: int) -> None:
    """The host learnt the outcome of start-session (completed, waiting for a person, or failed)."""
    if not run_id:
        return
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            meta = await c.fetchval("SELECT metadata FROM documents WHERE id=$1", document_id)
            meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
            res = {k: v for k, v in ((meta.get("uapf_result") or {}).items()) if k in RESULT_KEYS and v not in (None, "")}
            st = STATE.get(engine_state, "kluda" if error else "pabeigts")
            await c.execute("""UPDATE process_runs SET state=$2, session_id=COALESCE(session_id,$3), error=$4,
                                      result=$5, updated_at=NOW(),
                                      finished_at = CASE WHEN $2 IN ('pabeigts','kluda') THEN NOW() ELSE finished_at END
                                WHERE id=$1""",
                            run_id, st, session_id, (error or "")[:500] or None,
                            json.dumps(res, ensure_ascii=False) if res else None)
    except Exception as e:
        logger.warning("process_runs finish: %s", e)


async def recent(minutes: int = 60, document_id: Optional[int] = None) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as c:
        await _schema(c)
        # a run nobody has heard of for a long time did not finish
        await c.execute("""UPDATE process_runs SET state='kluda', error='Process nav ziņojis par gaitu 30 minūtes',
                                  finished_at=NOW(), updated_at=NOW()
                            WHERE state='notiek' AND updated_at < NOW() - interval '30 minutes'""")
        await c.execute("""UPDATE process_runs SET state='kluda', error='Rindā gaidīja ilgāk par 2 stundām',
                                  finished_at=NOW(), updated_at=NOW()
                            WHERE state='gaida' AND created_at < NOW() - interval '2 hours'""")
        rows = await c.fetch(f"""
            SELECT r.*, d.registration_number, d.title, d.doc_uid
              FROM process_runs r LEFT JOIN documents d ON d.id = r.document_id
             WHERE ($1::bigint IS NULL OR r.document_id = $1)
               AND (r.state IN ('gaida','notiek') OR r.updated_at > NOW() - ($2 || ' minutes')::interval)
             ORDER BY CASE WHEN r.state IN ('gaida','notiek') THEN 0 ELSE 1 END, r.updated_at DESC
             LIMIT 200""", document_id, str(minutes))
    out = []
    for r in rows:
        d = dict(r)
        res = d.get("result")
        d["result"] = json.loads(res) if isinstance(res, str) else res
        d["galvenais"] = d.get("package_id") == _MAIN
        for k in ("created_at", "started_at", "updated_at", "finished_at"):
            d[k] = d[k].isoformat() if d.get(k) else None
        out.append(d)
    return out
