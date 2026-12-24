"""Ziņojumi starp procesiem: task.await@1 un task.deliver@1.

Viens process (piem., reģistrācija) var gaidīt rezultātu, ko nosaka cits process (iesnieguma virzība).
DVS te neko nelemj: tā tikai nogādā vērtības. Ko ar tām darīt, nosaka gaidošā procesa BPMN un DMN.

- task.await@1 (BPMN userTask): process apstājas. Ja dokumentam ziņojumi jau ir, tas turpinās uzreiz ar tiem.
- task.deliver@1 (BPMN serviceTask): ieraksta ziņojumu dokumentā (metadata.zinojumi) un turpina procesu,
  kas gaida šo dokumentu.

Gaidīšanas stāvoklis: metadata.gaidisana = {status gaida|turpinats|kluda, sessionId, stepId, ...}.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone

from opendms.database import get_pool

log = logging.getLogger(__name__)


def _j(v) -> dict:
    if isinstance(v, str):
        try:
            return json.loads(v or "{}")
        except ValueError:
            return {}
    return dict(v or {})


async def _event(conn, doc_id: int, kind: str, details: dict) -> None:
    await conn.execute(
        """INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
           VALUES ($1, $2, NULL, FALSE, $3)""", int(doc_id), kind, json.dumps(details, ensure_ascii=False))


async def _try_resume(doc_id: int) -> bool:
    """Turpina gaidošo sesiju ar dokumenta ziņojumiem. Tikai viens izsaukums var to pārņemt."""
    from opendms.archive import engine as eng
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE documents
                  SET metadata = jsonb_set(metadata, '{gaidisana,status}', '"turpinats"')
                WHERE id = $1 AND metadata->'gaidisana'->>'status' = 'gaida'
                      AND jsonb_typeof(metadata->'zinojumi') = 'object'
            RETURNING metadata->'gaidisana' AS g, metadata->'zinojumi' AS z""", int(doc_id))
    if not row:
        return False
    g, z = _j(row["g"]), _j(row["z"])
    try:
        await eng.resume(g["sessionId"], z)
    except Exception as e:
        async with pool.acquire() as conn:   # atpakaļ gaidīšanā — nākamā piegāde mēģinās vēlreiz
            await conn.execute(
                """UPDATE documents SET metadata = jsonb_set(jsonb_set(metadata, '{gaidisana,status}', '"gaida"'),
                                                             '{gaidisana,kluda}', to_jsonb($2::text))
                    WHERE id = $1""", int(doc_id), str(e)[:300])
        raise
    async with pool.acquire() as conn:
        await conn.execute(
            """UPDATE documents SET metadata = jsonb_set(metadata, '{gaidisana,turpinats}', to_jsonb($2::text))
                WHERE id = $1""", int(doc_id), datetime.now(timezone.utc).isoformat())
        await _event(conn, doc_id, "ProcessTurpinats", {"sesija": g["sessionId"], "solis": g.get("stepId"),
                                                         "ar": z, "avots": z.get("_no")})
    return True


def _resume_later(doc_id: int, delay: float = 2.0) -> None:
    """Sesija apstājas tikai pēc tam, kad šis izsaukums ir atbildējis — tāpēc turpina vēlāk."""
    async def _run():
        for i in range(5):
            await asyncio.sleep(delay * (i + 1))
            try:
                await _try_resume(doc_id)
                return
            except Exception as e:
                log.warning("Gaidošo procesu %s nevar turpināt (mēģinājums %s): %s", doc_id, i + 1, e)
    try:
        asyncio.get_running_loop().create_task(_run())
    except RuntimeError:
        pass


async def handle_task_await(ctx: dict) -> dict:
    inp = ctx.get("input") or {}
    doc_id = inp.get("documentId")
    if not doc_id:
        raise ValueError("task.await requires documentId in input")
    g = {"status": "gaida", "sessionId": ctx.get("session_id"), "stepId": ctx.get("step_id"),
         "sakts": datetime.now(timezone.utc).isoformat()}
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2
            RETURNING jsonb_typeof(metadata->'zinojumi') = 'object' AS ir""",
            json.dumps({"gaidisana": g}), int(doc_id))
        await _event(conn, doc_id, "ProcessGaida", {"sesija": g["sessionId"], "solis": g["stepId"],
                                                     "ziņojumi jau ir": bool(row and row["ir"])})
    if row and row["ir"]:
        _resume_later(int(doc_id))
    return {"output": {"status": "pending", "reviewTaskId": f"{g['sessionId']}:{g['stepId']}"}}


async def handle_task_deliver(ctx: dict) -> dict:
    inp = ctx.get("input") or {}
    doc_id = inp.get("documentId")
    if not doc_id:
        raise ValueError("task.deliver requires documentId in input")
    # Ko nodot, nosaka pakotne (mappings.yaml: schemaRef "zinojums:lauks1,lauks2"), nevis DVS.
    # Dzinējs sūta visus sesijas mainīgos — bez šī saraksta neko nenodod.
    ref = str(ctx.get("schema_ref") or "")
    if not ref.startswith("zinojums:"):
        raise ValueError('task.deliver: pakotnes sasaistē jānorāda schemaRef "zinojums:<lauki>"')
    fields = [f.strip() for f in ref[len("zinojums:"):].split(",") if f.strip()]
    msg = {k: inp.get(k) for k in fields if inp.get(k) not in (None, "")}
    msg["_no"] = ctx.get("session_id")
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                           json.dumps({"zinojumi": msg}, ensure_ascii=False), int(doc_id))
        await _event(conn, doc_id, "ZinojumsNodots", msg)
    turpinats = False
    try:
        turpinats = await _try_resume(int(doc_id))
    except Exception as e:
        log.warning("Ziņojums %s nodots, bet process netika turpināts: %s", doc_id, e)
        _resume_later(int(doc_id))
    return {"output": {"nodots": True, "turpinats": turpinats}}
