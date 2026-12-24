"""
Plānotie uzdevumi — DVS darbi, kas palaiž UAPF procesus pēc grafika (piem., termiņu uzraudzība
katru darba dienu). Redzami un konfigurējami lapā "Plānotie uzdevumi".
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)
RIGA = ZoneInfo("Europe/Riga")
CLOSED = ("decided", "archived", "sent")

SEED = [{
    "kods": "terminu-uzraudziba",
    "nosaukums": "Termiņu uzraudzība un eskalācija",
    "apraksts": "Katru darba dienu palaiž procesu example/terminu-uzraudziba visiem dokumentiem, kas gaida atbildi: "
                "termiņš, atlikušās darba dienas, eskalācija (3 darba dienas, 1 darba diena, kavēts).",
    "package_id": "lv.example.terminu-uzraudziba", "process_id": "terminu-uzraudziba",
    "laiks": "07:00", "dienas": "darba-dienas", "ieslegts": True,
}]


async def ensure_schema() -> None:
    from opendms.database import get_pool
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS scheduled_jobs (
                id BIGSERIAL PRIMARY KEY, kods TEXT UNIQUE NOT NULL, nosaukums TEXT NOT NULL, apraksts TEXT,
                package_id TEXT NOT NULL, process_id TEXT NOT NULL,
                laiks TEXT NOT NULL DEFAULT '07:00', dienas TEXT NOT NULL DEFAULT 'darba-dienas',
                ieslegts BOOLEAN NOT NULL DEFAULT TRUE, nakama TIMESTAMPTZ, pedeja TIMESTAMPTZ,
                pedejais_rezultats JSONB, updated_at TIMESTAMPTZ DEFAULT now());
            CREATE TABLE IF NOT EXISTS scheduled_job_runs (
                id BIGSERIAL PRIMARY KEY, job_id BIGINT REFERENCES scheduled_jobs(id) ON DELETE CASCADE,
                sakts TIMESTAMPTZ DEFAULT now(), beigts TIMESTAMPTZ, kas_palaida TEXT, rezultats JSONB);""")
        for s in SEED:
            await conn.execute("""INSERT INTO scheduled_jobs (kods, nosaukums, apraksts, package_id, process_id, laiks, dienas, ieslegts)
                                  VALUES ($1,$2,$3,$4,$5,$6,$7,$8) ON CONFLICT (kods) DO NOTHING""",
                               s["kods"], s["nosaukums"], s["apraksts"], s["package_id"], s["process_id"], s["laiks"], s["dienas"], s["ieslegts"])
        for r in await conn.fetch("SELECT id, laiks, dienas FROM scheduled_jobs WHERE nakama IS NULL"):
            await conn.execute("UPDATE scheduled_jobs SET nakama = $1 WHERE id = $2", await next_run(r["laiks"], r["dienas"]), r["id"])
        # the same process also runs when a document arrives and when its review is decided
        for ev, name in (("document.received", "Atbildes termiņš (pie saņemšanas)"),
                         ("document.decided", "Atbildes termiņš (pēc izskatīšanas lēmuma)")):
            if not await conn.fetchval("SELECT 1 FROM process_triggers WHERE package_id=$1 AND trigger_event=$2",
                                       "lv.example.terminu-uzraudziba", ev):
                await conn.execute("""INSERT INTO process_triggers (name, description, package_id, process_id, trigger_event)
                                      VALUES ($1, 'example/terminu-uzraudziba (ProcessGit)', $2, $3, $4)""",
                                   name, "lv.example.terminu-uzraudziba", "terminu-uzraudziba", ev)


async def _is_working(d) -> bool:
    try:
        from opendms.deadlines import load_calendar
        return (await load_calendar(None)).working(d)
    except Exception:
        return d.weekday() < 5


async def next_run(laiks: str, dienas: str, after: Optional[datetime] = None) -> datetime:
    now = (after or datetime.now(RIGA)).astimezone(RIGA)
    hh, mm = (int(x) for x in (laiks or "07:00").split(":")[:2])
    cand = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if cand <= now:
        cand += timedelta(days=1)
    for _ in range(30):
        if dienas != "darba-dienas" or await _is_working(cand.date()):
            return cand
        cand += timedelta(days=1)
    return cand


async def trigger_id(package_id: str):
    from opendms.database import get_pool
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchval("SELECT id FROM process_triggers WHERE package_id = $1 ORDER BY id LIMIT 1", package_id)


async def run_job(job_id: int, who: str = "grafiks") -> dict:
    from opendms.database import get_pool
    from opendms.uapf.bridge import _dispatch_trigger
    pool = await get_pool()
    async with pool.acquire() as conn:
        job = dict(await conn.fetchrow("SELECT * FROM scheduled_jobs WHERE id = $1", int(job_id)))
        run_id = await conn.fetchval("INSERT INTO scheduled_job_runs (job_id, kas_palaida) VALUES ($1, $2) RETURNING id", job["id"], who)
        docs = [dict(r) for r in await conn.fetch(
            "SELECT id, doc_did, title, registration_number, metadata FROM documents "
            "WHERE status <> ALL($1::text[]) AND doc_uid IS NOT NULL "
            "AND NOT (metadata->'ievade' ? 'testaKopa') ORDER BY id", list(CLOSED))]
    trigger = {"id": await trigger_id(job["package_id"]), "name": job["nosaukums"],
               "package_id": job["package_id"], "process_id": job["process_id"]}
    sem = asyncio.Semaphore(4)
    started = datetime.now(RIGA)

    async def one(d):
        d["metadata"] = json.loads(d["metadata"]) if isinstance(d["metadata"], str) else (d["metadata"] or {})
        async with sem:
            await _dispatch_trigger(trigger, d)

    await asyncio.gather(*(one(d) for d in docs), return_exceptions=True)
    async with pool.acquire() as conn:
        states = {r["state"]: r["n"] for r in await conn.fetch(
            "SELECT state, count(*) n FROM uapf_sessions WHERE package_id = $1 AND started_at >= $2 GROUP BY state",
            job["package_id"], started)}
        levels = {str(r["l"]): r["n"] for r in await conn.fetch(
            "SELECT coalesce((metadata->'termins'->>'eskalacijasLimenis')::int, 0) l, count(*) n FROM documents "
            "WHERE status <> ALL($1::text[]) AND metadata ? 'termins' GROUP BY 1", list(CLOSED))}
        res = {"dokumenti": len(docs), "sesijas": states, "eskalacijasLimeni": levels,
               "ilgums_s": round((datetime.now(RIGA) - started).total_seconds(), 1)}
        await conn.execute("UPDATE scheduled_job_runs SET beigts = now(), rezultats = $1 WHERE id = $2", json.dumps(res), run_id)
        await conn.execute("UPDATE scheduled_jobs SET pedeja = $1, pedejais_rezultats = $2, nakama = $3 WHERE id = $4",
                           started, json.dumps(res), await next_run(job["laiks"], job["dienas"]), job["id"])
    return res


async def run_forever() -> None:
    from opendms.database import get_pool
    await asyncio.sleep(20)
    while True:
        try:
            pool = await get_pool()
            async with pool.acquire() as conn:
                due = [r["id"] for r in await conn.fetch(
                    "SELECT id FROM scheduled_jobs WHERE ieslegts AND nakama IS NOT NULL AND nakama <= now()")]
            for jid in due:
                logger.info("plānotais uzdevums %s sākts", jid)
                await run_job(jid)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning("plānotāja kļūda: %s", e)
        await asyncio.sleep(60)
