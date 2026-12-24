"""Testu kampaņas.

Kampaņa = testa datņu kopa (mapes savienojums) + process, ko pārbauda. Skrējiens = visas kopas
datnes ievada kā jaunus iesniegumus, gaida, kamēr process tās izvirza izskatīšanai, un salīdzina
ar biroja etalonu ProcessGit paketē (tests/expected-results.json). Testa dokumenti ir atzīmēti
metadata.ievade.testaKopa = {kampana, skrejiens} un pēc noklusējuma nerādās darba sarakstos.
Pierakstīts katram skrējienam: MI modelis, paketes commit ProcessGit (no tā ņemts arī etalons), piezīme.
"""
from __future__ import annotations

import asyncio
import collections
import io
import json
import logging
import os
import re
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from opendms.database import get_pool
from opendms.middleware.auth import get_current_user, require_role

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/testu-kampanas", tags=["Testu sērijas"])
ADMIN = ("superadmin", "admin")
DEFAULT_PKG = os.getenv("OPENDMS_SATURS_PACKAGE", "lv.example.iesnieguma-virzisana")
ETALONS_PATH = "tests/expected-results.json"
TIMEOUT_MIN = 150
TAG = "testaKopa"
ACTIVE_EXCL = ("pabeigts", "kluda", "gaida-cilveku")
DEPT: dict[str, str] = {}  # unit code -> short label, optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS test_kampanas (
  id BIGSERIAL PRIMARY KEY,
  nosaukums TEXT NOT NULL,
  apraksts TEXT,
  savienojums_id BIGINT,
  pakete TEXT NOT NULL,
  created_by BIGINT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE TABLE IF NOT EXISTS test_skrejieni (
  id BIGSERIAL PRIMARY KEY,
  kampana_id BIGINT NOT NULL REFERENCES test_kampanas(id) ON DELETE CASCADE,
  piezime TEXT,
  modelis TEXT,
  pakete TEXT,
  pakete_commit TEXT,
  stavoklis TEXT NOT NULL DEFAULT 'gaida',
  kluda TEXT,
  vesturisks BOOLEAN NOT NULL DEFAULT FALSE,
  dokumenti BIGINT[] NOT NULL DEFAULT '{}',
  ievade JSONB,
  etalons JSONB,
  kopsavilkums JSONB,
  rezultati JSONB,
  created_by BIGINT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  sakts TIMESTAMPTZ,
  pabeigts TIMESTAMPTZ);
CREATE INDEX IF NOT EXISTS test_skrejieni_k ON test_skrejieni (kampana_id, created_at DESC);
CREATE TABLE IF NOT EXISTS modelu_salidzinajumi (
  id BIGSERIAL PRIMARY KEY,
  nosaukums TEXT,
  dati JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
"""
_ready = False


async def ensure_schema() -> None:
    global _ready
    if _ready:
        return
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute(SCHEMA)
    _ready = True


def _j(v):
    return json.loads(v) if isinstance(v, str) else v


def is_test_sql(alias: str = "d") -> str:
    """SQL condition: the document belongs to a test run."""
    return f"({alias}.metadata->'ievade' ? '{TAG}')"


# ── ProcessGit: commit + etalons ──

async def _package_snapshot(package_id: str) -> tuple[Optional[str], Optional[str], dict]:
    """(owner/repo, commit, etalons) of the package's main branch, fetched fresh."""
    from opendms.uapf import learning
    repo = await learning.package_repo(package_id)
    if not repo:
        raise RuntimeError(f"paketei {package_id} nav reģistrēta ProcessGit avota")
    learning._zip_cache.pop(repo, None)          # fresh: the run must use (and record) the current version
    data = await learning.fetch_repo_zip(*repo.split("/", 1))
    z = zipfile.ZipFile(io.BytesIO(data))
    commit = (z.comment or b"").decode("ascii", "ignore").strip() or None
    name = next((n for n in z.namelist() if n.split("/", 1)[-1] == ETALONS_PATH), None)
    if not name:
        raise RuntimeError(f"{repo}: nav {ETALONS_PATH}")
    return repo, commit, json.loads(z.read(name).decode("utf-8"))


def _model() -> str:
    try:
        from opendms.ai import _cfg
        c = _cfg()
        m = f"{c.get('provider')}/{c.get('model')}"
    except Exception:
        m = os.getenv("OPENDMS_LLM_MODEL") or "nav zināms"
    a = os.getenv("OPENDMS_LLM_MODEL_ANALYSIS")
    return f"{m}; analīze: {a}" if a else m


def _parse_t(v):
    try:
        return datetime.fromisoformat(str(v))
    except Exception:
        return None


# ── vērtēšana ──

def _top(code) -> Optional[int]:
    m = re.match(r"\s*(\d+)", str(code or ""))
    return int(m.group(1)) if m else None


def _codes(res: dict) -> list[str]:
    vk = res.get("visiKodi")
    if isinstance(vk, str) and vk.strip():
        return [x.strip() for x in vk.split(",") if x.strip()]
    out = [res.get("kods")] + [(x.get("kods") if isinstance(x, dict) else x) for x in (res.get("papildkodi") or [])]
    return [x for x in out if x]


def _sadala(idx) -> Optional[str]:
    """First level of a classification-scheme index: 'I1-16-6' -> 'I1', 'P-1-13-1' -> 'P-1'."""
    m = re.match(r"\s*([A-Za-z]+-?\d+)", str(idx or ""))
    return m.group(1).replace(" ", "") if m else None


def _strings(v) -> list[str]:
    if isinstance(v, str):
        return [v]
    if isinstance(v, dict):
        return [s for x in v.values() for s in _strings(x)]
    if isinstance(v, list):
        return [s for x in v for s in _strings(x)]
    return []


def _stem(w: str) -> str:
    return w.lower()[:5]


def keywords_found(expected: list[str], meta: dict) -> list[str]:
    """Expected keywords that appear in the system's own semantic description of the document
    (topics, features, summary). A keyword counts when at least half of its words (4+ letters)
    appear by their first five letters — Latvian endings differ, so whole-word matching would miss."""
    sem = meta.get("semantika") or {}
    text = " ".join(_strings(sem)).lower()
    words = {_stem(w) for w in re.findall(r"[\wāčēģīķļņšūž–-]+", text) if len(w) >= 4}
    found = []
    for k in expected or []:
        parts = [w for w in re.findall(r"[\wāčēģīķļņšūžĀČĒĢĪĶĻŅŠŪŽ]+", k) if len(w) >= 4] or [k]
        hits = sum(1 for w in parts if _stem(w) in words or w.lower() in text)
        if hits * 2 >= len(parts):
            found.append(k)
    return found


def _score_scheme(res: dict, e: dict, ready: bool, agg, meta: Optional[dict] = None) -> tuple[dict, dict]:
    """Expected result against an institution's classification scheme (DVS format)."""
    birojs = {"nr": e.get("dokumentaNr"), "vieniba": e.get("strukturvieniba"),
              "vienibasKods": e.get("strukturvienibasKods"),
              "lieta": e.get("klasifikacijasIndekss"), "lietaNosaukums": e.get("klasifikacijasNosaukums"),
              "temuKodi": [e["klasifikacijasIndekss"]] if e.get("klasifikacijasIndekss") else None,
              "iznakums": e.get("apstradesPlusmaTeksta"), "plusma": e.get("plusma"), "loma": e.get("loma"),
              "veids": e.get("dokumentaVeids"), "atslegvardi": e.get("atslegvardi") or [],
              "statusuPareja": e.get("statusuPareja"), "pamatojums": e.get("pamatojums"),
              "piezime": e.get("piezime"), "avots": e.get("avots")}
    a = {}
    if not ready:
        return birojs, a
    if e.get("klasifikacijasIndekss"):
        a["lieta"] = res.get("klasifikacijasIndekss") == e["klasifikacijasIndekss"]
        agg["lieta"][0] += a["lieta"]; agg["lieta"][1] += 1
        a["sadala"] = _sadala(res.get("klasifikacijasIndekss")) == _sadala(e["klasifikacijasIndekss"])
        agg["sadala"][0] += a["sadala"]; agg["sadala"][1] += 1
    if e.get("strukturvienibasKods"):
        a["vieniba"] = res.get("strukturvienibasKods") == e["strukturvienibasKods"]
        agg["vieniba"][0] += a["vieniba"]; agg["vieniba"][1] += 1
    if e.get("plusma"):
        a["plusma"] = res.get("plusma") == e["plusma"]
        agg["plusma"][0] += a["plusma"]; agg["plusma"][1] += 1
    if e.get("loma"):
        a["loma"] = res.get("loma") == e["loma"]
        agg["loma"][0] += a["loma"]; agg["loma"][1] += 1
    if e.get("atslegvardi"):
        found = keywords_found(e["atslegvardi"], meta or {})
        birojs["atslegvardiAtrasti"] = found
        a["atslegvardi"] = len(found) * 2 >= len(e["atslegvardi"])
        agg["atslegvardi"][0] += a["atslegvardi"]; agg["atslegvardi"][1] += 1
    return birojs, a


def score(rows: list[dict], etalons: dict) -> tuple[dict, list[dict]]:
    by_sha, by_name = {}, {}
    for cid, c in (etalons or {}).items():
        if cid.startswith("_") or not isinstance(c, dict):
            continue
        for s in c.get("datnesSha256") or []:
            by_sha.setdefault(s, (cid, c))
        for n in c.get("datnes") or []:              # file name first: identical files can carry different answers
            by_name[n] = (cid, c)
    out = []
    agg = collections.defaultdict(lambda: [0, 0])          # metric -> [ok, n]
    per_dept = collections.defaultdict(lambda: [0, 0])
    per_case = collections.defaultdict(lambda: [0, 0])
    matrix = collections.defaultdict(collections.Counter)  # Office unit -> model unit
    outcomes, secs = collections.Counter(), []
    gatavi = bez_etalona = 0
    a_stats = collections.Counter()
    a_times, a_match, a_outcomes = [], [0, 0], collections.Counter()
    for r in rows:
        m = r["metadata"] or {}
        ie = m.get("ievade") or {}
        sha = (ie.get("partija") or {}).get("sha256")
        res = m.get("uapf_result") or {}
        ready = bool(res.get("vieniba")) or bool(res.get("klasifikacijasIndekss")) or bool(r.get("ready_at"))
        gatavi += ready
        fname = ((ie.get("partija") or {}).get("cels") or ie.get("temats") or "").rsplit("/", 1)[-1]
        cid, e = by_name.get(fname) or by_sha.get(sha, (None, None))
        row = {"dokuments": {"id": r["id"], "nr": r["registration_number"], "uid": r.get("doc_uid")},
               "gadijums": cid, "gatavs": ready}
        if r.get("ready_at") and r.get("created_at"):
            s = (r["ready_at"] - r["created_at"]).total_seconds()
            secs.append(s)
            row["laiksMin"] = round(s / 60, 1)
        codes = _codes(res)
        tops = sorted({t for t in (_top(x) for x in codes) if t})
        ja = m.get("juridiska_analize") or {}
        if ja:
            t0, t1 = _parse_t(ja.get("sakts")), _parse_t(ja.get("pabeigts"))
            row["analize"] = {"stavoklis": ja.get("stavoklis"), "iznakums": ja.get("ieteicamaisIznakums"),
                              "atsauces": len(ja.get("atsauces") or []), "noraiditas": len(ja.get("noraiditasAtsauces") or []),
                              "jautajumi": len(ja.get("jautajumi") or []), "kluda": ja.get("kluda"),
                              "laiksMin": round((t1 - t0).total_seconds() / 60, 1) if t0 and t1 else None}
            an = row["analize"]
            if an["stavoklis"] == "gatavs":
                a_stats["gatavas"] += 1; a_stats["atsauces"] += an["atsauces"]; a_stats["noraiditas"] += an["noraiditas"]
                if an["laiksMin"] is not None:
                    a_times.append(an["laiksMin"])
                if res.get("outcome") and an["iznakums"]:
                    a_match[1] += 1; a_match[0] += an["iznakums"] == res.get("outcome")
                a_outcomes[an["iznakums"] or "—"] += 1
            elif an["stavoklis"] == "kluda":
                a_stats["kludas"] += 1
        if res.get("klasifikacijasIndekss") and not codes:
            codes = [res["klasifikacijasIndekss"]]
        row["mi"] = {"vieniba": res.get("vieniba") or res.get("strukturvienibasKods"),
                     "nodala": res.get("department") or res.get("strukturvieniba"), "kodi": codes,
                     "plusma": res.get("plusma"),
                     "prioritate": res.get("priority"), "iznakums": res.get("outcome"),
                     "veids": res.get("iesniegumaVeids") or ((m.get("semantika") or {}).get("lokals") or {}).get("dokuments", {}).get("dokumentaVeids"),
                     "loma": res.get("loma"), "lieta": res.get("klasifikacijasIndekss"),
                     "lietaNosaukums": res.get("klasifikacijasNosaukums"), "parliecība": res.get("confidence")}
        if ready:
            outcomes[res.get("outcome") or "—"] += 1
        if not e:
            bez_etalona += 1
            out.append(row)
            continue
        if "klasifikacijasIndekss" in e:
            row["birojs"], a = _score_scheme(res, e, ready, agg, m)
            row["atbilst"] = a
            row["neatbilst"] = [k for k, v in a.items() if v is False]
            if ready and "lieta" in a:
                d = e.get("strukturvieniba") or "nav norādīta"
                per_dept[d][0] += a["lieta"]; per_dept[d][1] += 1
            out.append(row)
            continue
        row["birojs"] = {"nr": e.get("birojaNr"), "vieniba": e.get("vieniba"), "temuKodi": e.get("birojaTemuKodi"),
                         "temas": e.get("temas1Limenis") or [], "prioritate": e.get("prioritate"),
                         "iznakums": e.get("iznakums"), "gadijums": e.get("gadijums"), "atzime": e.get("birojaAtzimeTeksta")}
        a = {}
        if ready:
            if e.get("vieniba"):
                a["vieniba"] = res.get("vieniba") == e["vieniba"]
                agg["vieniba"][0] += a["vieniba"]; agg["vieniba"][1] += 1
                d = DEPT.get(e["vieniba"], e["vieniba"])
                per_dept[d][0] += a["vieniba"]; per_dept[d][1] += 1
                matrix[d][DEPT.get(res.get("vieniba"), res.get("vieniba") or "—")] += 1
                g = e.get("gadijums") or "nav norādīts"
                per_case[g][0] += a["vieniba"]; per_case[g][1] += 1
            if e.get("temas1Limenis"):
                a["temas"] = bool(set(e["temas1Limenis"]) & set(tops))
                agg["temas"][0] += a["temas"]; agg["temas"][1] += 1
            if e.get("prioritate"):
                a["prioritate"] = res.get("priority") == e["prioritate"]
                agg["prioritate"][0] += a["prioritate"]; agg["prioritate"][1] += 1
        row["atbilst"] = a
        row["neatbilst"] = [k for k, v in a.items() if v is False]
        out.append(row)
    secs.sort()
    pct = lambda v: round(100 * v[0] / v[1], 1) if v[1] else None
    summary = {"kopa": len(rows), "gatavi": gatavi, "bezEtalona": bez_etalona}
    summary["raditaji"] = {k: {"ok": v[0], "n": v[1], "proc": pct(v)} for k, v in agg.items()}
    summary["pecNodalas"] = {k: {"ok": v[0], "n": v[1], "proc": pct(v)} for k, v in sorted(per_dept.items())}
    summary["pecGadijuma"] = {k: {"ok": v[0], "n": v[1], "proc": pct(v)} for k, v in sorted(per_case.items())}
    summary["matrica"] = {k: dict(v) for k, v in sorted(matrix.items())}
    summary["iznakumi"] = dict(outcomes.most_common())
    summary["neatbilstibas"] = sum(1 for x in out if x.get("neatbilst"))
    if a_stats or any("analize" in x for x in out):
        a_times.sort()
        summary["analize"] = {
            "gatavas": a_stats["gatavas"], "kludas": a_stats["kludas"],
            "nav": sum(1 for x in out if "analize" not in x),
            "atsauces": a_stats["atsauces"], "noraiditas": a_stats["noraiditas"],
            "sakritVirzibai": {"ok": a_match[0], "n": a_match[1], "proc": pct(a_match)},
            "iznakumi": dict(a_outcomes.most_common()),
            "laiksMin": {"mediana": a_times[len(a_times) // 2], "max": a_times[-1]} if a_times else None,
        }
    if secs:
        summary["laiks"] = {"medianaMin": round(secs[len(secs) // 2] / 60, 1), "maxMin": round(secs[-1] / 60, 1)}
    out.sort(key=lambda x: (x.get("gadijums") or "zzz", x["dokuments"]["id"]))
    return summary, out


async def _doc_rows(conn, ids: list[int]) -> list[dict]:
    rows = await conn.fetch("""
        SELECT d.id, d.registration_number, d.doc_uid, d.created_at, d.metadata,
               (SELECT min(e.created_at) FROM document_events e WHERE e.document_id = d.id
                 AND e.event_type = 'uapf.review.requested') AS ready_at,
               (SELECT count(*) FROM process_runs p WHERE p.document_id = d.id
                 AND p.state <> ALL($2::text[])) AS active,
               (SELECT count(*) FROM process_runs p WHERE p.document_id = d.id) AS runs
          FROM documents d WHERE d.id = ANY($1::bigint[]) ORDER BY d.id""", ids, list(ACTIVE_EXCL))
    out = []
    for r in rows:
        d = dict(r)
        d["metadata"] = _j(d["metadata"]) or {}
        out.append(d)
    return out


async def _finish(conn, run: dict, rows: list[dict]) -> None:
    summary, results = score(rows, _j(run["etalons"]) or {})
    await conn.execute("""UPDATE test_skrejieni SET stavoklis = 'pabeigts', pabeigts = COALESCE(pabeigts, NOW()),
                          kopsavilkums = $2::jsonb, rezultati = $3::jsonb WHERE id = $1""",
                       run["id"], json.dumps(summary, ensure_ascii=False, default=str),
                       json.dumps(results, ensure_ascii=False, default=str))


# ── skrējiena izpilde ──

async def _start(run_id: int) -> None:
    pool = await get_pool()
    try:
        async with pool.acquire() as c:
            run = dict(await c.fetchrow("SELECT * FROM test_skrejieni WHERE id = $1", run_id))
            k = dict(await c.fetchrow("SELECT * FROM test_kampanas WHERE id = $1", run["kampana_id"]))
        repo, commit, etalons = await _package_snapshot(k["pakete"])
        async with pool.acquire() as c:
            await c.execute("""UPDATE test_skrejieni SET stavoklis = 'ievada', sakts = NOW(), modelis = $2,
                               pakete = $3, pakete_commit = $4, etalons = $5::jsonb, ievade = $6::jsonb WHERE id = $1""",
                            run_id, _model(), k["pakete"], commit, json.dumps(etalons, ensure_ascii=False),
                            json.dumps({"repo": repo, "savienojums": k["savienojums_id"]}))
        from opendms.intake import batch
        res = await batch.ingest_batch(k["savienojums_id"], as_new=True,
                                       extra={TAG: {"kampana": k["id"], "skrejiens": run_id}})
        if not res.get("ok"):
            raise RuntimeError(res.get("reason") or "partiju neizdevās ievadīt")
        ids = [r["dokumenta_id"] for r in res.get("rezultati") or [] if r.get("ok") and r.get("dokumenta_id")]
        bad = [{"datne": r.get("datne"), "iemesls": r.get("iemesls")} for r in res.get("rezultati") or [] if not r.get("ok")]
        async with pool.acquire() as c:
            await c.execute("""UPDATE test_skrejieni SET stavoklis = 'apstrade', dokumenti = $2::bigint[],
                               ievade = ievade || $3::jsonb WHERE id = $1""",
                            run_id, ids, json.dumps({"izveleti": res.get("izveleti"), "ievaditi": res.get("ievaditi"),
                                                     "neizdevas": bad}, ensure_ascii=False))
    except Exception as e:
        log.exception("testa skrējiens %s neizdevās", run_id)
        async with pool.acquire() as c:
            await c.execute("UPDATE test_skrejieni SET stavoklis = 'kluda', kluda = $2, pabeigts = NOW() WHERE id = $1",
                            run_id, str(e)[:1000])


async def tick() -> None:
    pool = await get_pool()
    async with pool.acquire() as c:
        # a restart while ingesting leaves the run half done
        await c.execute("""UPDATE test_skrejieni SET stavoklis = 'kluda', pabeigts = NOW(),
                           kluda = 'Ievade pārtraukta (serviss restartēts)'
                           WHERE stavoklis IN ('gaida', 'ievada') AND created_at < NOW() - interval '60 minutes'""")
        # a queued run (created without being started, e.g. by a schedule or after a restart) is started here
        queued = await c.fetchval("""UPDATE test_skrejieni SET stavoklis = 'ievada'
                                     WHERE id = (SELECT id FROM test_skrejieni WHERE stavoklis = 'gaida'
                                                   AND created_at < NOW() - interval '20 seconds'
                                                 ORDER BY id LIMIT 1)
                                     RETURNING id""")
        if queued:
            asyncio.create_task(_start(queued))
        runs = [dict(r) for r in await c.fetch("SELECT * FROM test_skrejieni WHERE stavoklis = 'apstrade'")]
        wait_analysis = bool(await c.fetchval("SELECT 1 FROM connections WHERE kind = 'corpusx' AND is_enabled"))
        for run in runs:
            rows = await _doc_rows(c, list(run["dokumenti"] or []))
            now = datetime.now(timezone.utc)

            def analysis_pending(r):
                if not wait_analysis or run["vesturisks"]:
                    return False
                ja = r["metadata"].get("juridiska_analize") or {}
                if ja.get("stavoklis") in ("gatavs", "kluda"):
                    return False
                # routing ready but the analysis never started: give it 10 minutes, then stop waiting
                return bool(ja) or (r["ready_at"] and now - r["ready_at"] < timedelta(minutes=10))

            pending = [r for r in rows
                       if (not ((r["metadata"].get("uapf_result") or {}).get("vieniba") or r["ready_at"])
                           and (r["active"] or not r["runs"] or now - r["created_at"] < timedelta(minutes=3)))
                       or analysis_pending(r)]
            started = run["sakts"] or run["created_at"]
            if not pending or now - started > timedelta(minutes=TIMEOUT_MIN):
                await _finish(c, run, rows)
                if pending:
                    await c.execute("UPDATE test_skrejieni SET kluda = $2 WHERE id = $1", run["id"],
                                    f"{len(pending)} dokumenti nebija gatavi pēc {TIMEOUT_MIN} min")
            else:
                await c.execute("UPDATE test_skrejieni SET kopsavilkums = $2::jsonb WHERE id = $1", run["id"],
                                json.dumps({"kopa": len(rows), "gatavi": len(rows) - len(pending)}))


async def run_forever() -> None:
    await asyncio.sleep(20)
    try:
        await ensure_schema()
    except Exception:
        log.exception("testu kampaņu shēma")
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("testu kampaņu cikls")
        await asyncio.sleep(30)


# ── API ──

def _run_short(r: dict) -> dict:
    return {"id": r["id"], "kampana_id": r["kampana_id"], "piezime": r["piezime"], "modelis": r["modelis"],
            "pakete": r["pakete"], "pakete_commit": r["pakete_commit"], "stavoklis": r["stavoklis"],
            "kluda": r["kluda"], "vesturisks": r["vesturisks"], "dokumenti": len(r["dokumenti"] or []),
            "created_at": r["created_at"], "sakts": r["sakts"], "pabeigts": r["pabeigts"],
            "kopsavilkums": _j(r["kopsavilkums"])}


class CampaignIn(BaseModel):
    nosaukums: str
    apraksts: Optional[str] = None
    savienojums_id: int
    pakete: Optional[str] = None


class RunIn(BaseModel):
    piezime: Optional[str] = None


@router.get("/modelu-salidzinajums")
async def model_comparison(user=Depends(get_current_user)):
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as c:
        r = await c.fetchrow("SELECT id, nosaukums, dati, created_at FROM modelu_salidzinajumi ORDER BY id DESC LIMIT 1")
    if not r:
        return {"dati": None}
    return {"id": r["id"], "nosaukums": r["nosaukums"], "dati": _j(r["dati"]), "created_at": r["created_at"]}


@router.get("/savienojumi")
async def connections(user=Depends(get_current_user)):
    pool = await get_pool()
    async with pool.acquire() as c:
        rows = await c.fetch("SELECT id, name, is_enabled FROM connections WHERE kind = 'file_store' ORDER BY name")
    return {"items": [dict(r) for r in rows], "pakete": DEFAULT_PKG, "modelis": _model()}


@router.get("")
async def list_campaigns(user=Depends(get_current_user)):
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as c:
        ks = [dict(r) for r in await c.fetch("""SELECT k.*, cn.name AS savienojums FROM test_kampanas k
                                                 LEFT JOIN connections cn ON cn.id = k.savienojums_id ORDER BY k.id DESC""")]
        runs = [dict(r) for r in await c.fetch("""SELECT id, kampana_id, piezime, modelis, pakete, pakete_commit, stavoklis,
                       kluda, vesturisks, dokumenti, created_at, sakts, pabeigts, kopsavilkums
                  FROM test_skrejieni ORDER BY COALESCE(sakts, created_at)""")]
    for k in ks:
        k["skrejieni"] = [_run_short(r) for r in runs if r["kampana_id"] == k["id"]]
    return {"items": ks}


@router.post("")
async def create_campaign(body: CampaignIn, user=Depends(require_role(*ADMIN))):
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as c:
        ok = await c.fetchval("SELECT 1 FROM connections WHERE id = $1 AND kind = 'file_store'", body.savienojums_id)
        if not ok:
            raise HTTPException(400, "Mapes savienojums nav atrasts")
        kid = await c.fetchval("""INSERT INTO test_kampanas (nosaukums, apraksts, savienojums_id, pakete, created_by)
                                  VALUES ($1, $2, $3, $4, $5) RETURNING id""",
                               body.nosaukums.strip()[:200], (body.apraksts or "").strip() or None,
                               body.savienojums_id, body.pakete or DEFAULT_PKG, user.get("id"))
    return {"id": kid}


@router.post("/{kid}/skrejieni")
async def start_run(kid: int, body: RunIn, user=Depends(require_role(*ADMIN))):
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as c:
        if not await c.fetchval("SELECT 1 FROM test_kampanas WHERE id = $1", kid):
            raise HTTPException(404, "Testu sērija nav atrasta")
        if await c.fetchval("SELECT 1 FROM test_skrejieni WHERE kampana_id = $1 AND vesturisks", kid):
            raise HTTPException(400, "Vēsturisko izpilžu sērijā jaunas izpildes netiek veiktas")
        busy = await c.fetchval("SELECT id FROM test_skrejieni WHERE stavoklis IN ('gaida','ievada','apstrade') LIMIT 1")
        if busy:
            raise HTTPException(409, f"Izpilde #{busy} vēl notiek — vienlaikus var būt tikai viena")
        rid = await c.fetchval("""INSERT INTO test_skrejieni (kampana_id, piezime, created_by) VALUES ($1, $2, $3)
                                  RETURNING id""", kid, (body.piezime or "").strip() or None, user.get("id"))
    asyncio.create_task(_start(rid))
    return {"id": rid}


@router.get("/skrejieni/{rid}")
async def get_run(rid: int, user=Depends(get_current_user)):
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as c:
        r = await c.fetchrow("SELECT * FROM test_skrejieni WHERE id = $1", rid)
        if not r:
            raise HTTPException(404, "Izpilde nav atrasta")
        r = dict(r)
        k = dict(await c.fetchrow("""SELECT k.*, cn.name AS savienojums FROM test_kampanas k
                                      LEFT JOIN connections cn ON cn.id = k.savienojums_id WHERE k.id = $1""", r["kampana_id"]))
        prev = await c.fetchrow("""SELECT id, kopsavilkums FROM test_skrejieni WHERE kampana_id = $1 AND stavoklis = 'pabeigts'
                                    AND COALESCE(sakts, created_at) < COALESCE($2::timestamptz, $3::timestamptz) ORDER BY COALESCE(sakts, created_at) DESC LIMIT 1""",
                                r["kampana_id"], r["sakts"], r["created_at"])
        prev_res = None
        if prev:
            pr = await c.fetchval("SELECT rezultati FROM test_skrejieni WHERE id = $1", prev["id"])
            prev_res = {x.get("gadijums"): x.get("neatbilst") for x in (_j(pr) or []) if x.get("gadijums")}
    out = _run_short(r)
    out["ievade"] = _j(r["ievade"])
    out["rezultati"] = _j(r["rezultati"])
    et = _j(r["etalons"]) or {}
    out["etalons"] = {k2: v for k2, v in et.items() if k2.startswith("_")}
    out["kampana"] = {"id": k["id"], "nosaukums": k["nosaukums"], "apraksts": k["apraksts"],
                      "savienojums": k["savienojums"], "pakete": k["pakete"]}
    out["ieprieks"] = {"id": prev["id"], "kopsavilkums": _j(prev["kopsavilkums"]), "neatbilst": prev_res} if prev else None
    return out


@router.post("/skrejieni/{rid}/parvertet")
async def rescore(rid: int, user=Depends(require_role(*ADMIN))):
    pool = await get_pool()
    async with pool.acquire() as c:
        r = await c.fetchrow("SELECT * FROM test_skrejieni WHERE id = $1", rid)
        if not r:
            raise HTTPException(404, "Izpilde nav atrasta")
        await _finish(c, dict(r), await _doc_rows(c, list(r["dokumenti"] or [])))
    return {"ok": True}


@router.post("/vesture")
async def import_history(user=Depends(require_role(*ADMIN))):
    """Earlier batch runs (before campaigns) as historical runs of one campaign: a new run starts at
    another batch prefix, a file already in the run, or a pause over 90 minutes; groups under 10
    documents are only tagged."""
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as c:
        rows = await c.fetch(f"""SELECT d.id, d.created_at, d.metadata->'ievade'->'partija'->>'prefikss' p,
                                       (d.metadata->'ievade'->'partija'->>'savienojums')::bigint s,
                                       d.metadata->'ievade'->'partija'->>'sha256' sha
                                  FROM documents d WHERE d.metadata->'ievade' ? 'partija' AND NOT {is_test_sql()}
                                 ORDER BY d.created_at""")
        if not rows:
            return {"ok": True, "skrejieni": 0}
    repo, commit, etalons = None, None, {}
    try:
        _, _, etalons = await _package_snapshot(DEFAULT_PKG)
    except Exception as e:
        raise HTTPException(502, f"Etalonu neizdevās nolasīt: {e}")
    # a run holds each file once: a repeated file, another prefix or a long pause starts the next run
    groups, cur, seen = [], [], set()
    for r in rows:
        if cur and (r["p"] != cur[-1]["p"] or r["sha"] in seen
                    or (r["created_at"] - cur[-1]["created_at"]) > timedelta(minutes=90)):
            groups.append(cur); cur = []; seen = set()
        cur.append(r); seen.add(r["sha"])
    if cur:
        groups.append(cur)
    made = []
    async with pool.acquire() as c:
        kid = await c.fetchval("SELECT id FROM test_kampanas WHERE nosaukums = 'Vēsturiskās izpildes'")
        if not kid:
            kid = await c.fetchval("""INSERT INTO test_kampanas (nosaukums, apraksts, savienojums_id, pakete, created_by)
                                      VALUES ('Vēsturiskās izpildes', $1, $2, $3, $4) RETURNING id""",
                                   "Partijas, kas ievadītas pirms testu sērijām. Modelis un paketes versija toreiz netika pierakstīti; "
                                   "vērtēts pret pašreizējo etalonu un dokumentu pašreizējo virzības rezultātu.",
                                   rows[0]["s"], DEFAULT_PKG, user.get("id"))
        for g in groups:
            ids = [r["id"] for r in g]
            rid = None
            if len(g) >= 10:
                rid = await c.fetchval("""INSERT INTO test_skrejieni (kampana_id, piezime, modelis, pakete, stavoklis, vesturisks,
                                          dokumenti, etalons, created_by, created_at, sakts, ievade)
                                          VALUES ($1, $2, 'nav pierakstīts', $3, 'apstrade', TRUE, $4::bigint[], $5::jsonb, $6, $7, $7, $8::jsonb)
                                          RETURNING id""",
                                       kid, f"Partija «{g[0]['p']}», {len(g)} dokumenti", DEFAULT_PKG, ids,
                                       json.dumps(etalons, ensure_ascii=False), user.get("id"), g[0]["created_at"],
                                       json.dumps({"partija": g[0]["p"], "vesturisks": True}, ensure_ascii=False))
                made.append(rid)
            await c.execute("""UPDATE documents SET metadata = jsonb_set(metadata, '{ievade,testaKopa}', $2::jsonb)
                               WHERE id = ANY($1::bigint[])""",
                            ids, json.dumps({"kampana": kid, "skrejiens": rid, "vesturisks": True}))
        for rid in made:
            r = dict(await c.fetchrow("SELECT * FROM test_skrejieni WHERE id = $1", rid))
            await _finish(c, r, await _doc_rows(c, list(r["dokumenti"])))
            await c.execute("UPDATE test_skrejieni SET pabeigts = (SELECT max(created_at) FROM documents WHERE id = ANY(dokumenti)) WHERE id = $1", rid)
    return {"ok": True, "kampana": kid, "skrejieni": made, "atzimeti": len(rows)}
