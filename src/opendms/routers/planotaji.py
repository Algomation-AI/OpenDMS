"""Plānotie uzdevumi un termiņi — API."""
from __future__ import annotations

import json
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from opendms.database import get_pool
from opendms.middleware.auth import get_current_user, require_role

router = APIRouter(prefix="/api", tags=["planotaji"])


def _row(r) -> dict:
    d = dict(r)
    for k, v in list(d.items()):
        if isinstance(v, datetime):
            d[k] = v.isoformat()
        elif isinstance(v, str) and k in ("pedejais_rezultats", "rezultats"):
            try:
                d[k] = json.loads(v)
            except Exception:
                pass
    return d


@router.get("/planotaji")
async def list_jobs(user=Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        jobs = [_row(r) for r in await conn.fetch("SELECT * FROM scheduled_jobs ORDER BY id")]
        for j in jobs:
            j["vesture"] = [_row(r) for r in await conn.fetch(
                "SELECT id, sakts, beigts, kas_palaida, rezultats FROM scheduled_job_runs WHERE job_id = $1 ORDER BY id DESC LIMIT 10", j["id"])]
    return {"items": jobs}


class JobPatch(BaseModel):
    ieslegts: Optional[bool] = None
    laiks: Optional[str] = None
    dienas: Optional[str] = None


@router.patch("/planotaji/{job_id}")
async def patch_job(job_id: int, body: JobPatch, user=Depends(require_role("admin", "superadmin"))):
    from opendms.scheduler import next_run
    pool = await get_pool()
    async with pool.acquire() as conn:
        j = await conn.fetchrow("SELECT * FROM scheduled_jobs WHERE id = $1", job_id)
        if not j:
            raise HTTPException(404, "nav")
        laiks = body.laiks or j["laiks"]
        if body.laiks:
            try:
                hh, mm = (int(x) for x in laiks.split(":"))
                assert 0 <= hh < 24 and 0 <= mm < 60
            except Exception:
                raise HTTPException(400, "laiks formātā HH:MM")
        dienas = body.dienas or j["dienas"]
        if dienas not in ("darba-dienas", "katru-dienu"):
            raise HTTPException(400, "dienas: darba-dienas | katru-dienu")
        ieslegts = j["ieslegts"] if body.ieslegts is None else body.ieslegts
        await conn.execute("UPDATE scheduled_jobs SET laiks=$1, dienas=$2, ieslegts=$3, nakama=$4, updated_at=now() WHERE id=$5",
                           laiks, dienas, ieslegts, await next_run(laiks, dienas), job_id)
    return {"ok": True}


@router.post("/planotaji/{job_id}/palaist")
async def run_now(job_id: int, user=Depends(require_role("admin", "superadmin"))):
    from opendms.scheduler import run_job
    return await run_job(job_id, who=user.get("email") or "lietotājs")


# ── termiņi dokumentā ─────────────────────────────────────────────────────────

class DeadlinePatch(BaseModel):
    papildu: Optional[bool] = None             # Iesniegumu likuma 5. p. 3.¹ d. gadījums
    pagarinatLidz: Optional[str] = None        # YYYY-MM-DD
    iemesls: Optional[str] = None
    pazinotsIesniedzejam: Optional[bool] = None


async def _rerun(doc_id: int) -> None:
    from opendms.uapf.bridge import _dispatch_trigger
    pool = await get_pool()
    async with pool.acquire() as conn:
        d = dict(await conn.fetchrow("SELECT id, doc_did, title, registration_number, metadata FROM documents WHERE id=$1", doc_id))
        j = await conn.fetchrow("SELECT nosaukums, package_id, process_id FROM scheduled_jobs WHERE kods='terminu-uzraudziba'")
    d["metadata"] = json.loads(d["metadata"]) if isinstance(d["metadata"], str) else (d["metadata"] or {})
    if j:
        from opendms.scheduler import trigger_id
        await _dispatch_trigger({"id": await trigger_id(j["package_id"]), "name": j["nosaukums"],
                                 "package_id": j["package_id"], "process_id": j["process_id"]}, d)


@router.patch("/documents/{doc_id}/termins")
async def patch_deadline(doc_id: int, body: DeadlinePatch, user=Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        m = await conn.fetchval("SELECT metadata FROM documents WHERE id=$1", doc_id)
        if m is None:
            raise HTTPException(404, "nav")
        m = json.loads(m) if isinstance(m, str) else m
        t = m.get("termins") or {}
        if body.papildu is not None:
            t["papildu"] = body.papildu
        if body.pagarinatLidz:
            try:
                date.fromisoformat(body.pagarinatLidz)
            except Exception:
                raise HTTPException(400, "pagarinatLidz formātā YYYY-MM-DD")
            if not (body.iemesls or "").strip():
                raise HTTPException(400, "pagarinājumam vajadzīgs iemesls")
            t["pagarinajumi"] = (t.get("pagarinajumi") or []) + [{
                "datums": date.today().isoformat(), "lidz": body.pagarinatLidz, "iemesls": body.iemesls.strip(),
                "pazinotsIesniedzejam": bool(body.pazinotsIesniedzejam), "kas": user.get("email")}]
        await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id=$2",
                           json.dumps({"termins": t}, ensure_ascii=False), doc_id)
    await _rerun(doc_id)
    return {"ok": True}


@router.post("/documents/{doc_id}/eskalacija/iepazinos")
async def acknowledge(doc_id: int, user=Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as conn:
        m = await conn.fetchval("SELECT metadata FROM documents WHERE id=$1", doc_id)
        m = json.loads(m) if isinstance(m, str) else (m or {})
        t = m.get("termins") or {}
        if not t.get("eskalacijas"):
            raise HTTPException(400, "nav eskalācijas")
        t["eskalacijas"][-1]["iepazinies"] = {"kas": user.get("email"), "laiks": datetime.now().isoformat(timespec="seconds")}
        await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id=$2",
                           json.dumps({"termins": t}, ensure_ascii=False), doc_id)
    return {"ok": True}


@router.get("/termini")
async def deadlines_overview(user=Depends(get_current_user)):
    """Atvērto dokumentu termiņi pārskatam: pēc līmeņa un nodaļas."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("""
            SELECT id, registration_number, title, doc_uid, metadata->'termins' t,
                   metadata->'uapf_result'->>'department' dept
            FROM documents WHERE status <> ALL(ARRAY['decided','archived','sent']) AND metadata ? 'termins'
              AND NOT (metadata->'ievade' ? 'testaKopa')""")
    items = []
    for r in rows:
        t = json.loads(r["t"]) if isinstance(r["t"], str) else (r["t"] or {})
        items.append({"id": r["id"], "registration_number": r["registration_number"], "title": r["title"], "doc_uid": r["doc_uid"],
                      "nodala": r["dept"], "atbildesTermins": t.get("atbildesTermins"), "darbaDienasAtlikusas": t.get("darbaDienasAtlikusas"),
                      "eskalacijasLimenis": t.get("eskalacijasLimenis") or 0, "kavets": t.get("kavets"),
                      "neiepazita": bool(t.get("eskalacijas")) and not (t["eskalacijas"][-1].get("iepazinies"))})
    return {"items": sorted(items, key=lambda x: (x["darbaDienasAtlikusas"] if x["darbaDienasAtlikusas"] is not None else 999))}
