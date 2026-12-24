"""Atkļūdošana: why a document was routed as it was, and how that compares with the Office's answer.

One view per document:
- etalons   — the Office's answer for the test letters (testi/etalons.json, matched by file name), side by side
              with the system's result;
- lemumi    — every decision table the processes evaluated: the rule that fired, that rule's conditions and
              outputs as written in the package, and the input values from the process session;
- mi        — every model call (decision trace): step, model, time, parsed answer, what the host kept or dropped.
"""
from __future__ import annotations

import io
import json
import logging
import re
import zipfile
from pathlib import Path
from typing import Optional
import xml.etree.ElementTree as ET

from opendms.database import get_pool

log = logging.getLogger(__name__)
ETALONS = Path(__file__).resolve().parent.parent / "testi" / "etalons.json"
_ETALONS_DATA = None
PRI = {"parasts": "standarta", "steidzams": "steidzama", "augsts": "augsta"}


def _j(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return {}
    return v or {}


def _top(code) -> Optional[int]:
    m = re.match(r"\s*(\d+)", str(code or ""))
    return int(m.group(1)) if m else None


def _codes(res: dict) -> list[str]:
    vk = res.get("visiKodi")
    if isinstance(vk, str) and vk.strip():
        return [x.strip() for x in vk.split(",") if x.strip()]
    out = [res.get("kods")] + [(x.get("kods") if isinstance(x, dict) else x) for x in (res.get("papildkodi") or [])]
    return [x for x in out if x]


def _pri(v) -> str:
    v = (v or "").strip().lower()
    if not v:
        return ""
    return "standarta" if v in ("n", "standarta", "normāla (10 d. d.)", "normāla", "parasts") else PRI.get(v, v)


def benchmark(meta: dict) -> Optional[dict]:
    """The Office's answer for this letter, if it is one of the test letters."""
    global _ETALONS_DATA
    if _ETALONS_DATA is None:
        try:
            _ETALONS_DATA = json.loads(ETALONS.read_text(encoding="utf-8"))
        except Exception:
            _ETALONS_DATA = {}
    data = _ETALONS_DATA
    if not data:
        return None
    name = (meta.get("ievade") or {}).get("temats")
    e = data.get("dokumenti", {}).get(name or "")
    if not e:
        return None
    res = meta.get("uapf_result") or {}
    codes = _codes(res)
    tops = sorted({t for t in (_top(c) for c in codes) if t})
    rows = [
        {"lauks": "Nodaļa", "birojs": e.get("nodala"), "sistema": res.get("vieniba"),
         "sakrit": bool(e.get("nodala")) and e.get("nodala") == res.get("vieniba")},
        {"lauks": "Tēmas (1. līmenis)", "birojs": e.get("temasKodi") or "—", "birojsLimeni": e.get("temas"),
         "sistema": ", ".join(codes) or "—", "sistemaLimeni": tops,
         "sakrit": (bool(set(e.get("temas") or []) & set(tops)) if e.get("temas") else None)},
        {"lauks": "Prioritāte", "birojs": e.get("prioritate") or "—", "sistema": res.get("priority"),
         "sakrit": (_pri(e.get("prioritate")) == _pri(res.get("priority"))) if _pri(e.get("prioritate")) else None},
        {"lauks": "Iznākums", "birojs": e.get("iznakums") or "—", "sistema": res.get("outcome"), "sakrit": None},
    ]
    return {"avots": data.get("avots"), "biroja_nr": e.get("nr"), "piezime": e.get("piezime"), "rindas": rows}


async def _dmn_index(package_id: str) -> dict:
    """decisionId -> {name, inputs[(label, expr)], outputs[name], rules{id: {in[], out[], apraksts}}} from the package."""
    from opendms.uapf.learning import package_repo, fetch_repo_zip
    repo = await package_repo(package_id)
    if not repo:
        return {}
    owner, name = repo.split("/", 1)
    data = await fetch_repo_zip(owner, name)
    out = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            if not n.endswith(".dmn"):
                continue
            try:
                root = ET.fromstring(z.read(n))
            except ET.ParseError:
                continue
            for d in root.iter():
                if not d.tag.endswith("}decision"):
                    continue
                dt = next((x for x in d.iter() if x.tag.endswith("}decisionTable")), None)
                if dt is None:
                    continue
                q = lambda el, t: [x for x in el if x.tag.endswith("}" + t)]
                ins = []
                for i in q(dt, "input"):
                    ex = next((x for x in i.iter() if x.tag.endswith("}text")), None)
                    ins.append((i.get("label") or "", (ex.text or "").strip() if ex is not None else ""))
                outs = [o.get("name") or o.get("label") or "" for o in q(dt, "output")]
                rules = {}
                for r in q(dt, "rule"):
                    txt = lambda e: next(((x.text or "").strip() for x in e.iter() if x.tag.endswith("}text")), "")
                    desc = next(((x.text or "").strip() for x in r if x.tag.endswith("}description")), "")
                    rules[r.get("id")] = {"in": [txt(e) for e in q(r, "inputEntry")],
                                          "out": [txt(e) for e in q(r, "outputEntry")], "apraksts": desc}
                out[d.get("id")] = {"nosaukums": d.get("name"), "fails": n.split("/", 1)[-1],
                                    "ievades": ins, "izvades": outs, "noteikumi": rules}
    return out


def _lookup(vars_: dict, expr: str):
    cur = vars_
    for part in expr.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur


async def decisions(doc_id: int) -> list[dict]:
    from opendms.uapf.client import UapfClient
    from opendms.uapf.bridge import get_settings
    pool = await get_pool()
    async with pool.acquire() as c:
        ev = await c.fetch("""SELECT created_at, details FROM document_events WHERE document_id=$1
                               AND event_type LIKE '%decision.evaluated' ORDER BY id""", doc_id)
        # values that came into a session later (a waiting step resumed with them): not known before that moment
        rs = await c.fetch("""SELECT created_at, details FROM document_events WHERE document_id=$1
                               AND event_type LIKE '%usertask.completed' ORDER BY id""", doc_id)
        sess = await c.fetch("""SELECT session_id, process_id, state, started_at FROM uapf_sessions
                                 WHERE document_id=$1 ORDER BY started_at""", doc_id)
    s = get_settings()
    cl = UapfClient(s.uapf_engine_url, s.uapf_engine_auth_token)
    info = {}          # session -> (package, variables)
    for x in sess:
        try:
            ss = await cl.get_session(x["session_id"])
        except Exception:
            continue
        v = ((ss.get("suspension") or {}).get("variables")) or (ss.get("output") if isinstance(ss.get("output"), dict) else {}) or {}
        info[x["session_id"]] = (ss.get("packageId"), {**(ss.get("input") or {}), **v}, x["process_id"])
    later = {}
    for r in rs:
        dd = _j(r["details"])
        for k in ((dd.get("data") or {}).get("output") or {}):
            later.setdefault(dd.get("uapfsessionid"), []).append((r["created_at"], k))
    idx_cache: dict = {}
    out = []
    for e in ev:
        det = _j(e["details"])
        data = det.get("data") or det
        sid = det.get("uapfsessionid") or det.get("sessionId") or data.get("sessionId") or ""
        did = data.get("decisionId")
        fired = data.get("rulesFired") or []
        pkg, vars_, proc = info.get(sid, (None, {}, None))
        if not pkg:   # the event does not name its session: take the session whose package has this decision
            for k, (p, v, pr) in info.items():
                if p and did in (idx_cache.get(p) or {}):
                    pkg, vars_, proc = p, v, pr
                    break
        if pkg and pkg not in idx_cache:
            try:
                idx_cache[pkg] = await _dmn_index(pkg)
            except Exception as ex:
                log.warning("DMN index %s: %s", pkg, ex)
                idx_cache[pkg] = {}
        if not pkg:
            for p, v, pr in info.values():
                if p and p not in idx_cache:
                    try:
                        idx_cache[p] = await _dmn_index(p)
                    except Exception:
                        idx_cache[p] = {}
                if p and did in idx_cache.get(p, {}):
                    pkg, vars_, proc = p, v, pr
                    break
        d = (idx_cache.get(pkg) or {}).get(did) or {}
        rule = (d.get("noteikumi") or {}).get(fired[0]) if fired else None
        ievades = []
        for i, (label, expr) in enumerate(d.get("ievades") or []):
            cond = rule["in"][i] if rule and i < len(rule["in"]) else None
            nezinams = any(k == expr.split(".")[0] and t > e["created_at"] for t, k in later.get(sid, []))
            ievades.append({"nosaukums": label or expr, "izteiksme": expr,
                            "vertiba": None if nezinams else _lookup(vars_, expr), "velak": nezinams,
                            "nosacijums": cond, "izmantots": cond not in (None, "-", "")})
        out.append({"laiks": e["created_at"].isoformat(), "process": proc, "pakotne": pkg, "lemums": did,
                    "sesija": sid, "solis": det.get("uapfstepid"),
                    "ieprieksejie": (list((d.get("noteikumi") or {}).keys())[:list((d.get("noteikumi") or {}).keys()).index(fired[0])]
                                     if fired and fired[0] in (d.get("noteikumi") or {}) else []),
                    "nosaukums": d.get("nosaukums"), "fails": d.get("fails"), "noteikums": fired,
                    "noteikumaApraksts": (rule or {}).get("apraksts"), "ievades": ievades,
                    "rezultats": data.get("result"),
                    "ievadesNoSesijas": bool(vars_)})
    return out


async def for_document(doc_id: int) -> dict:
    from opendms.uapf import trace
    pool = await get_pool()
    async with pool.acquire() as c:
        meta = _j(await c.fetchval("SELECT metadata FROM documents WHERE id=$1", doc_id))
    try:
        lem = await decisions(doc_id)
    except Exception as e:
        log.warning("Atkļūdošana %s: lēmumi: %s", doc_id, e)
        lem = []
    return {"etalons": benchmark(meta), "lemumi": lem, "mi": await trace.for_document(doc_id, full=False)}
