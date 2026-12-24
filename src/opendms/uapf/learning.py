"""
Classification and routing that learn from the reviewer's corrections.

Two things live here:

* Reference data the process names in its mappings (uapf:schemaRef), read
  from ProcessGit: the topic classifier (tēmu klasifikators) and the
  organisation register (struktūrvienības). Example schemaRef:
      processgit:example/temu-klasifikators/klasifikators.xml,
      processgit:example/organizacijas-registrs/strukturvienibas.xml

* Precedents: every correction a reviewer confirms is stored in this DVS
  (never sent out). The classifier is given the most similar precedents with
  each new document; a near-identical precedent is applied directly, so the
  same mistake is not repeated. Precedents can be switched off by a person.
"""

from __future__ import annotations

import io
import json
import logging
import re
import ssl
import time
import zipfile
import contextvars
import xml.etree.ElementTree as ET
from typing import Optional

import httpx

from opendms.config import get_settings
from opendms.database import get_pool

logger = logging.getLogger(__name__)

# A precedent this similar to the new document is applied without asking the model.
PRECEDENT_APPLY = 0.6
# Precedents below this similarity are not shown to the model.
PRECEDENT_SHOW = 0.08
CACHE_SECONDS = 600
# Branch the reference data is read from; the settings test bench sets it to the draft.
REF: contextvars.ContextVar = contextvars.ContextVar("processgit_ref", default="main")



# ─────────────────────────── reference data ───────────────────────────

def parse_refs(schema_ref: Optional[str]) -> dict[str, str]:
    """'processgit:o/r/path.xml, processgit:o/r/other.xml' -> {'path.xml': 'o/r/path.xml', ...}"""
    out: dict[str, str] = {}
    for part in re.split(r"[,\s]+", schema_ref or ""):
        if part.startswith("processgit:"):
            ref = part[len("processgit:"):]
            out[ref.rsplit("/", 1)[-1]] = ref
    return out


_zip_cache: dict[str, tuple[float, bytes]] = {}


async def fetch_repo_zip(owner: str, repo: str) -> bytes:
    """The main branch of a ProcessGit repository as a zip (cached). The zip comment
    holds the commit id (git archive)."""
    ref = REF.get()
    key = f"{owner}/{repo}" if ref == "main" else f"{owner}/{repo}@{ref}"
    hit = _zip_cache.get(key)
    if hit and time.time() - hit[0] < (CACHE_SECONDS if ref == "main" else 15):
        return hit[1]
    s = get_settings()
    url = f"{s.processgit_url.rstrip('/')}/api/v1/repos/{owner}/{repo}/archive/{ref}.zip"
    headers = {"Authorization": f"token {s.processgit_token}"} if s.processgit_token else {}
    try:
        verify: object = True
        if s.processgit_ca_file:
            verify = ssl.create_default_context()
            verify.load_verify_locations(s.processgit_ca_file)
        async with httpx.AsyncClient(timeout=60.0, verify=verify) as hc:
            r = await hc.get(url, headers=headers)
            if r.status_code == 404 and ref != "main":     # no draft: the published version
                tok = REF.set("main")
                try:
                    return await fetch_repo_zip(owner, repo)
                finally:
                    REF.reset(tok)
            r.raise_for_status()
        data = r.content
        zipfile.ZipFile(io.BytesIO(data)).testzip()
    except Exception as e:
        if hit:
            logger.warning("ProcessGit %s unavailable (%s); using the cached copy", key, e)
            return hit[1]
        raise LookupError(f"Cannot read {key} from ProcessGit: {e}") from e
    _zip_cache[key] = (time.time(), data)
    return data


async def fetch_file(ref: str) -> bytes:
    """'owner/repo/path/in/repo.xml' from ProcessGit (main branch), cached."""
    owner, repo, path = ref.split("/", 2)
    data = await fetch_repo_zip(owner, repo)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        name = next((n for n in z.namelist() if n.split("/", 1)[-1] == path), None)
        if not name:
            raise LookupError(f"{path} not found in {owner}/{repo}")
        return z.read(name)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _name(el) -> str:
    for c in el:
        if _local(c.tag) == "Nosaukums":
            return (c.text or "").strip()
    return ""


_EXPL = ("Skaidrojums", "Ieklauj", "Neieklauj", "Piemers")


def _explanations(el) -> dict:
    """Semantic explanations of one classifier entry (direct children; both formats)."""
    out: dict = {}
    for c in el:
        t = _local(c.tag)
        if t in _EXPL and (c.text or "").strip():
            out.setdefault(t, []).append(c.text.strip())
    return out


UNI_NS = "urn:lv:dvs:klasifikatori:1.0"   # dvs/klasifikatoru-standarts
_UNI_KLASIFIKATORI = ("tematiskais", "lietu-klasifikacija", "dokumentu-veidi")


def _uni(tag: str) -> str:
    return "{%s}%s" % (UNI_NS, tag)


def _uni_name(el) -> str:
    names = [c for c in el if c.tag == _uni("Nosaukums")]
    lv = next((c for c in names if (c.get("valoda") or "lv") == "lv"), names[0] if names else None)
    return (lv.text or "").strip() if lv is not None else ""


def xml_kind(xml: bytes) -> str:
    """'klasifikators', 'strukturvienibas' or 'cits' — by content, in either format."""
    root = ET.fromstring(xml)
    if root.tag == _uni("Klasifikators"):
        v = root.get("veids")
        return "strukturvienibas" if v == "strukturvienibas" else \
            "klasifikators" if v in _UNI_KLASIFIKATORI else "cits"
    return {"Klasifikators": "klasifikators", "Strukturvienibas": "strukturvienibas"}.get(_local(root.tag), "cits")


def _parse_uni_klasifikators(root) -> dict:
    """Vienotās klasifikatoru shēmas formāts. Ja 1. līmenis ir grupējošs (pamats
    'grupa', piem., darbības jomas), tas ir 'joma' un netiek uzskaitīts
    kā kods; citādi joma ir augstākā vienība."""
    limeni = {int(l.get("numurs")): l for l in root.iter(_uni("Limenis"))}
    names = {n: _uni_name(l) for n, l in limeni.items()}
    grupa = limeni.get(1) is not None and limeni[1].get("pamats") == "grupa"
    codes = []
    jomas: dict = {}

    def walk(el, joma, jn, kat, katn, path):
        for c in el:
            if c.tag != _uni("Vieniba"):
                continue
            k, n, lv = c.get("kods"), _uni_name(c), int(c.get("limenis"))
            if grupa and lv == 1:
                jomas[k] = {"nosaukums": n, "skaidr": _explanations(c)}
                walk(c, k, n, None, None, [])
                continue
            j, jname = (joma, jn) if joma else (k, n)
            if lv == (2 if grupa else 1):
                kat, katn = k, n
            codes.append({
                "kods": k, "nosaukums": n, "limenis": names.get(lv, str(lv)),
                "izvelams": c.get("izvelams") != "false",
                "joma": j, "jomasNosaukums": jname,
                "kategorija": kat, "kategorijasNosaukums": katn,
                "cels": " › ".join(path + [n]),
                "skaidr": _explanations(c),
            })
            walk(c, j, jname, kat, katn, path + [n])

    walk(root, None, None, None, None, [])
    return {"versija": root.get("versija") or "", "kodi": codes, "jomas": jomas,
            "identifikators": root.get("identifikators"), "veids": root.get("veids")}


def classifier_entries(xml: bytes) -> dict:
    """Header and every unit of a classifier in the universal format, with the case
    profile (retention) where the classifier is a lietu-klasifikacija. {} for other formats."""
    root = ET.fromstring(xml)
    if root.tag != _uni("Klasifikators"):
        return {}
    out = {"identifikators": root.get("identifikators"), "versija": root.get("versija") or "",
           "veids": root.get("veids"), "vienibas": {}}
    for v in root.iter(_uni("Vieniba")):
        e = {"nosaukums": _uni_name(v),
             "izvelams": v.get("izvelams") != "false" and (v.get("statuss") or "aktivs") == "aktivs"}
        lieta = v.find(_uni("Lieta"))
        if lieta is not None:
            gt = lieta.find(_uni("GlabasanasTermins"))
            e["glabasana"] = {"veids": gt.get("veids"), "gadi": int(gt.get("gadi")) if gt.get("gadi") else None,
                              "sakums": gt.get("sakums") or "dokumenta-datums"}
            e["arhiviskiVertiga"] = lieta.get("arhiviskiVertiga") == "true"
        out["vienibas"][v.get("kods")] = e
    return out


def parse_klasifikators(xml: bytes) -> dict:
    """Flat list of every code with its joma and top-level kategorija.
    Reads the universal classifier format (dvs/klasifikatoru-standarts) and the
    earlier example format (urn:lv:example:klasifikators:1.0)."""
    root = ET.fromstring(xml)
    if root.tag == _uni("Klasifikators"):
        return _parse_uni_klasifikators(root)
    codes = []
    jomas: dict = {}
    for joma in root:
        if _local(joma.tag) != "Joma":
            continue
        jk, jn = joma.get("kods"), _name(joma)
        jomas[jk] = {"nosaukums": jn, "skaidr": _explanations(joma)}

        def walk(el, kat, katn, path):
            for c in el:
                t = _local(c.tag)
                if t not in ("Kategorija", "Apakskategorija", "Tema"):
                    continue
                k, n = c.get("kods"), _name(c)
                if t == "Kategorija":
                    kat, katn = k, n
                codes.append({
                    "kods": k, "nosaukums": n, "limenis": t,
                    "izvelams": c.get("izvelams") != "false",
                    "joma": jk, "jomasNosaukums": jn,
                    "kategorija": kat, "kategorijasNosaukums": katn,
                    "cels": " › ".join(path + [n]),
                    "skaidr": _explanations(c),
                })
                walk(c, kat, katn, path + [n])

        walk(joma, None, None, [])
    return {"versija": root.get("versija") or "", "kodi": codes, "jomas": jomas}


def parse_strukturvienibas(xml: bytes) -> list[dict]:
    root = ET.fromstring(xml)
    if root.tag == _uni("Klasifikators"):
        out = []
        for v in root.iter(_uni("Vieniba")):
            if v.get("statuss") == "atsaukts":
                continue
            sv = v.find(_uni("Strukturvieniba"))
            out.append({"id": v.get("kods"), "nosaukums": _uni_name(v),
                        "veids": sv.get("veids") if sv is not None else None})
        return out
    return [{"id": v.get("id"), "nosaukums": _name(v), "veids": v.get("veids")}
            for v in root if _local(v.tag) == "Vieniba" and v.get("statuss") != "slegta"]


async def reference_data(schema_ref: Optional[str]) -> dict:
    """The classifier and the units a process names in its schemaRef, recognised by
    content (either format), not by file name. If several classifiers are named, a
    thematic one is preferred."""
    refs = parse_refs(schema_ref)
    out: dict = {"klasifikators": None, "vienibas": None, "avoti": refs}
    for fname, ref in refs.items():
        if not fname.endswith(".xml"):
            continue
        data = await fetch_file(ref)
        kind = xml_kind(data)
        if kind == "strukturvienibas":
            out["vienibas"] = parse_strukturvienibas(data)
        elif kind == "klasifikators":
            k = parse_klasifikators(data)
            if out["klasifikators"] is None or k.get("veids") == "tematiskais":
                out["klasifikators"] = k
    return out


# ─────────────────────────── text similarity ───────────────────────────

_STOP = set("""
kas lai par pie bet vai jau arī tas tā tie tās šis šī man mani mūsu jūsu viņš viņa viņi
kur kad kā nav ir bija būs esmu esam var tiek tika tikai vēl ļoti vairs nekā tomēr
iesniegums iesniegumu lūdzu sintētisks
""".split())


def stems(text: str, limit: int = 40) -> list[str]:
    """Crude Latvian stems: lowercase words of 4+ letters, cut to 6 letters."""
    counts: dict[str, int] = {}
    for w in re.findall(r"[a-zāčēģīķļņšūž]{4,}", (text or "").lower()):
        if w in _STOP:
            continue
        s = w[:6]
        counts[s] = counts.get(s, 0) + 1
    return [s for s, _ in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:limit]]


def similarity(a: list[str], b: list[str]) -> float:
    sa, sb = set(a), set(b)
    return len(sa & sb) / len(sa | sb) if sa and sb else 0.0


# ─────────────────────────── precedent store ───────────────────────────

async def similar_precedents(package_id: Optional[str], text: str, kind: Optional[str] = None,
                             limit: int = 5) -> list[dict]:
    mine = stems(text)
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, kind, excerpt, stems, predicted, corrected, reason, created_at
                 FROM uapf_precedents
                WHERE active AND ($1::text IS NULL OR package_id = $1)
                  AND ($2::text IS NULL OR kind = $2)
                ORDER BY created_at DESC LIMIT 500""",
            package_id, kind)
    out = []
    for r in rows:
        score = similarity(mine, list(r["stems"] or []))
        if score >= PRECEDENT_SHOW:
            out.append({
                "id": r["id"], "kind": r["kind"], "score": round(score, 3),
                "excerpt": r["excerpt"], "reason": r["reason"],
                "predicted": _j(r["predicted"]), "corrected": _j(r["corrected"]),
            })
    out.sort(key=lambda p: -p["score"])
    return out[:limit]


def _j(v):
    return json.loads(v) if isinstance(v, str) else (v or {})


async def mark_applied(ids: list[int]) -> None:
    if not ids:
        return
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE uapf_precedents SET applied_count = applied_count + 1, last_applied_at = NOW() WHERE id = ANY($1::bigint[])",
            ids)


async def record_precedent(*, package_id, document_id, session_id, kind, text, predicted,
                           corrected, reason, reviewer) -> int:
    from opendms.uapf.handlers import scrub_identifiers

    excerpt = scrub_identifiers((text or "")[:800])
    pool = await get_pool()
    async with pool.acquire() as conn:
        return await conn.fetchval(
            """INSERT INTO uapf_precedents
                   (package_id, document_id, session_id, kind, excerpt, stems,
                    predicted, corrected, reason, reviewer)
               VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10) RETURNING id""",
            package_id, document_id, session_id, kind, excerpt, stems(text),
            json.dumps(predicted, ensure_ascii=False), json.dumps(corrected, ensure_ascii=False),
            reason, reviewer)


# ─────────────────────────── ai.classify@1 ───────────────────────────

CLASSIFY_PROMPT = """You classify a document received by {org} into the organisation's
topic classifier (tēmu klasifikators) and decide what kind of submission it is.

You get: the classifier as a list of codes (code | name | path). Under many entries there are
explanations written by the organisation: "·" = what the entry covers, "ietver:" = what it
includes, "neietver / papildus:" = what belongs elsewhere or which additional code must ALSO be
assigned, "piemērs:" = an example. Then the list of submission types, earlier corrections made by
staff on similar documents (precedents), and the PII-redacted document text.

Rules:
- The explanations are the organisation's rules for using the classifier. Follow them.
- "kandidati": the 3 selectable codes that best fit the MAIN issue of the document, best first.
- "papildkodi": other selectable codes that ALSO apply. The organisation tags several topics per
  document. Apply every "papildus piešķir" instruction of the codes you chose (for example, when
  the victim or person concerned is a child, a 23.x code is added). Empty list if none.
- "iesniegumaVeids": exactly one submission type code from the list.
- Quote for each code the passage of the document that supports it ("citats", at most 200 characters).
- Precedents are binding experience: if the document matches a precedent's situation, follow the
  precedent's corrected code, not the code that was wrongly proposed.
- If no code fits, give "neskaidrs" as the only candidate.

Respond ONLY with JSON:
{"kandidati": [{"kods": "<code>", "parliecība": <0..1>, "pamatojums": "<one sentence in Latvian>", "citats": "<quote>"}],
 "papildkodi": [{"kods": "<code>", "pamatojums": "<one sentence in Latvian>", "citats": "<quote>"}],
 "iesniegumaVeids": "<code>", "veidaPamatojums": "<one sentence in Latvian>",
 "precedents": <id of the precedent you followed, or null>}"""


_EXPL_LABEL = {"Skaidrojums": "", "Ieklauj": "ietver: ", "Neieklauj": "neietver / papildus: ", "Piemers": "piemērs: "}


def _expl_lines(sk: dict, ind: str = "    ") -> list[str]:
    return [f"{ind}· {_EXPL_LABEL[k]}{t}" for k in _EXPL for t in (sk or {}).get(k, [])]


def _code_lines(klas: dict) -> str:
    out: list[str] = []
    for jk, j in (klas.get("jomas") or {}).items():
        if j.get("skaidr"):
            out.append(f"[JOMA {jk}] {j['nosaukums']}")
            out += _expl_lines(j["skaidr"])
    if out:
        out.append("")
    for c in klas["kodi"]:
        if c["izvelams"]:
            out.append(f"{c['kods']} | {c['nosaukums']} | {c['jomasNosaukums']} › {c['cels']}")
            out += _expl_lines(c.get("skaidr"))
        elif c.get("skaidr"):
            # a group that cannot be assigned itself; its explanation governs the codes under it
            out.append(f"[{c['kods']}] {c['nosaukums']} (grupa, nav izvēlama)")
            out += _expl_lines(c["skaidr"])
    return "\n".join(out)


async def _submission_types(refs: dict) -> list[dict]:
    """dvs/iesnieguma-veidi.xml next to the classifier, if the classifier repository has one."""
    seen = set()
    for ref in (refs or {}).values():
        parts = str(ref).split("/")
        if len(parts) < 3 or tuple(parts[:2]) in seen:
            continue
        seen.add(tuple(parts[:2]))
        try:
            data = await fetch_file(f"{parts[0]}/{parts[1]}/dvs/iesnieguma-veidi.xml")
        except LookupError:
            continue
        root = ET.fromstring(data)
        return [{"kods": v.get("kods"), "nosaukums": _uni_name(v), "skaidr": _explanations(v)}
                for v in root.iter(_uni("Vieniba"))]
    return []


def _topic_facts(codes: list[dict]) -> dict:
    """{'k23': True, 'k23_K': True, 'k2': True, 'k2_F': True} for every code and its category, so
    the routing table can test 'any code of category 23' with a plain input (temas.k23)."""
    f: dict = {}
    for c in codes:
        if c.get("kategorija"):
            f["k" + str(c["kategorija"]).replace(".", "_")] = True
        f["k" + str(c["kods"]).replace(".", "_")] = True
    return f


LEARN_MIN = int(__import__("os").environ.get("OPENDMS_ROUTING_LEARN_N", "3"))   # fallback only

PROMPT_PATH = "resources/uzvednes/klasifikacija.md"
SETTINGS_PATH = "resources/iestatijumi.yaml"


async def package_repo(package_id: Optional[str]) -> Optional[str]:
    """'owner/repo' of an installed process package, from its registered ProcessGit source."""
    if not package_id:
        return None
    pool = await get_pool()
    async with pool.acquire() as conn:
        url = await conn.fetchval("SELECT source_url FROM uapf_package_sources WHERE package_id = $1", package_id)
    m = re.search(r"/(?:api/v1/repos/)?([^/]+)/([^/]+)/archive/", url or "")
    return f"{m.group(1)}/{m.group(2)}" if m else None


async def package_text(package_id: Optional[str], path: str) -> Optional[str]:
    repo = await package_repo(package_id)
    if not repo:
        return None
    try:
        return (await fetch_file(f"{repo}/{path}")).decode("utf-8")
    except LookupError:
        return None


async def package_prompt(package_id: Optional[str]) -> str:
    """The classification instructions from the package: text after the first '---' line."""
    t = await package_text(package_id, PROMPT_PATH)
    if t and "\n---\n" in t:
        return t.split("\n---\n", 1)[1].strip()
    return CLASSIFY_PROMPT


async def package_settings(package_id: Optional[str]) -> dict:
    t = await package_text(package_id, SETTINGS_PATH)
    if not t:
        return {}
    try:
        import yaml
        return yaml.safe_load(t) or {}
    except Exception as e:
        logger.warning("Cannot read %s of %s: %s", SETTINGS_PATH, package_id, e)
        return {}


async def learned_route(package_id: Optional[str], kods: Optional[str]) -> Optional[dict]:
    """Department learned from reviewers: when at least LEARN_MIN active corrections moved documents
    with this main code from the proposed unit to the same other unit (and none to a different one
    since), that unit is proposed. Corrections stay switchable (uapf_precedents.active)."""
    if not kods:
        return None
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, corrected->>'vieniba' AS v
                 FROM uapf_precedents
                WHERE active AND kind = 'marsrutesana'
                  AND ($1::text IS NULL OR package_id = $1)
                  AND predicted->>'kods' = $2
                  AND corrected->>'vieniba' IS NOT NULL
                  AND corrected->>'vieniba' <> COALESCE(predicted->>'vieniba', '')
                ORDER BY created_at DESC LIMIT 50""", package_id, kods)
    if not rows:
        return None
    latest = rows[0]["v"]
    run = []
    for r in rows:                      # newest first: count the unbroken run of the same answer
        if r["v"] != latest:
            break
        run.append(r["id"])
    try:
        threshold = int(((await package_settings(package_id)).get("macisanas") or {}).get("slieksnis") or LEARN_MIN)
    except (TypeError, ValueError):
        threshold = LEARN_MIN
    if len(run) < threshold:
        return None
    logger.info("Learned route: code %s -> %s from corrections %s", kods, latest, run)
    return {"vieniba": latest, "labojumi": run, "slieksnis": threshold}


PRIORITIES = ("parasts", "augsts", "steidzams")


async def _threshold(package_id: Optional[str]) -> int:
    try:
        return int(((await package_settings(package_id)).get("macisanas") or {}).get("slieksnis") or LEARN_MIN)
    except (TypeError, ValueError):
        return LEARN_MIN


async def learned_priority(package_id: Optional[str], kods: Optional[str]) -> Optional[dict]:
    """Priority learned from reviewers: the unbroken run of the newest active corrections of documents with
    this main code to the same priority, at least the threshold long."""
    if not kods:
        return None
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT id, corrected->>'priority' AS v FROM uapf_precedents
                WHERE active AND kind = 'prioritate' AND ($1::text IS NULL OR package_id = $1)
                  AND predicted->>'kods' = $2 AND corrected->>'priority' IS NOT NULL
                ORDER BY created_at DESC LIMIT 50""", package_id, kods)
    if not rows:
        return None
    latest, run = rows[0]["v"], []
    for r in rows:
        if r["v"] != latest:
            break
        run.append(r["id"])
    threshold = await _threshold(package_id)
    if len(run) < threshold:
        return None
    return {"priority": latest, "labojumi": run, "slieksnis": threshold}


async def learning_status(package_id: Optional[str], kods: Optional[str]) -> Optional[dict]:
    """For one main code: how many reviewers moved its documents to which unit, the threshold, and the rule in force."""
    if not kods:
        return None
    pool = await get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """SELECT corrected->>'vieniba' AS v, COUNT(*) AS n
                 FROM uapf_precedents
                WHERE active AND kind = 'marsrutesana'
                  AND ($1::text IS NULL OR package_id = $1)
                  AND predicted->>'kods' = $2 AND corrected->>'vieniba' IS NOT NULL
                GROUP BY 1 ORDER BY 2 DESC""", package_id, kods)
    try:
        threshold = int(((await package_settings(package_id)).get("macisanas") or {}).get("slieksnis") or LEARN_MIN)
    except (TypeError, ValueError):
        threshold = LEARN_MIN
    async with pool.acquire() as conn:
        prows = await conn.fetch(
            """SELECT corrected->>'priority' AS v, COUNT(*) AS n FROM uapf_precedents
                WHERE active AND kind = 'prioritate' AND ($1::text IS NULL OR package_id = $1)
                  AND predicted->>'kods' = $2 AND corrected->>'priority' IS NOT NULL
                GROUP BY 1 ORDER BY 2 DESC""", package_id, kods)
    return {"kods": kods, "slieksnis": threshold, "labojumi": [{"vieniba": r["v"], "skaits": r["n"]} for r in rows],
            "noteikums": await learned_route(package_id, kods),
            "prioritates": [{"priority": r["v"], "skaits": r["n"]} for r in prows],
            "prioritatesNoteikums": await learned_priority(package_id, kods)}


def _result_from_code(klas: dict, kods: str) -> Optional[dict]:
    c = next((x for x in klas["kodi"] if x["kods"] == kods), None)
    if not c:
        return None
    return {"joma": c["joma"], "kategorija": c["kategorija"],
            "kategorijasNosaukums": c["kategorijasNosaukums"],
            "kods": c["kods"], "kodaNosaukums": c["nosaukums"]}


async def _package_of(session_id: Optional[str]) -> Optional[str]:
    if not session_id:
        return None
    pool = await get_pool()
    async with pool.acquire() as conn:
        pkg = await conn.fetchval("SELECT package_id FROM uapf_sessions WHERE session_id = $1", session_id)
    return None if not pkg or pkg == "<pending>" else pkg


async def _structured_choice(doc_id, session_id) -> Optional[dict]:
    """metadata.ievade.strukturets of the session's document, if it came from a structured form."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        if not doc_id and session_id:
            doc_id = await conn.fetchval("SELECT document_id FROM uapf_sessions WHERE session_id = $1", session_id)
        if not doc_id:
            return None
        meta = await conn.fetchval("SELECT metadata FROM documents WHERE id = $1", int(doc_id))
    meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
    return (meta.get("ievade") or {}).get("strukturets")


async def _clerk_instruction(doc_id, session_id) -> Optional[str]:
    """What the clerk wrote when entering the document in the agent chat (metadata.ievade.instrukcija)."""
    pool = await get_pool()
    async with pool.acquire() as conn:
        if not doc_id and session_id:
            doc_id = await conn.fetchval("SELECT document_id FROM uapf_sessions WHERE session_id = $1", session_id)
        if not doc_id:
            return None
        meta = await conn.fetchval("SELECT metadata FROM documents WHERE id = $1", int(doc_id))
    meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
    v = (meta.get("ievade") or {}).get("instrukcija")
    return str(v).strip()[:2000] if v else None


async def handle_ai_classify(ctx: dict) -> dict:
    from opendms.ai import _complete_json

    inp = ctx.get("input") or {}
    # An outgoing draft has no file yet: classify its drafted text and title instead.
    text = (inp.get("redactedContent") or inp.get("content") or inp.get("draftText")
            or inp.get("title") or "")[:12000]
    ref = await reference_data(ctx.get("schema_ref"))
    klas = ref["klasifikators"]
    if not klas:
        raise ValueError("ai.classify needs uapf:schemaRef naming processgit:<owner>/<repo>/klasifikators.xml")
    package_id = ctx.get("package_id") or await _package_of(ctx.get("session_id"))
    precedents = await similar_precedents(package_id, text, kind="klasifikacija")
    base = {"klasifikatorsVersija": klas["versija"], "precedenti": [p["id"] for p in precedents]}

    # 0) a structured iesniegums carries the submitter's own choice — validated
    #    against this classifier at intake. It is used as given, without a model.
    st = await _structured_choice(inp.get("documentId"), ctx.get("session_id"))
    if st and st.get("kods"):
        res = _result_from_code(klas, st["kods"])
        if res:
            return {"output": {**base, **res, "confidence": 1.0, "klasifikacijasAvots": "iesniedzejs",
                               "klasifikacijasPamatojums": "Tēmu iesniedzējs izvēlējās strukturētajā veidlapā "
                                                           f"({st.get('shema') or 'iesnieguma shēma'})."}}
    if st and st.get("joma"):
        # Only the joma was chosen: the model picks a code inside that joma.
        klas = {**klas, "kodi": [c for c in klas["kodi"] if c["joma"] == st["joma"]]}
        base["jomaNoIesniedzeja"] = st["joma"]

    # 1) a near-identical earlier correction is applied as it is
    top = precedents[0] if precedents else None
    if top and top["score"] >= PRECEDENT_APPLY:
        res = _result_from_code(klas, (top["corrected"] or {}).get("kods") or "")
        if res:
            await mark_applied([top["id"]])
            return {"output": {**base, **res, "confidence": 0.95, "klasifikacijasAvots": "precedents",
                               "piemerotsPrecedents": top["id"],
                               "klasifikacijasPamatojums": f"Piemērots darbinieka labojums Nr. {top['id']} "
                                                           f"(līdzība {top['score']:.2f}): {top['reason'] or ''}".strip()}}

    # 2) the model, with the classifier (and its explanations), the submission types and the precedents
    if not text:
        return {"output": {**base, "klasifikacijasAvots": "noteikumi",
                           "klasifikacijasPamatojums": "Nav teksta; paliek noteikumu (DMN) klasifikācija."}}
    prec_txt = "\n\n".join(
        f"Precedent {p['id']} (similarity {p['score']}):\n  text: {p['excerpt'][:400]}\n"
        f"  wrongly proposed: {(p['predicted'] or {}).get('kods') or (p['predicted'] or {}).get('kategorija')}\n"
        f"  correct: {(p['corrected'] or {}).get('kods')}\n  why: {p['reason'] or '-'}"
        for p in precedents) or "(none)"
    veidi = await _submission_types(ref.get("avoti") or {})
    veidi_txt = "\n".join(
        line for v in veidi for line in [f"{v['kods']} | {v['nosaukums']}"] + _expl_lines(v["skaidr"])) or "(none)"
    from opendms.org_context import org_label
    instr = await _clerk_instruction(inp.get("documentId"), ctx.get("session_id"))
    ans = await _complete_json(
        (await package_prompt(package_id)).replace("{org}", await org_label()),
        f"--- CLASSIFIER ---\n{_code_lines(klas)}\n\n--- SUBMISSION TYPES ---\n{veidi_txt}\n\n"
        f"--- PRECEDENTS ---\n{prec_txt}\n\n"
        + (f"--- INSTRUCTION FROM THE CLERK WHO ENTERED THE DOCUMENT (take into account) ---\n{instr}\n\n" if instr else "")
        + f"--- DOCUMENT ---\n{text}\n--- END ---",
        max_tokens=2500, timeout=180.0) or {}

    def _conf(x) -> float:
        try:
            return round(max(0.0, min(1.0, float(x.get("parliecība", x.get("parlieciba", 0.7))))), 2)
        except (TypeError, ValueError):
            return 0.7

    raw = [x for x in (ans.get("kandidati") or []) if isinstance(x, dict)]
    if not raw and ans.get("kods"):          # answer in the earlier one-code shape
        raw = [ans]
    kandidati, noraiditi = [], []
    for x in raw:
        kods = str(x.get("kods") or "").strip()
        r = _result_from_code(klas, kods)
        if not r:
            noraiditi.append({"kods": kods, "iemesls": "nav izvēlams klasifikatora kods (nav sarakstā vai ir tikai kategorija)"})
        elif r["kods"] in [k["kods"] for k in kandidati]:
            noraiditi.append({"kods": kods, "iemesls": "atkārtojas"})
        elif len(kandidati) == 3:
            noraiditi.append({"kods": kods, "iemesls": "pārsniedz 3 kandidātus"})
        else:
            kandidati.append({**r, "parliecība": _conf(x), "pamatojums": str(x.get("pamatojums") or "")[:300],
                              "citats": str(x.get("citats") or "")[:200]})
    from opendms.uapf import trace as _trace
    await _trace.note(modelaKandidati=[str(x.get("kods") or "") for x in raw],
                      pienemti=[k["kods"] for k in kandidati], noraiditi=noraiditi)
    if not kandidati:
        return {"output": {**base, "klasifikacijasAvots": "noteikumi",
                           "klasifikacijasPamatojums": "Modelis neatgrieza derīgu kodu; paliek noteikumu (DMN) klasifikācija."}}
    top = kandidati[0]
    papildkodi = []
    for x in (ans.get("papildkodi") or [])[:5]:
        if not isinstance(x, dict):
            continue
        r = _result_from_code(klas, str(x.get("kods") or "").strip())
        if r and r["kods"] != top["kods"] and r["kods"] not in [k["kods"] for k in papildkodi]:
            papildkodi.append({**r, "pamatojums": str(x.get("pamatojums") or "")[:300],
                               "citats": str(x.get("citats") or "")[:200]})
    visi = [top] + papildkodi
    veids = str(ans.get("iesniegumaVeids") or "").strip().upper()
    if veidi and veids not in [v["kods"] for v in veidi]:
        veids = ""
    used = ans.get("precedents")
    if isinstance(used, int) and used in base["precedenti"]:
        await mark_applied([used])
    macita = await learned_route(package_id, top["kods"])
    return {"output": {
        **base,
        "joma": top["joma"], "kategorija": top["kategorija"], "kategorijasNosaukums": top["kategorijasNosaukums"],
        "kods": top["kods"], "kodaNosaukums": top["kodaNosaukums"],
        "confidence": top["parliecība"], "klasifikacijasAvots": "modelis",
        "piemerotsPrecedents": used if isinstance(used, int) else None,
        "klasifikacijasPamatojums": top["pamatojums"],
        # both answers are kept: the rule table's joma (ClassifyTopic) and the model's
        "jomaNoteikumi": inp.get("joma"), "kategorijaNoteikumi": inp.get("kategorija"),
        "kandidati": kandidati, "papildkodi": papildkodi,
        "visiKodi": ", ".join(c["kods"] for c in visi),
        "temas": _topic_facts(visi), "kategorijuSkaits": len({c["kategorija"] for c in visi}),
        "iesniegumaVeids": veids or None, "veidaPamatojums": str(ans.get("veidaPamatojums") or "")[:300],
        "macitaVieniba": (macita or {}).get("vieniba"), "macitaVienibaPamats": macita,
    }}


# ─────────────────────────── learning.record@1 ───────────────────────────

async def _record_scheme_correction(ctx: dict) -> dict:
    """learning.record for processes that classify against an institution's scheme
    (classification-*.xml, DVS format): the case code and/or the responsible unit were
    corrected. The correction is kept as a precedent with the reviewer and the reason; the
    corrected case brings its own unit and retention from the scheme."""
    from opendms.uapf import classification_scheme as cs
    inp = ctx.get("input") or {}
    new_code = (inp.get("labotsKods") or "").strip()
    new_unit = (inp.get("labotaVieniba") or "").strip()
    if not new_code and not new_unit:
        return {"output": {"labojumsSaglabats": False}}
    ref = await cs.reference(ctx.get("schema_ref"))
    cats = {c["kods"]: c for c in ref["kategorijas"]}
    units = ref["vienibas"] or {}
    old_code = inp.get("klasifikacijasIndekss")
    old_unit = inp.get("strukturvienibasKods") or next((k for k, v in units.items() if v == inp.get("strukturvieniba")), None)
    out: dict = {}
    if new_code and new_code != old_code:
        c = cats.get(new_code)
        if not c:
            raise ValueError(f"labotsKods {new_code} is not in the classification scheme")
        uid = c.get("vieniba") or ""
        out.update({"klasifikacijasIndekss": c["kods"], "klasifikacijasNosaukums": c["nosaukums"],
                    "klasifikacijasCels": c["cels"], "glabasanasTermins": c.get("glabasana") or "",
                    "strukturvienibasKods": uid, "strukturvieniba": units.get(uid) or uid})
    if new_unit and new_unit != (out.get("strukturvienibasKods") or old_unit):
        if units and new_unit not in units:
            raise ValueError(f"labotaVieniba {new_unit} is not among the scheme's units")
        out.update({"strukturvienibasKods": new_unit, "strukturvieniba": units.get(new_unit) or new_unit})
    if not out:
        return {"output": {"labojumsSaglabats": False}}
    kind = "klasifikacija" if "klasifikacijasIndekss" in out else "marsrutesana"
    predicted = {"kods": old_code, "klasifikacijasIndekss": old_code, "vieniba": old_unit,
                 "strukturvieniba": inp.get("strukturvieniba")}
    corrected = {"kods": out.get("klasifikacijasIndekss", old_code), "klasifikacijasIndekss": out.get("klasifikacijasIndekss", old_code),
                 "vieniba": out.get("strukturvienibasKods", old_unit),
                 "strukturvieniba": out.get("strukturvieniba", inp.get("strukturvieniba"))}
    pid = await record_precedent(
        package_id=await _package_of(ctx.get("session_id")),
        document_id=int(inp["documentId"]) if inp.get("documentId") else None,
        session_id=ctx.get("session_id"), kind=kind,
        text=inp.get("redactedContent") or inp.get("content") or inp.get("title") or "",
        predicted=predicted, corrected=corrected,
        reason=inp.get("labojumaIemesls") or inp.get("comment"), reviewer=inp.get("reviewer"))
    return {"output": {**out, "labojumsSaglabats": True, "precedents": pid, "labojumaVeids": kind, "labots": True,
                       "ieprieksejais": {k: v for k, v in predicted.items() if v}}}


async def handle_learning_record(ctx: dict) -> dict:
    """After a reviewer corrected the proposal (decision 'labots'): store the
    correction as a precedent and return the corrected values. They replace the
    proposal in the session; the process then re-routes (if only the topic was
    corrected) and records the result."""
    if any(f.startswith("classification") for f in parse_refs(ctx.get("schema_ref"))):
        return await _record_scheme_correction(ctx)
    inp = ctx.get("input") or {}
    new_code = (inp.get("labotsKods") or "").strip()
    new_unit = (inp.get("labotaVieniba") or "").strip()
    if not new_code and not new_unit:
        return {"output": {"labojumsSaglabats": False, "vienibaLabota": False}}
    ref = await reference_data(ctx.get("schema_ref"))
    klas, units = ref["klasifikators"], ref["vienibas"] or []

    predicted = {k: inp.get(k) for k in ("joma", "kategorija", "kods", "vieniba", "department",
                                          "klasifikacijasAvots", "piemerotsPrecedents")}
    corrected: dict = {}
    if new_code and new_code != (inp.get("kods") or ""):
        res = _result_from_code(klas, new_code) if klas else None
        if not res:
            raise ValueError(f"labotsKods {new_code} is not in the classifier")
        corrected.update(res)
    if new_unit and new_unit != (inp.get("vieniba") or ""):
        u = next((x for x in units if x["id"] == new_unit), None)
        if units and not u:
            raise ValueError(f"labotaVieniba {new_unit} is not in the organisation register")
        corrected.update({"vieniba": new_unit, "department": (u or {}).get("nosaukums") or new_unit})
    if not corrected:
        return {"output": {"labojumsSaglabats": False, "vienibaLabota": False}}

    kind = "klasifikacija" if "kods" in corrected else "marsrutesana"
    # what the record says is right, in full
    full = {"kods": corrected.get("kods", inp.get("kods")), "joma": corrected.get("joma", inp.get("joma")),
            "kategorija": corrected.get("kategorija", inp.get("kategorija")),
            # a new unit only when the reviewer chose one; otherwise the routing
            # table decides again from the corrected joma
            "vieniba": corrected.get("vieniba") if "vieniba" in corrected else (None if "kods" in corrected else inp.get("vieniba"))}
    pid = await record_precedent(
        package_id=await _package_of(ctx.get("session_id")),
        document_id=int(inp["documentId"]) if inp.get("documentId") else None,
        session_id=ctx.get("session_id"), kind=kind,
        text=inp.get("redactedContent") or inp.get("content") or "",
        predicted=predicted, corrected=full,
        reason=inp.get("labojumaIemesls") or inp.get("comment"), reviewer=inp.get("reviewer"))

    return {"output": {**corrected, "labojumsSaglabats": True, "precedents": pid, "labojumaVeids": kind,
                       "vienibaLabota": "vieniba" in corrected, "labots": True,
                       "ieprieksejais": {k: v for k, v in predicted.items() if v is not None}}}
