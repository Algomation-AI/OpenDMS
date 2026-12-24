"""Klasifikācija un virzīšana — the content administrator's settings.

Everything here is read from and written to the organisation's ProcessGit packages
(the algorithms stay in the package, not in this DVS). Edits go to a draft branch;
the test bench runs a letter against the draft; publishing moves the draft to main
and reinstalls the process in the engine.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from opendms.database import get_pool
from opendms.middleware.auth import require_role
from opendms.saturs import dmn, objekti, repo

router = APIRouter(prefix="/api/saturs", tags=["Klasifikācija un virzīšana"])
SATURS = require_role("superadmin", "admin", "satura_admin")
PACKAGE = os.environ.get("OPENDMS_SATURS_PACKAGE", "lv.example.iesnieguma-virzisana")


# ─────────────────────────── where things live ───────────────────────────

async def _places() -> dict:
    """Repositories and files of this organisation's settings, derived from the installed package."""
    from opendms.uapf.learning import package_repo, PROMPT_PATH, SETTINGS_PATH
    proc = await package_repo(PACKAGE)
    if not proc:
        raise HTTPException(503, f"Process {PACKAGE} is not installed from ProcessGit.")
    mappings = (await repo.read(proc, "resources/mappings.yaml") or b"").decode("utf-8", "replace")
    refs = re.findall(r"processgit:([^,\s]+)", mappings)
    temas = next((r for r in refs if r.endswith("temas.xml")), None)
    units = next((r for r in refs if r.endswith("strukturvienibas.xml")), None)
    dmns = sorted(p for p in repo.files_of(await repo.archive(proc)) if p.startswith("dmn/") and p.endswith(".dmn"))
    if not temas:
        # An institution that files by its classification scheme (DVS: domain › group › category,
        # each category with its department) instead of a topic classifier.
        scheme = next((r for r in refs if "classification" in r.split("/")[-1] and r.endswith(".xml")), None)
        vocab = next((r for r in refs if r.endswith("vocabularies.xml")), None)
        if not scheme:
            raise HTTPException(503, "Procesā nav norādīts ne tēmu klasifikators (temas.xml), ne klasifikācijas shēma.")
        cls_repo = "/".join(scheme.split("/")[:2])
        return {
            "rezims": "shema", "process": proc, "classifier": cls_repo,
            "temas": (cls_repo, scheme.split("/", 2)[2]), "temas_mirror": None,
            "strukturvienibas": (cls_repo, vocab.split("/", 2)[2]) if vocab else None, "veidi": None,
            "dmn": {p.split("/")[-1][:-4]: (proc, p) for p in dmns},
            "uzvedne": (proc, PROMPT_PATH), "iestatijumi": (proc, SETTINGS_PATH),
        }
    cls_repo = "/".join(temas.split("/")[:2])
    temas_path = temas.split("/", 2)[2]
    master = "klasifikators.xml" if await repo.read(cls_repo, "klasifikators.xml") else temas_path
    return {
        "rezims": "temas", "process": proc, "classifier": cls_repo,
        "temas": (cls_repo, master), "temas_mirror": (cls_repo, temas_path) if master != temas_path else None,
        "strukturvienibas": (cls_repo, units.split("/", 2)[2] if units else "dvs/strukturvienibas.xml"),
        "veidi": (cls_repo, "dvs/iesnieguma-veidi.xml"),
        "dmn": {p.split("/")[-1][:-4]: (proc, p) for p in dmns},
        "uzvedne": (proc, PROMPT_PATH), "iestatijumi": (proc, SETTINGS_PATH),
    }


def _author(user: dict) -> dict:
    return {"name": user.get("full_name") or user.get("email") or "OpenDMS", "email": user.get("email") or "opendms@localhost"}


async def _audit(user: dict, action: str, entity: str, summary: dict) -> None:
    try:
        from opendms.audit import log_integration_event
        from opendms.org_context import get_default_org_required
        org = dict(await get_default_org_required())
        await log_integration_event(actor_user_id=user.get("id"), actor_email=user.get("email"), actor_role=user.get("role"),
                                    organization_id=org["id"], entity_type="saturs", entity_id=entity, action=action,
                                    target_system="processgit", success=True,
                                    response_summary=json.dumps(summary, ensure_ascii=False, default=str)[:2000])
    except Exception:
        pass


def _need_write():
    if not repo.write_enabled():
        raise HTTPException(409, "Saglabāšana vēl nav ieslēgta: sistēmai nav rakstīšanas piekļuves ProcessGit.")


# ─────────────────────────── overview ───────────────────────────

@router.get("/stavoklis")
async def status(user=Depends(SATURS)):
    pl = await _places()
    changed = {}
    for r in {pl["process"], pl["classifier"]}:
        changed[r] = await repo.changed_files(r)
    if pl["rezims"] == "shema":
        t = pl["dmn"]
        cilnes = [["temas", "Klasifikācijas shēma"], ["strukturvienibas", "Struktūrvienības"]]
        tabulas = {}
        for key, f, label in (("plusma", "select-flow", "Plūsmas izvēle"), ("loma", "resolve-role", "Lomas noteikšana"),
                              ("termins", "determine-deadline", "Izpildes termiņš")):
            if f in t:
                cilnes.append([key, label]); tabulas[key] = f
        cilnes += [["uzvedne", "Norādes modelim"], ["macisanas", "Mācīšanās no labojumiem"],
                   ["testet", "Pārbaude"], ["izmainas", "Izmaiņas un publicēšana"]]
    else:
        cilnes, tabulas = None, None
    return {"rakstisana": repo.write_enabled(), "process": pl["process"], "klasifikators": pl["classifier"],
            "rezims": pl["rezims"], "cilnes": cilnes, "tabulasCilnem": tabulas,
            "tabulas": list(pl["dmn"].keys()), "melnraksts": changed,
            "irMelnraksts": any(changed.values())}


# ─────────────────────────── classifier-like lists ───────────────────────────

LISTS = {"temas": "temas", "strukturvienibas": "strukturvienibas", "veidi": "veidi"}


class ExplIn(BaseModel):
    Skaidrojums: list[dict] = []
    Ieklauj: list[dict] = []
    Neieklauj: list[dict] = []
    Piemers: list[dict] = []


@router.get("/saraksti/{name}")
async def list_entries(name: str, user=Depends(SATURS)):
    if name not in LISTS:
        raise HTTPException(404, name)
    pl = await _places()
    if not pl.get(name):
        raise HTTPException(404, f"{name}: šai iestādei nav")
    r, p = pl[name]
    data, ref = await repo.read_draft_or_main(r, p)
    if data is None:
        raise HTTPException(404, f"{r}/{p} not found")
    if pl["rezims"] == "shema":
        return {"repo": r, "datne": p, "versija": ref, "tikaiLasit": True, "ieraksti": await _scheme_entries(pl, name, data)}
    return {"repo": r, "datne": p, "versija": ref, "ieraksti": objekti.entries(data)}


async def _scheme_entries(pl: dict, name: str, data: bytes) -> list[dict]:
    """The classification scheme (or its departments) in the list editor's shape. Read only:
    the scheme is maintained in its own repository (DVS), not edited from one institution's DVS."""
    from opendms.uapf import classification_scheme as cs
    empty = {"Skaidrojums": [], "Ieklauj": [], "Neieklauj": [], "Piemers": []}
    if name == "strukturvienibas":
        return [{"kods": k, "limenis": "Struktūrvienība", "nosaukums": v, "joma": None, "vecaks": None,
                 "izvelams": True, "statuss": "aktivs", "skaidrojums": empty} for k, v in cs.parse_departments(data).items()]
    units = {}
    if pl.get("strukturvienibas"):
        ud, _ = await repo.read_draft_or_main(*pl["strukturvienibas"])
        units = cs.parse_departments(ud) if ud else {}
    out = []
    for c in cs.parse_scheme(data)["kategorijas"]:
        joma = (c["cels"].split(" › ")[0] if c["cels"] else c["kods"]).strip()
        unit = units.get(c["vieniba"], c["vieniba"])
        out.append({"kods": c["kods"], "limenis": "Kategorija", "nosaukums": c["nosaukums"], "joma": joma, "vecaks": None,
                    "izvelams": True, "statuss": "aktivs", "skaidrojums": empty, "cels": c["cels"],
                    "strukturvieniba": f"{c['vieniba']} — {unit}" if c["vieniba"] and unit != c["vieniba"] else c["vieniba"],
                    "glabasana": c["glabasana"]})
    return out


@router.put("/saraksti/{name}/{kods}")
async def save_entry(name: str, kods: str, body: ExplIn, user=Depends(SATURS)):
    if name not in LISTS:
        raise HTTPException(404, name)
    _need_write()
    if (await _places())["rezims"] == "shema":
        raise HTTPException(409, "Klasifikācijas shēmu uztur tās repozitorijā (DVS); šeit to var tikai apskatīt.")
    data = body.model_dump()
    errs = objekti.check(data)
    if errs:
        raise HTTPException(400, " ".join(errs))
    pl = await _places()
    r, p = pl[name]
    files = {}
    cur, _ = await repo.read_draft_or_main(r, p)
    try:
        files[p] = objekti.set_explanations(cur, kods, data, with_provenance=True)
    except KeyError:
        raise HTTPException(404, f"Kods {kods} nav atrasts")
    if name == "temas" and pl["temas_mirror"]:
        mr, mp = pl["temas_mirror"]
        mcur, _ = await repo.read_draft_or_main(mr, mp)
        try:
            files[mp] = objekti.set_explanations(mcur, kods, data, with_provenance=False)
        except KeyError:
            pass
    sha = await repo.commit(r, files, f"{kods}: skaidrojums labots ({user.get('full_name') or user.get('email')})", _author(user))
    await _audit(user, "saturs.skaidrojums", f"{name}:{kods}", {"commit": sha})
    return {"saglabats": True, "commit": sha}


# ─────────────────────────── decision tables ───────────────────────────

class TableIn(BaseModel):
    apraksts: Optional[str] = None
    rules: list[dict]


@router.get("/tabulas/{name}")
async def get_table(name: str, user=Depends(SATURS)):
    pl = await _places()
    if name not in pl["dmn"]:
        raise HTTPException(404, name)
    r, p = pl["dmn"][name]
    data, ref = await repo.read_draft_or_main(r, p)
    m = dmn.parse(data)
    units = []
    if any(o["name"] == "vieniba" for o in m["outputs"]):
        ud, _ = await repo.read_draft_or_main(*pl["strukturvienibas"])
        units = [{"kods": e["kods"], "nosaukums": e["nosaukums"]} for e in objekti.entries(ud)] if ud else []
    return {"repo": r, "datne": p, "versija": ref, "tabula": m, "strukturvienibas": units}


@router.put("/tabulas/{name}")
async def save_table(name: str, body: TableIn, user=Depends(SATURS)):
    _need_write()
    pl = await _places()
    if name not in pl["dmn"]:
        raise HTTPException(404, name)
    r, p = pl["dmn"][name]
    cur, _ = await repo.read_draft_or_main(r, p)
    m = dmn.parse(cur)
    m["rules"] = body.rules
    if body.apraksts is not None:
        m["apraksts"] = body.apraksts
    errs = dmn.check(m)
    if errs:
        raise HTTPException(400, " ".join(errs))
    sha = await repo.commit(r, {p: dmn.save(cur, m)}, f"{m['nosaukums']}: noteikumi laboti ({user.get('full_name') or user.get('email')})", _author(user))
    await _audit(user, "saturs.tabula", name, {"commit": sha, "noteikumi": len(body.rules)})
    return {"saglabats": True, "commit": sha}


# ─────────────────────────── AI instructions, settings ───────────────────────────

class TextIn(BaseModel):
    teksts: str


@router.get("/uzvedne")
async def get_prompt(user=Depends(SATURS)):
    pl = await _places()
    data, ref = await repo.read_draft_or_main(*pl["uzvedne"])
    return {"repo": pl["uzvedne"][0], "datne": pl["uzvedne"][1], "versija": ref,
            "teksts": (data or b"").decode("utf-8")}


@router.put("/uzvedne")
async def save_prompt(body: TextIn, user=Depends(SATURS)):
    _need_write()
    if "\n---\n" not in body.teksts:
        raise HTTPException(400, "Norādēs jāpaliek atdalītājam «---»: virs tā ir paskaidrojums cilvēkam, zem tā — teksts modelim.")
    pl = await _places()
    if pl["rezims"] == "temas":              # the topic classifier's answer fields; a scheme institution's rules have none
        for field in ("kandidati", "papildkodi", "iesniegumaVeids"):
            if field not in body.teksts:
                raise HTTPException(400, f"Norādēs jāpaliek atbildes laukam «{field}» — to lasa sistēma.")
    sha = await repo.commit(pl["uzvedne"][0], {pl["uzvedne"][1]: body.teksts.encode("utf-8")},
                            f"Norādes valodas modelim labotas ({user.get('full_name') or user.get('email')})", _author(user))
    await _audit(user, "saturs.uzvedne", "klasifikacija", {"commit": sha})
    return {"saglabats": True, "commit": sha}


class SettingsIn(BaseModel):
    slieksnis: int


@router.get("/iestatijumi")
async def get_settings_(user=Depends(SATURS)):
    pl = await _places()
    data, ref = await repo.read_draft_or_main(*pl["iestatijumi"])
    t = (data or b"").decode("utf-8")
    m = re.search(r"^\s*slieksnis:\s*(\d+)", t, re.M)
    return {"versija": ref, "slieksnis": int(m.group(1)) if m else 3, "teksts": t}


@router.put("/iestatijumi")
async def save_settings(body: SettingsIn, user=Depends(SATURS)):
    _need_write()
    if not 1 <= body.slieksnis <= 50:
        raise HTTPException(400, "Slieksnim jābūt no 1 līdz 50.")
    pl = await _places()
    data, _ = await repo.read_draft_or_main(*pl["iestatijumi"])
    t = (data or b"").decode("utf-8")
    t2, n = re.subn(r"^(\s*slieksnis:\s*)\d+", lambda m: f"{m.group(1)}{body.slieksnis}", t, count=1, flags=re.M)
    if not n:
        t2 = t + f"\nmacisanas:\n  slieksnis: {body.slieksnis}\n"
    sha = await repo.commit(pl["iestatijumi"][0], {pl["iestatijumi"][1]: t2.encode("utf-8")},
                            f"Mācīšanās slieksnis: {body.slieksnis} ({user.get('full_name') or user.get('email')})", _author(user))
    await _audit(user, "saturs.iestatijumi", "slieksnis", {"slieksnis": body.slieksnis, "commit": sha})
    return {"saglabats": True, "commit": sha}


# ─────────────────────────── learned corrections ───────────────────────────

@router.get("/macitie")
async def learned(user=Depends(SATURS)):
    from opendms.uapf.learning import learned_route
    pool = await get_pool()
    async with pool.acquire() as c:
        rows = await c.fetch("""SELECT p.id, p.kind, p.document_id, d.registration_number, p.predicted, p.corrected,
                                       p.reason, p.reviewer, p.active, p.applied_count, p.created_at
                                  FROM uapf_precedents p LEFT JOIN documents d ON d.id = p.document_id
                                 WHERE p.package_id = $1 OR p.package_id IS NULL
                                 ORDER BY p.created_at DESC LIMIT 300""", PACKAGE)
    items = []
    codes = set()
    for r in rows:
        pr = json.loads(r["predicted"]) if isinstance(r["predicted"], str) else (r["predicted"] or {})
        co = json.loads(r["corrected"]) if isinstance(r["corrected"], str) else (r["corrected"] or {})
        items.append({"id": r["id"], "veids": r["kind"], "dokuments": r["registration_number"], "bija": pr, "labots": co,
                      "iemesls": r["reason"], "labotajs": r["reviewer"], "aktivs": r["active"],
                      "piemerots": r["applied_count"], "laiks": r["created_at"]})
        if r["kind"] == "marsrutesana" and pr.get("kods"):
            codes.add(pr["kods"])
    routes = []
    for k in sorted(codes):
        lr = await learned_route(PACKAGE, k)
        if lr:
            routes.append({"kods": k, **lr})
    return {"labojumi": items, "iemacitie": routes}


class ActiveIn(BaseModel):
    aktivs: bool


@router.patch("/macitie/{pid}")
async def toggle(pid: int, body: ActiveIn, user=Depends(SATURS)):
    pool = await get_pool()
    async with pool.acquire() as c:
        n = await c.execute("UPDATE uapf_precedents SET active = $1 WHERE id = $2", body.aktivs, pid)
    await _audit(user, "saturs.labojums", str(pid), {"aktivs": body.aktivs})
    return {"ok": n.endswith("1")}


# ─────────────────────────── changes, publish, discard ───────────────────────────

@router.get("/izmainas")
async def changes(user=Depends(SATURS)):
    pl = await _places()
    out = []
    for r in sorted({pl["process"], pl["classifier"]}):
        paths = await repo.changed_files(r)
        if not paths:
            continue
        main = repo.files_of(await repo.archive(r, repo.MAIN))
        draft = repo.files_of(await repo.archive(r, repo.DRAFT))
        for p in paths:
            item: dict[str, Any] = {"repo": r, "datne": p}
            if p.endswith(".xml") and p in draft:
                try:
                    item["ieraksti"] = objekti.entry_changes(main.get(p), draft[p])
                except Exception:
                    pass
            elif p.endswith(".dmn") and p in draft:
                a = {x["id"]: x for x in dmn.parse(main[p])["rules"]} if p in main else {}
                b = {x["id"]: x for x in dmn.parse(draft[p])["rules"]}
                item["noteikumi"] = {"pievienoti": [k for k in b if k not in a], "dzesti": [k for k in a if k not in b],
                                     "mainiti": [k for k in b if k in a and a[k] != b[k]],
                                     "seciba": [x for x in b] != [x for x in a if x in b]}
            out.append(item)
    return {"izmainas": out}


class PublishIn(BaseModel):
    piezime: str


@router.post("/publicet")
async def publish(body: PublishIn, user=Depends(SATURS)):
    _need_write()
    if len(body.piezime.strip()) < 5:
        raise HTTPException(400, "Uzrakstiet, ko un kāpēc maināt (vismaz dažus vārdus).")
    pl = await _places()
    msg = f"Publicēts: {body.piezime.strip()} ({user.get('full_name') or user.get('email')})"
    done = {}
    for r in sorted({pl["process"], pl["classifier"]}):
        sha = await repo.publish(r, msg, _author(user))
        if sha:
            done[r] = sha
    from opendms.uapf import learning
    learning._zip_cache.clear()
    installed = None
    if pl["process"] in done:
        installed = await _reinstall()
    await _audit(user, "saturs.publicets", PACKAGE, {"piezime": body.piezime, "commits": done, "dzinejs": installed})
    return {"publicets": done, "dzinejs": installed}


async def _reinstall() -> Optional[str]:
    import httpx
    from opendms.config import get_settings
    s = get_settings()
    pool = await get_pool()
    async with pool.acquire() as c:
        url = await c.fetchval("SELECT source_url FROM uapf_package_sources WHERE package_id = $1", PACKAGE)
    body = {"sourceUrl": url, "packageId": PACKAGE, **({"authToken": s.processgit_token} if s.processgit_token else {})}
    h = {"Authorization": f"Bearer {s.uapf_engine_auth_token}"} if s.uapf_engine_auth_token else {}
    async with httpx.AsyncClient(timeout=120) as hc:
        r = await hc.post(f"{s.uapf_engine_url.rstrip('/')}/uapf/admin/install-from-url", json=body, headers=h)
    if r.status_code >= 400:
        raise HTTPException(502, f"Izmaiņas publicētas, bet dzinējs procesu neuzstādīja: {r.text[:200]}")
    async with pool.acquire() as c:
        await c.execute("UPDATE uapf_package_sources SET last_synced_at = NOW() WHERE package_id = $1", PACKAGE)
    return r.json().get("version")


@router.post("/atmest")
async def discard(user=Depends(SATURS)):
    _need_write()
    pl = await _places()
    for r in {pl["process"], pl["classifier"]}:
        await repo.discard(r, _author(user))
    await _audit(user, "saturs.atmests", PACKAGE, {})
    return {"atmests": True}


# ─────────────────────────── test bench ───────────────────────────

def _step_schema_ref(mappings: str, step: str) -> str:
    """schemaRef of one BPMN step in resources/mappings.yaml (the lines after 'ref: <step>' up to the next '- source')."""
    lines = mappings.splitlines()
    for i, line in enumerate(lines):
        if re.search(rf"ref:\s*{re.escape(step)}\b", line):
            for nxt in lines[i + 1:]:
                if nxt.strip().startswith("- source"):
                    break
                m = re.match(r"\s*schemaRef:\s*(.+)", nxt)
                if m:
                    return m.group(1).strip()
    return ""


class TestIn(BaseModel):
    teksts: Optional[str] = None
    dokuments: Optional[str] = None      # registration number or id
    versija: str = "melnraksts"          # melnraksts | main


@router.post("/testet")
async def test_bench(body: TestIn, user=Depends(SATURS)):
    """Run one letter through the same steps as the process (redaction, facts, rule topic, model
    classification, remit, priority, outcome, routing) with the draft or the published settings.
    Nothing is saved to the document."""
    from opendms.uapf import handlers, learning
    pl = await _places()
    ref_tok = learning.REF.set(repo.DRAFT if body.versija == "melnraksts" else repo.MAIN)
    try:
        if body.dokuments:
            pool = await get_pool()
            async with pool.acquire() as c:
                did = await c.fetchval("SELECT id FROM documents WHERE registration_number = $1 OR id::text = $1", body.dokuments.strip())
            if not did:
                raise HTTPException(404, "Dokuments nav atrasts")
            doc = (await handlers.handle_document_fetch({"input": {"documentId": did}})).get("output") or {}
            content = doc.get("content") or ""
        else:
            content = (body.teksts or "").strip()
        if len(content) < 20:
            raise HTTPException(400, "Nav teksta, ko pārbaudīt.")
        steps = []
        red = (await handlers.handle_ai_redact({"input": {"content": content}})).get("output") or {}
        v: dict = {"content": content, **red}
        facts = (await handlers.handle_ai_extract({"input": v, "schema_ref": ""})).get("output") or {}
        v.update(facts)
        steps.append({"solis": "Fakti", "rezultats": {k: facts.get(k) for k in ("mentionsChild", "discriminationGround", "urgency", "ongoingHarm", "courtPending", "respondentType")}})

        async def table(name):
            if name not in pl["dmn"]:
                return None
            data = await repo.read(pl["dmn"][name][0], pl["dmn"][name][1], learning.REF.get()) or await repo.read(*pl["dmn"][name])
            m = dmn.parse(data)
            r = dmn.evaluate(m, v)
            if r["result"]:
                v.update(r["result"])
            steps.append({"solis": m["nosaukums"], "noteikums": r["rulesFired"], "rezultats": r["result"]})

        await table("classify-topic")
        mappings = (await repo.read(pl["process"], "resources/mappings.yaml", learning.REF.get())
                    or await repo.read(pl["process"], "resources/mappings.yaml") or b"").decode()
        schema_ref = _step_schema_ref(mappings, "ClassifyCategory")
        cls = (await learning.handle_ai_classify({"input": v, "schema_ref": schema_ref, "package_id": PACKAGE})).get("output") or {}
        v.update(cls)
        steps.append({"solis": "Tēmas klasifikācija (valodas modelis)", "rezultats": {
            k: cls.get(k) for k in ("kods", "kodaNosaukums", "joma", "visiKodi", "iesniegumaVeids", "veidaPamatojums",
                                    "klasifikacijasPamatojums", "jomaNoteikumi", "macitaVieniba")},
            "kandidati": cls.get("kandidati"), "papildkodi": cls.get("papildkodi")})
        for name in ("assess-jurisdiction", "determine-priority", "propose-outcome", "route-to-department"):
            await table(name)
        return {"versija": body.versija, "soli": steps,
                "nodala": v.get("vieniba"), "nodalasNosaukums": v.get("department"), "pamats": v.get("virzibasPamats"),
                "prioritate": v.get("priority"), "termins": v.get("responseDays")}
    finally:
        learning.REF.reset(ref_tok)
