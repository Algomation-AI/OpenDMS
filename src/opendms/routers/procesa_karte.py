"""Procesa karte — the institution's document flow drawn from its UAPF process package.

The BPMN of the package (from ProcessGit) gives the steps and the sequence flows; the
DVS's own process runs give the live count of documents at each step; the documents'
uapf_result gives how they were classified and distributed (case, department, role, flow).
Nothing here is invented: a step or an outcome that the package or the data do not hold
is not shown.
"""
from __future__ import annotations

import io
import os
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException

from opendms.database import get_pool
from opendms.middleware.auth import get_current_user

router = APIRouter(prefix="/api/procesa-karte", tags=["Procesa karte"])

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
KINDS = {
    "startEvent": "start", "endEvent": "end", "intermediateCatchEvent": "event", "intermediateThrowEvent": "event",
    "boundaryEvent": "event", "serviceTask": "service", "scriptTask": "service", "sendTask": "service",
    "receiveTask": "service", "task": "service", "businessRuleTask": "rule", "userTask": "user", "manualTask": "user",
    "exclusiveGateway": "gateway", "inclusiveGateway": "gateway", "parallelGateway": "gateway",
    "eventBasedGateway": "gateway", "callActivity": "call", "subProcess": "call",
}
# Which recorded result of the document belongs to which step: (code field, label field, title).
OUTCOMES_BY_STEP = {
    "ClassifyAgainstScheme": ("klasifikacijasIndekss", "klasifikacijasNosaukums", "Lieta (klasifikācijas shēma)"),
    "ResolveUnit": ("strukturvienibasKods", "strukturvieniba", "Atbildīgā struktūrvienība"),
    "ResolveRole": ("loma", None, "Loma"),
    "SelectFlow": ("plusma", None, "Plūsma"),
    "ReviewDecision": ("decision", None, "Lietveža lēmums"),
}
OUTCOMES_BY_DECISION = {  # same, when the package names its steps differently
    "ResolveRole": "ResolveRole", "resolve-role": "ResolveRole",
    "SelectFlow": "SelectFlow", "select-flow": "SelectFlow",
}
STATE = {"notiek": "notiek", "gaida-cilveku": "gaida", "gaida": "rinda", "kluda": "kluda", "pabeigts": "pabeigts"}
LABELS = {"izpilde": "izpildei", "iepazisanas": "iepazīties", "apstiprinats": "apstiprināts", "labots": "labots",
          "noraidits": "noraidīts"}


def _org(user) -> Optional[int]:
    try:
        return user.get("org_id") if hasattr(user, "get") else user["org_id"]
    except Exception:
        return None


def _parse(xml_text: str) -> dict[str, Any]:
    root = ET.fromstring(xml_text.encode("utf-8"))
    proc = root.find(f"{BPMN}process")
    if proc is None:
        raise HTTPException(422, "Procesa paketes BPMN failā nav procesa (bpmn:process)")
    nodes, flows = [], []
    for el in proc:
        tag = el.tag.replace(BPMN, "")
        if tag == "sequenceFlow":
            cond = el.find(f"{BPMN}conditionExpression")
            flows.append({"id": el.get("id"), "s": el.get("sourceRef"), "t": el.get("targetRef"),
                          "name": el.get("name") or "", "cond": (cond.text or "").strip() if cond is not None else ""})
        elif tag in KINDS:
            dec, cap = None, None
            for x in el.iter():
                local = x.tag.rsplit("}", 1)[-1]
                if local == "decisionRef":
                    dec = x.get("ref") or (x.text or "").strip() or dec
                if local == "capability":
                    cap = (x.text or "").strip() or cap
            for k, v in el.attrib.items():
                local = k.rsplit("}", 1)[-1]
                if local in ("decisionRef", "decision"):
                    dec = dec or v
                if local in ("capability", "invokedCapability"):
                    cap = cap or v
            doc = el.find(f"{BPMN}documentation")
            nodes.append({"id": el.get("id"), "name": el.get("name") or "", "type": KINDS[tag], "bpmn": tag,
                          "decision": dec, "capability": cap,
                          "doc": (doc.text or "").strip() if doc is not None else ""})
    return {"id": proc.get("id"), "name": proc.get("name") or proc.get("id"), "nodes": nodes, "flows": flows}


async def _package(package_id: str) -> tuple[str, Optional[str], str, dict]:
    from opendms.uapf import learning
    repo = await learning.package_repo(package_id)
    if not repo:
        raise HTTPException(404, f"Paketei {package_id} nav reģistrēta ProcessGit avota")
    data = await learning.fetch_repo_zip(*repo.split("/", 1))
    z = zipfile.ZipFile(io.BytesIO(data))
    commit = (z.comment or b"").decode("ascii", "ignore").strip() or None
    names = [n for n in z.namelist() if "/bpmn/" in "/" + n and n.endswith((".bpmn", ".bpmn.xml"))]
    if not names:
        raise HTTPException(404, f"{repo}: paketē nav BPMN faila")
    name = sorted(names, key=len)[0]
    return repo, commit, name.split("/", 1)[-1], _parse(z.read(name).decode("utf-8"))


def _doc(r) -> dict:
    return {"id": r["id"], "nr": r["registration_number"], "uid": r["doc_uid"], "title": r["title"] or ""}


@router.get("")
async def process_map(pakete: Optional[str] = None, user=Depends(get_current_user)):
    org = _org(user)
    pool = await get_pool()
    async with pool.acquire() as c:
        pk = await c.fetch(
            """SELECT r.package_id, count(DISTINCT r.document_id) n FROM process_runs r JOIN documents d ON d.id = r.document_id
               WHERE r.kind = 'process' AND r.package_id IS NOT NULL AND ($1::int IS NULL OR d.org_id = $1)
               GROUP BY 1 ORDER BY 2 DESC""", org)
    paketes = [{"id": r["package_id"], "dokumenti": r["n"]} for r in pk]
    package_id = pakete or os.environ.get("OPENDMS_SATURS_PACKAGE") or (paketes[0]["id"] if paketes else None)
    if not package_id:
        raise HTTPException(404, "Šai iestādei nav procesa paketes")
    repo, commit, path, proc = await _package(package_id)
    by_name = {n["name"]: n["id"] for n in proc["nodes"] if n["name"]}
    ids = {n["id"] for n in proc["nodes"]}
    start = next((n["id"] for n in proc["nodes"] if n["type"] == "start"), None)

    async with pool.acquire() as c:
        rows = await c.fetch(
            """SELECT DISTINCT ON (r.document_id) r.document_id, r.state, r.step, r.updated_at,
                      d.id, d.registration_number, d.doc_uid, d.title, d.metadata->'uapf_result' AS res
               FROM process_runs r JOIN documents d ON d.id = r.document_id
               WHERE r.kind = 'process' AND r.package_id = $1 AND ($2::int IS NULL OR d.org_id = $2)
                     AND d.destroyed_at IS NULL
               ORDER BY r.document_id, r.id DESC""", package_id, org)

    import json as _json
    live: dict[str, dict] = {}
    docs_at: dict[str, list] = {}
    out: dict[str, dict] = {}
    step_of = {}
    for n in proc["nodes"]:
        k = OUTCOMES_BY_STEP.get(n["id"]) and n["id"] or OUTCOMES_BY_DECISION.get(n["decision"] or "")
        if k and k in OUTCOMES_BY_STEP:
            step_of[n["id"]] = OUTCOMES_BY_STEP[k]
    nezinams = 0
    for r in rows:
        st = STATE.get(r["state"], r["state"] or "")
        node = by_name.get(r["step"] or "") or (r["step"] if r["step"] in ids else None)
        if not node:
            node = start if st in ("rinda", "kluda") or not r["step"] else None
        if not node:
            nezinams += 1
            continue
        live.setdefault(node, {}).setdefault(st, 0)
        live[node][st] += 1
        docs_at.setdefault(node, []).append({**_doc(r), "stavoklis": st,
                                             "laiks": r["updated_at"].isoformat() if r["updated_at"] else None})
        res = r["res"]
        if isinstance(res, str):
            try:
                res = _json.loads(res)
            except Exception:
                res = None
        if not isinstance(res, dict):
            continue
        for nid, (code_f, label_f, _t) in step_of.items():
            code = res.get(code_f)
            if code in (None, "", []):
                continue
            label = (res.get(label_f) if label_f else None) or LABELS.get(str(code), "")
            b = out.setdefault(nid, {}).setdefault(str(code), {"kods": str(code), "nosaukums": label or "", "n": 0, "docs": []})
            b["n"] += 1
            if len(b["docs"]) < 60:
                b["docs"].append(_doc(r))

    nodes = []
    for n in proc["nodes"]:
        o = sorted(out.get(n["id"], {}).values(), key=lambda b: (-b["n"], b["kods"]))
        nodes.append({**n, "live": live.get(n["id"], {}), "docs": docs_at.get(n["id"], [])[:80],
                      "iznakumi": o, "iznakumuVirsraksts": step_of[n["id"]][2] if n["id"] in step_of else None})
    return {"pakete": package_id, "repo": repo, "commit": commit, "bpmn": path, "process": {"id": proc["id"], "name": proc["name"]},
            "nodes": nodes, "flows": proc["flows"], "dokumenti": len(rows), "nezinams": nezinams, "paketes": paketes,
            "laiks": datetime.now(timezone.utc).isoformat()}
