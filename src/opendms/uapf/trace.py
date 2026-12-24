"""Lēmumu izsekošana — why a process step decided what it decided.

For every language-model call made inside a process step the host records what went in
(system prompt fingerprint, the full user message), what came back (raw answer, parsed answer),
how long it took, and what the host then kept or dropped and why (notes). Together with the
engine's rule events (rulesFired) this lets a person see and replay any decision exactly,
instead of guessing from the final result.

The step context (document, session, step, capability) is set by the host router around each
capability call; calls outside a process step are not recorded.
"""

from __future__ import annotations

import contextvars
import hashlib
import json
import logging
from typing import Any, Optional

from opendms.database import get_pool

logger = logging.getLogger(__name__)
CTX: contextvars.ContextVar = contextvars.ContextVar("lemumu_izsekosana", default=None)
_ready = False


async def _schema(c) -> None:
    global _ready
    if _ready:
        return
    await c.execute("""
        CREATE TABLE IF NOT EXISTS lemumu_izsekosana (
            id BIGSERIAL PRIMARY KEY,
            document_id BIGINT,
            session_id TEXT,
            step_id TEXT,
            capability TEXT,
            model TEXT,
            system_sha TEXT,
            system_prompt TEXT,
            user_message TEXT,
            raw_answer TEXT,
            parsed JSONB,
            notes JSONB,
            error TEXT,
            ms INT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE INDEX IF NOT EXISTS lemumu_izsekosana_doc ON lemumu_izsekosana (document_id, created_at);
        CREATE INDEX IF NOT EXISTS lemumu_izsekosana_sess ON lemumu_izsekosana (session_id, step_id);
    """)
    _ready = True


def begin(document_id: Any, session_id: Optional[str], step_id: Optional[str], capability: str):
    try:
        doc = int(document_id) if document_id not in (None, "") else None
    except (TypeError, ValueError):
        doc = None
    return CTX.set({"document_id": doc, "session_id": session_id, "step_id": step_id, "capability": capability})


def end(token) -> None:
    try:
        CTX.reset(token)
    except Exception:
        pass


async def record_llm(*, model: str, system: str, user: str, raw: Optional[str], parsed: Any,
                     ms: int, error: Optional[str] = None) -> None:
    ctx = CTX.get()
    if not ctx:
        return
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            await _schema(c)
            sha = hashlib.sha256(system.encode("utf-8")).hexdigest()[:16]
            # the system prompt is stored once per version
            known = await c.fetchval("SELECT 1 FROM lemumu_izsekosana WHERE system_sha=$1 AND system_prompt IS NOT NULL LIMIT 1", sha)
            await c.execute("""INSERT INTO lemumu_izsekosana (document_id, session_id, step_id, capability, model, system_sha,
                                   system_prompt, user_message, raw_answer, parsed, error, ms)
                               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)""",
                            ctx["document_id"], ctx["session_id"], ctx["step_id"], ctx["capability"], model, sha,
                            None if known else system, user, raw,
                            json.dumps(parsed, ensure_ascii=False) if parsed is not None else None, error, ms)
    except Exception as e:
        logger.warning("lemumu_izsekosana: %s", e)


async def note(**kv) -> None:
    """Attach what the host did with the model's answer to the latest call of this step."""
    ctx = CTX.get()
    if not ctx:
        return
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            await _schema(c)
            await c.execute("""UPDATE lemumu_izsekosana SET notes = COALESCE(notes, '{}'::jsonb) || $3::jsonb
                                WHERE id = (SELECT id FROM lemumu_izsekosana WHERE session_id IS NOT DISTINCT FROM $1
                                              AND step_id IS NOT DISTINCT FROM $2 ORDER BY id DESC LIMIT 1)""",
                            ctx["session_id"], ctx["step_id"], json.dumps(kv, ensure_ascii=False, default=str))
    except Exception as e:
        logger.warning("lemumu_izsekosana note: %s", e)


async def for_document(document_id: int, full: bool = False) -> list[dict]:
    pool = await get_pool()
    async with pool.acquire() as c:
        await _schema(c)
        rows = await c.fetch("""SELECT t.*, (SELECT system_prompt FROM lemumu_izsekosana s WHERE s.system_sha = t.system_sha
                                                AND s.system_prompt IS NOT NULL LIMIT 1) AS prompt
                                  FROM lemumu_izsekosana t WHERE document_id=$1 ORDER BY id""", document_id)
    out = []
    for r in rows:
        d = dict(r)
        d.pop("system_prompt", None)
        for k in ("parsed", "notes"):
            if isinstance(d.get(k), str):
                d[k] = json.loads(d[k])
        d["created_at"] = d["created_at"].isoformat()
        if not full:
            u = d.pop("user_message") or ""
            d["user_message_chars"] = len(u)
            d["document_text"] = u.split("--- DOCUMENT ---", 1)[-1][:1500] if "--- DOCUMENT ---" in u else u[-1500:]
            d.pop("prompt", None)
        out.append(d)
    return out
