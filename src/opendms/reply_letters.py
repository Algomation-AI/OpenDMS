"""Atbildes projekts — the reply letter drafted from the routing proposal and the legal analysis.

Prepared right after the legal analysis, before anyone confirms the routing, so the lawyer
sees the proposed reply together with the routing proposal. Scenarios (routing outcome):

  S1 uzsakt-parbaudi        — pārbaudes lietas ierosināšana        (iestādes normatīvais regulējums)
  S2 virzit-izskatisanai     — iesniegums pieņemts izskatīšanai       (IL 5. panta 3. daļa)
     manuala-izvertesana     — the same letter (the reply on the substance follows)
  S3 parsutit-citai-iestadei — pārsūtīšana: paziņojums iesniedzējam + pavadvēstule iestādei (IL 4. panta 1. daļa)
  S4 atteikt                 — atteikums ierosināt pārbaudes lietu   (iestādes normatīvais regulējums)

The fixed legal wording is in the scenario below; the model (the analysis model) writes only the
variable parts from the legal analysis — never from the letter text — and may rely only on units
the analysis verified plus the scenario's statutory units, which are verified again here.
The letterhead is a marked SAMPLE until the institution provides its official blank (.dotx).
Nothing is sent: the draft is advice for the lawyer, kept in documents.metadata.atbildes_projekts.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from opendms.database import get_pool

logger = logging.getLogger(__name__)
RIGA = ZoneInfo("Europe/Riga")
MODEL = os.getenv("OPENDMS_LLM_MODEL_ANALYSIS") or None
_sem = asyncio.Semaphore(3)
MONTHS = ["janvāris", "februāris", "marts", "aprīlis", "maijs", "jūnijs", "jūlijs", "augusts",
          "septembris", "oktobris", "novembris", "decembris"]
MONTHS_LOC = ["janvārī", "februārī", "martā", "aprīlī", "maijā", "jūnijā", "jūlijā", "augustā",
              "septembrī", "oktobrī", "novembrī", "decembrī"]

SCENARIOS: dict[str, dict] = {
    "S1": {"nosaukums": "Pārbaudes lietas ierosināšana", "virsraksts": "Par pārbaudes lietas ierosināšanu",
           "pamats": [],
           "lauki": {"butiba": "teikuma turpinājums pēc vārda „kurā”, piem. „Jūs lūdzat izvērtēt …”", "pamatojums": "2–3 teikumi: kāpēc jautājums atbilst iestādes funkcijām un ko pārbaudes lietā vērtēs"}},
    "S2": {"nosaukums": "Iesniegums pieņemts izskatīšanai", "virsraksts": "Par iesnieguma izskatīšanu",
           "pamats": ["lv-lik-2007-09-27.art5.d3"],
           "lauki": {"butiba": "teikuma turpinājums pēc vārda „kurā”, piem. „Jūs lūdzat izvērtēt …”", "pamatojums": "1–2 teikumi: kādus jautājumus iestāde izvērtēs"}},
    "S3": {"nosaukums": "Pārsūtīšana citai iestādei", "virsraksts": "Par iesnieguma pārsūtīšanu",
           "pamats": ["lv-lik-2007-09-27.art4.d1"],
           "lauki": {"butiba": "teikuma turpinājums pēc vārda „kurā”, piem. „Jūs lūdzat izvērtēt …”", "iestade": {"nom": "kompetentās iestādes nosaukums nominatīvā", "gen": "ģenitīvā (… kompetencē)", "dat": "datīvā (pārsūtīts …)"},
                     "butibaIestadei": "teikuma turpinājums pēc vārda „kurā” trešajā personā, piem. „iesniedzējs lūdz …”",
                     "pamatojums": "1–2 teikumi: kāpēc jautājums ir šīs iestādes kompetencē"}},
    "S4": {"nosaukums": "Atteikums ierosināt pārbaudes lietu", "virsraksts": "Par atteikumu ierosināt pārbaudes lietu",
           "pamats": [],
           "lauki": {"butiba": "teikuma turpinājums pēc vārda „kurā”, piem. „Jūs lūdzat izvērtēt …”", "pamatojums": "2–3 teikumi: kāpēc pārbaudes lietu neierosina",
                     "kurVersties": "1–2 teikumi: kur un kā persona var aizstāvēt savas tiesības"}},
}
OUTCOME_SCENARIO = {"uzsakt-parbaudi": "S1", "virzit-izskatisanai": "S2", "manuala-izvertesana": "S2",
                    "parsutit-citai-iestadei": "S3", "atteikt": "S4"}

SLOTS_PROMPT = """Tu esi iestādes jurists un sagatavo atbildes vēstules projektu iesniedzējam.
Vēstules veids: {nosaukums}. Vēstules pastāvīgo tekstu un tiesisko pamatu raksta veidne; tu raksti tikai mainīgās daļas.
Tev dota juridiskās analīzes informācija (bez personas datiem) un pārbaudītu tiesību vienību saraksts (id, akts, vieta, teksts).
Noteikumi:
- Formāla, lietišķa latviešu valoda, uzrunā „Jūs” ar lielo burtu; bez personas datiem, bez vārdiem un adresēm.
- Tiesību normas pieminē tikai no dotā saraksta; tekstā nosauc aktu un pantu vārdiski (piem. „Bērnu tiesību aizsardzības likuma 33. panta otrā daļa”), bez id.
- Neizdomā faktus, kuru nav analīzē; nesoli konkrētu rezultātu.
- Laukā "atsauces" norādi VISU vienību id, kuras pieminēji tekstā (tikai no saraksta).
- Neatkārto veidnes teikumus: veidne jau satur saņemšanas teikumu, scenārija tiesisko pamatu un termiņus.
Atbildi tikai ar JSON ar laukiem:
{lauki_json}"""


def _cont(t: str) -> str:
    """Continuation after „kurā”: lower-case the first word unless it is the polite „Jūs…”."""
    t = (t or "").strip().rstrip(".")
    return t if not t or t.startswith(("Jūs", "Jums", "Jūsu")) else t[0].lower() + t[1:]


ACT_RE = __import__("re").compile(r"([A-ZĀČĒĢĪĶĻŅŠŪŽ][\wāčēģīķļņšūž\- ]*?(?:likum[a-zāēīū]*|noteikum[a-zāēīū]*|kodeks[a-zāēīū]*|Satversm[a-zāēīū]*))\s+(\d+(?:\.\d)?)\.\s*pant")


def check_mentions(paragraphs: list[str], cits: dict) -> tuple[list[str], list[str]]:
    """Article mentions in the model-written text → (verified unit ids, unverified mentions).
    The act is matched by word stems (Latvian case endings differ: „likums” / „likuma”)."""
    import re
    stem = lambda ws: [w[:5].lower() for w in ws]
    ok, bad = [], []
    for t in paragraphs:
        for m in ACT_RE.finditer(t or ""):
            words, art = m.group(1).split(), m.group(2)
            hits = []
            for a in cits.values():
                tw = (a.get("akts") or "").split()
                if tw and len(words) >= len(tw) and stem(words[-len(tw):]) == stem(tw) \
                        and re.match(rf"^{re.escape(art)}\.\s*pants", a.get("vieta") or ""):
                    hits.append(a["id"])
            if hits:
                ok += hits
            else:
                bad.append(" ".join(words[-4:]) + f" {art}. pants")
    return list(dict.fromkeys(ok)), list(dict.fromkeys(bad))


def lv_date(d: datetime, locative: bool = False) -> str:
    return f"{d.year}. gada {d.day}. {(MONTHS_LOC if locative else MONTHS)[d.month - 1]}"


async def _set(doc_id: int, value: dict) -> None:
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                        json.dumps({"atbildes_projekts": value}, ensure_ascii=False, default=str), doc_id)


def _letters(sc: str, d: dict, f: dict, institution: Optional[str]) -> list[dict]:
    """Paragraphs of the letter(s) for the scenario. d = document facts, f = model-written fields."""
    received = d["sanemts"]
    lead = (f"Iestāde {received} saņēma Jūsu iesniegumu (reģistrēts ar Nr. {d['nr']})"
            + (f", kurā {_cont(f['butiba'])}" if f.get("butiba") else "") + ".")
    lead = lead.replace("..", ".")
    to_person = {"adresats": d["adresats"], "adrese": d["adrese"]}
    if sc == "S1":
        body = [lead,
                "Izvērtējot iesniegumu, iestāde ir ierosinājusi pārbaudes lietu, "
                "jo iesniegumā norādītais jautājums atbilst iestādes funkcijām un uzdevumiem un to ir iespējams risināt.",
                f.get("pamatojums") or "",
                "Par pārbaudes lietas izskatīšanas gaitu un rezultātu Jūs tiksiet informēts."]
        return [{"veids": "iesniedzejam", "nosaukums": "Paziņojums iesniedzējam", **to_person,
                 "virsraksts": SCENARIOS[sc]["virsraksts"], "rindkopas": [p for p in body if p]}]
    if sc == "S2":
        body = [lead,
                f"Informējam, ka iesniegums ir pieņemts izskatīšanai un nodots {d['strukturvieniba_dat'] or 'atbildīgajai struktūrvienībai'}.",
                f.get("pamatojums") or "",
                "Atbildi pēc būtības sniegsim Iesniegumu likuma 5. panta trešajā daļā noteiktajā termiņā. Ja atbildes sagatavošanai būs "
                "nepieciešama papildu informācija vai sadarbība ar citām iestādēm, atbildi sniegsim mēneša laikā no iesnieguma saņemšanas dienas."]
        return [{"veids": "iesniedzejam", "nosaukums": "Paziņojums iesniedzējam", **to_person,
                 "virsraksts": SCENARIOS[sc]["virsraksts"], "rindkopas": [p for p in body if p]}]
    if sc == "S3":
        ii = institution if isinstance(institution, dict) else {"nom": institution, "gen": institution, "dat": institution}
        nom, gen, dat = (ii.get("nom") or "[kompetentā iestāde]"), (ii.get("gen") or "[kompetentās iestādes]"), (ii.get("dat") or "[kompetentajai iestādei]")
        inst = dat
        body = [lead,
                f"Izvērtējot iesniegumu, konstatējām, ka tajā norādītā jautājuma izskatīšana ir {gen} kompetencē.",
                f.get("pamatojums") or "",
                f"Saskaņā ar Iesniegumu likuma 4. panta pirmo daļu Jūsu iesniegums ir pārsūtīts {inst}, kas to izskatīs un atbilstoši "
                "kompetencei sniegs Jums atbildi. Atbildes sniegšanas termiņu skaita no dienas, kad kompetentā iestāde ir saņēmusi pārsūtīto iesniegumu."]
        cover = [f"Iestādē {received} saņemts iesniegums (reģistrēts ar Nr. {d['nr']})"
                 + (f", kurā {_cont(f.get('butibaIestadei') or '')}" if f.get("butibaIestadei") else "") + ".",
                 f.get("pamatojums") or "",
                 "Saskaņā ar Iesniegumu likuma 4. panta pirmo daļu pārsūtām iesniegumu izskatīšanai atbilstoši Jūsu kompetencei. "
                 "Par iesnieguma pārsūtīšanu iesniedzējs ir informēts.",
                 "Pielikumā: iesniegums."]
        return [{"veids": "iesniedzejam", "nosaukums": "Paziņojums iesniedzējam", **to_person,
                 "virsraksts": SCENARIOS[sc]["virsraksts"], "rindkopas": [p.replace("..", ".") for p in body if p]},
                {"veids": "iestadei", "nosaukums": "Pavadvēstule iestādei", "adresats": nom, "adrese": "[iestādes e-adrese]",
                 "virsraksts": "Par iesnieguma pārsūtīšanu izskatīšanai", "rindkopas": [p.replace("..", ".") for p in cover if p]}]
    body = [lead,
            "Iestāde, izskatot iesniegumu, ierosina pārbaudes lietu, "
            "ja tas atbilst iestādes funkcijām un uzdevumiem un personas norādīto jautājumu ir iespējams risināt.",
            f.get("pamatojums") or "",
            "Ņemot vērā minēto, pārbaudes lieta netiek ierosināta.",
            f.get("kurVersties") or ""]
    return [{"veids": "iesniedzejam", "nosaukums": "Paziņojums iesniedzējam", **to_person,
             "virsraksts": SCENARIOS["S4"]["virsraksts"], "rindkopas": [p for p in body if p]}]


SCENARIOS_PATH = "resources/atbildes-scenariji.yaml"


async def _package_scenarios() -> Optional[dict]:
    """An institution's own reply scenarios as data in its ProcessGit package (resources/atbildes-scenariji.yaml):
    outcome → scenario, letter templates with placeholders, fields the model writes, statutory units (VRI)."""
    try:
        import yaml
        from opendms.legal_analysis import PKG
        from opendms.uapf.learning import package_text
        t = await package_text(PKG, SCENARIOS_PATH)
        return yaml.safe_load(t) if t else None
    except Exception as e:
        logger.info("atbildes scenāriji no paketes nav nolasīti: %s", e)
        return None


class _Safe(dict):
    def __missing__(self, k):
        return "[" + k + "]"


def _iestade_name(v) -> str:
    """Letterhead institution: the package's scenario file names it (a string, or {nom: …})."""
    if isinstance(v, dict):
        return v.get("nom") or v.get("nosaukums") or ""
    return v or ""


def _render(spec: dict, ctx: dict) -> list[dict]:
    out = []
    for L in spec.get("vestules") or []:
        paras = []
        for p in L.get("rindkopas") or []:
            text = str(p).format_map(_Safe(ctx)).replace("..", ".").strip()
            if text and "[" + "]" not in text and not (text.startswith("[") and text.endswith("]")):
                paras.append(text)
        out.append({"veids": L.get("veids", "adresatam"), "nosaukums": L.get("nosaukums", "Vēstule"),
                    "adresats": str(L.get("adresats", "{adresats}")).format_map(_Safe(ctx)),
                    "adrese": str(L.get("adrese", "{adrese}")).format_map(_Safe(ctx)),
                    "virsraksts": str(L.get("virsraksts", spec.get("virsraksts", ""))).format_map(_Safe(ctx)),
                    "rindkopas": paras})
    return out


async def _draft_package(doc_id: int, conf: dict, scenario: Optional[str], actor_id: Optional[int], started) -> dict:
    """The same steps as draft(), with the institution's scenarios and templates from its package."""
    from opendms.ai import _complete_json, _cfg
    from opendms.connectors import runtime
    pool = await get_pool()
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT id, registration_number, created_at, metadata FROM documents WHERE id = $1", doc_id)
    m = json.loads(row["metadata"]) if isinstance(row["metadata"], str) else (row["metadata"] or {})
    ja = m.get("juridiska_analize") or {}
    if ja.get("stavoklis") != "gatavs":
        raise ValueError("dokumenta analīze nav gatava — atbildes projektu gatavo pēc tās")
    routing = m.get("uapf_result") or {}
    outcome = ja.get("ieteicamaisIznakums") or routing.get("outcome")
    sc = scenario or (conf.get("iznakumi") or {}).get(outcome)
    if not sc:
        value = {"stavoklis": "nav-vajadzigs", "analizesIznakums": outcome,
                 "scenariji": [[k, v.get("nosaukums", k)] for k, v in (conf.get("scenariji") or {}).items()],
                 "pamatojums": (conf.get("bez_atbildes") or {}).get(outcome) or "Šim iznākumam atbildes vēstule nav paredzēta.",
                 "sakts": started.isoformat(timespec="seconds"), "pabeigts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        await _set(doc_id, value)
        return value
    spec = (conf.get("scenariji") or {})[sc]
    cits = {a["id"]: a for a in ja.get("atsauces") or []}
    if spec.get("pamats"):
        v = await runtime.run("corpusx", "verify", {"ids": spec["pamats"]}, {"trace_id": f"atbilde-{doc_id}"})
        for a in v.data.get("atsauces") or []:
            cits[a["id"]] = a
        if any(p not in cits for p in spec["pamats"]):
            raise RuntimeError("scenārija tiesiskais pamats CorpusX nav pārbaudīts")
    listing = "\n".join(f"[{i}] {a.get('akts')}, {a.get('vieta')}: {(a.get('teksts') or '')[:500]}" for i, a in cits.items())
    sem = ((m.get("semantika") or {}).get("lokals") or {})
    summ = (sem.get("kopsavilkums") or {}).get("teksts") if isinstance(sem.get("kopsavilkums"), dict) else sem.get("kopsavilkums")
    facts = "\n".join([f"Dokumenta būtība: {ja.get('butiba') or ''}", f"Sūtītājs: {ja.get('iestade') or '—'}",
                        f"Semantiskais kopsavilkums: {summ or '—'}", f"Analīzes kopsavilkums: {ja.get('kopsavilkums') or ''}",
                        f"Trūkstošie fakti: {'; '.join(ja.get('nepieciesamiFakti') or []) or '—'}"]
                       + [f"Jautājums: {q.get('jautajums')} — {q.get('vertejums') or ''}" for q in ja.get("jautajumi") or []])
    lauki = dict(spec.get("lauki") or {}, atsauces="[id saraksts]")
    prompt = str(conf.get("uzvedne") or SLOTS_PROMPT).replace("{nosaukums}", spec.get("nosaukums", sc)).replace(
        "{lauki_json}", json.dumps(lauki, ensure_ascii=False))
    f = None
    for _ in range(2):
        f = await _complete_json(prompt, f"{facts}\n\nPārbaudītās vienības:\n{listing}", max_tokens=3500, timeout=200, model=MODEL)
        if f and all(f.get(k) for k in (spec.get("obligati") or [])):
            break
    if not f:
        raise ValueError("modelis nesagatavoja vēstules mainīgās daļas")
    used = [i for i in (f.get("atsauces") or []) if i in cits]
    basis = list(dict.fromkeys((spec.get("pamats") or []) + used))
    sender = m.get("sender") or {}
    now = datetime.now(RIGA)
    recv = row["created_at"].astimezone(RIGA) if row["created_at"] else now
    t = m.get("termins") or {}
    ctx = {"iestade_nosaukums": conf.get("iestade") or "", "sanemts": lv_date(recv, locative=True), "nr": row["registration_number"],
           "adresats": sender.get("organization") or ja.get("iestade") or sender.get("name") or "[adresāts]",
           "adrese": sender.get("eAddress") or sender.get("email") or "[e-adrese]",
           "strukturvieniba": routing.get("strukturvieniba") or routing.get("department") or "",
           "lieta": routing.get("klasifikacijasIndekss") or "", "atbildes_termins": t.get("atbildesTermins") or "",
           **{k: (v if isinstance(v, str) else ", ".join(v) if isinstance(v, list) else "") for k, v in f.items() if k != "atsauces"}}
    if isinstance(f.get("iestade"), dict):
        ctx.update({f"iestade_{k}": v for k, v in f["iestade"].items()})
    letters = _render(spec, ctx)
    written = [ctx.get(k) or "" for k in (spec.get("lauki") or {})]
    mentioned, unverified = check_mentions(written, cits)
    basis = list(dict.fromkeys(basis + mentioned))
    value = {"stavoklis": "gatavs", "scenarijs": sc, "scenarijaNosaukums": spec.get("nosaukums", sc),
             "scenariji": [[k, v.get("nosaukums", k)] for k, v in (conf.get("scenariji") or {}).items()],
             "virziba": routing.get("plusma") or routing.get("outcome"), "analizesIznakums": outcome,
             "datums": lv_date(now), "uzIesniegumu": {"nr": row["registration_number"], "datums": lv_date(recv)},
             "vestules": letters, "pamats": basis, "atsauces": [cits[i] for i in basis if i in cits],
             "nepārbaudītiPieminējumi": unverified, "avots": SCENARIOS_PATH,
             "modelis": f"{_cfg().get('provider')}/{MODEL or _cfg().get('model')}",
             "sakts": started.isoformat(timespec="seconds"), "pabeigts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "veidlapa": conf.get("veidlapa") or "SINTĒTISKS PARAUGS — iestādes oficiālā veidlapa vēl nav saņemta",
             "iestade": _iestade_name(conf.get("iestade"))}
    await _set(doc_id, value)
    async with pool.acquire() as c:
        await c.execute("""INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
                           VALUES ($1, 'AtbildesProjektsSagatavots', $2, FALSE, $3)""",
                        doc_id, actor_id, json.dumps({"scenarijs": sc, "vestules": len(letters), "pamats": basis}))
    return value


async def draft(doc_id: int, scenario: Optional[str] = None, actor_id: Optional[int] = None) -> dict:
    from opendms.ai import _complete_json, _cfg
    from opendms.connectors import runtime

    async with _sem:
        started = datetime.now(timezone.utc)
        await _set(doc_id, {"stavoklis": "notiek", "sakts": started.isoformat(timespec="seconds")})
        conf = await _package_scenarios()
        if conf:
            try:
                return await _draft_package(doc_id, conf, scenario, actor_id, started)
            except Exception as e:
                logger.exception("atbildes projekts %s neizdevās", doc_id)
                value = {"stavoklis": "kluda", "kluda": str(e)[:500], "sakts": started.isoformat(timespec="seconds")}
                await _set(doc_id, value)
                return value
        try:
            pool = await get_pool()
            async with pool.acquire() as c:
                row = await c.fetchrow("SELECT id, registration_number, created_at, metadata FROM documents WHERE id = $1", doc_id)
            m = json.loads(row["metadata"]) if isinstance(row["metadata"], str) else (row["metadata"] or {})
            ja = m.get("juridiska_analize") or {}
            if ja.get("stavoklis") != "gatavs":
                raise ValueError("juridiskā analīze nav gatava — atbildes projektu gatavo pēc tās")
            routing = m.get("uapf_result") or {}
            sc = scenario or OUTCOME_SCENARIO.get(routing.get("outcome") or "", "S2")
            spec = SCENARIOS[sc]

            # verified units: the analysis' citations + the scenario's statutory units (fetched again)
            cits = {a["id"]: a for a in ja.get("atsauces") or []}
            v = await runtime.run("corpusx", "verify", {"ids": spec["pamats"]}, {"trace_id": f"atbilde-{doc_id}"})
            for a in v.data.get("atsauces") or []:
                cits[a["id"]] = a
            if any(p not in cits for p in spec["pamats"]):
                raise RuntimeError("scenārija tiesiskais pamats CorpusX nav pārbaudīts")

            listing = "\n".join(f"[{i}] {a.get('akts')}, {a.get('vieta')}: {(a.get('teksts') or '')[:500]}" for i, a in cits.items())
            facts = "\n".join([f"Iesnieguma būtība: {ja.get('butiba') or ''}", f"Iestāde, par kuru sūdzas: {ja.get('iestade') or '—'}",
                               f"Kopsavilkums: {ja.get('kopsavilkums') or ''}"]
                              + [f"Jautājums: {q.get('jautajums')} — {q.get('vertejums') or ''}" for q in ja.get("jautajumi") or []])
            lauki = dict(spec["lauki"], atsauces="[id saraksts]")
            f = None
            for _ in range(2):
                f = await _complete_json(
                    SLOTS_PROMPT.format(nosaukums=spec["nosaukums"], lauki_json=json.dumps(lauki, ensure_ascii=False)),
                    f"{facts}\n\nPārbaudītās vienības:\n{listing}", max_tokens=3500, timeout=200, model=MODEL)
                if f and f.get("pamatojums"):
                    break
            if not f:
                raise ValueError("modelis nesagatavoja vēstules mainīgās daļas")
            used = [i for i in (f.get("atsauces") or []) if i in cits]
            basis = list(dict.fromkeys(spec["pamats"] + used))

            sender = m.get("sender") or {}
            now = datetime.now(RIGA)
            recv = row["created_at"].astimezone(RIGA) if row["created_at"] else now
            dept = routing.get("department")
            facts_d = {"nr": row["registration_number"], "sanemts": lv_date(recv, locative=True),
                       "adresats": sender.get("name") or "[Iesniedzēja vārds, uzvārds]",
                       "adrese": sender.get("eAddress") or sender.get("email") or "[adrese]",
                       "strukturvieniba_dat": (dept + "i") if dept and dept.endswith("a") else dept}
            letters = _letters(sc, facts_d, f, f.get("iestade") or ja.get("kompetentaIestade"))
            written = [f.get(k) or "" for k in ("pamatojums", "kurVersties", "butiba", "butibaIestadei")]
            mentioned, unverified = check_mentions(written, cits)
            basis = list(dict.fromkeys(basis + mentioned))
            value = {
                "stavoklis": "gatavs", "scenarijs": sc, "scenarijaNosaukums": spec["nosaukums"],
                "virziba": routing.get("outcome"), "analizesIznakums": ja.get("ieteicamaisIznakums"),
                "datums": lv_date(now), "uzIesniegumu": {"nr": row["registration_number"], "datums": lv_date(recv)},
                "vestules": letters, "pamats": basis, "atsauces": [cits[i] for i in basis],
                "nepārbaudītiPieminējumi": unverified,
                "modelis": f"{_cfg().get('provider')}/{MODEL or _cfg().get('model')}",
                "sakts": started.isoformat(timespec="seconds"),
                "pabeigts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "veidlapa": "SINTĒTISKS PARAUGS — iestādes oficiālā veidlapa vēl nav saņemta",
            }
            await _set(doc_id, value)
            async with pool.acquire() as c:
                await c.execute("""INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
                                   VALUES ($1, 'AtbildesProjektsSagatavots', $2, FALSE, $3)""",
                                doc_id, actor_id, json.dumps({"scenarijs": sc, "vestules": len(letters), "pamats": basis}))
            return value
        except Exception as e:
            logger.exception("atbildes projekts %s neizdevās", doc_id)
            value = {"stavoklis": "kluda", "kluda": str(e)[:500], "sakts": started.isoformat(timespec="seconds")}
            await _set(doc_id, value)
            return value


def start(doc_id: int, scenario: Optional[str] = None, actor_id: Optional[int] = None) -> None:
    try:
        asyncio.get_running_loop().create_task(draft(int(doc_id), scenario, actor_id))
    except Exception:
        logger.exception("atbildes projekts: neizdevās sākt %s", doc_id)


def render_docx(ap: dict, index: int = 0) -> bytes:
    """One letter of the draft as a Word document on the (sample) letterhead."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor

    L = (ap.get("vestules") or [])[index]
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(3), Cm(1.5), Cm(2), Cm(2)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(12)

    def para(text="", bold=False, size=None, align=None, italic=False, color=None, space_after=6):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold, r.italic = bold, italic
        if size: r.font.size = Pt(size)
        if color: r.font.color.rgb = RGBColor(*color)
        if align is not None: p.alignment = align
        p.paragraph_format.space_after = Pt(space_after)
        return p

    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = hp.add_run((ap.get("iestade") or "Iestāde").upper()); r.bold = True; r.font.size = Pt(14)
    h2 = sec.header.add_paragraph(); h2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r2 = h2.add_run(ap.get("veidlapa") or ""); r2.font.size = Pt(8); r2.font.color.rgb = RGBColor(0xB0, 0x30, 0x30)

    para("PROJEKTS", bold=True, size=9, color=(0xB0, 0x30, 0x30), align=WD_ALIGN_PARAGRAPH.RIGHT)
    para("Rīgā", space_after=0)
    para(f"{ap.get('datums')}  Nr. [piešķir, reģistrējot]", space_after=12)
    para(L.get("adresats") or "", bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=0)
    para(L.get("adrese") or "", align=WD_ALIGN_PARAGRAPH.RIGHT, space_after=12)
    u = ap.get("uzIesniegumu") or {}
    para(f"Uz {u.get('datums')} iesniegumu (reģ. Nr. {u.get('nr')})", italic=True, space_after=12)
    para(L.get("virsraksts") or "", bold=True, space_after=12)
    for t in L.get("rindkopas") or []:
        p = para(t, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        p.paragraph_format.first_line_indent = Cm(1.25)
    para("", space_after=18)
    p = para("[Amats]\t\t\t\t\t\t[Vārds Uzvārds]", space_after=24)
    para("DOKUMENTS IR PARAKSTĪTS AR DROŠU ELEKTRONISKO PARAKSTU UN SATUR LAIKA ZĪMOGU", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
    if ap.get("atsauces"):
        para("Normatīvais pamats (pārbaudīts CorpusX):", bold=True, size=9, space_after=2)
        for a in ap["atsauces"]:
            para(f"{a.get('akts')}, {a.get('vieta')} — {a.get('atsauce')}; teksta SHA-256 {str(a.get('tekstaSha256'))[:16]}…; {a.get('parluks')}",
                 size=8, space_after=0)
    para("", space_after=6)
    para("[Izpildītāja vārds, uzvārds, tālrunis, e-pasts]", size=9)

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def plain_text(ap: dict, index: int = 0) -> str:
    """The letter as text (the outgoing process keeps this in uapf_draft; the Word file is the document)."""
    L = (ap.get("vestules") or [])[index]
    u = ap.get("uzIesniegumu") or {}
    parts = ["Rīgā", f"{ap.get('datums')}  Nr. [piešķir, reģistrējot]", "", L.get("adresats") or "", L.get("adrese") or "", "",
             f"Uz {u.get('datums')} iesniegumu (reģ. Nr. {u.get('nr')})", "", L.get("virsraksts") or "", ""]
    parts += [p + "\n" for p in L.get("rindkopas") or []]
    parts += ["", "[Amats]\t\t\t[Vārds Uzvārds]"]
    return "\n".join(parts)


async def approve(doc_id: int, actor: dict) -> dict:
    """The lawyer accepts the draft: it becomes the reply draft of the outgoing-document process
    (lv.example.izejosa-dokumenta-aprite), which creates the outgoing DVS document with the Word
    file(s) and takes it through approval (vīza), signature and sending."""
    from opendms.uapf.bridge import _dispatch_trigger, find_matching_triggers
    pool = await get_pool()
    async with pool.acquire() as c:
        row = await c.fetchrow("SELECT * FROM documents WHERE id = $1", doc_id)
    if not row:
        raise LookupError("dokuments nav atrasts")
    d = dict(row)
    m = json.loads(d["metadata"]) if isinstance(d["metadata"], str) else (d["metadata"] or {})
    ap = m.get("atbildes_projekts") or {}
    if ap.get("stavoklis") != "gatavs":
        raise ValueError("atbildes projekts nav sagatavots")
    if (m.get("atbilde") or {}).get("documentId"):
        raise ValueError("izejošais dokuments jau ir izveidots")
    draft_meta = {"templateId": f"AP-{ap['scenarijs']}", "templateVersion": "atbildes-projekts",
                  "templateSynthetic": True, "text": plain_text(ap, 0),
                  "source": "atbildes projekts (CorpusX)", "approvedBy": actor.get("email"),
                  "approvedAt": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    async with pool.acquire() as c:
        await c.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                        json.dumps({"uapf_draft": draft_meta}, ensure_ascii=False), doc_id)
        await c.execute("""INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
                           VALUES ($1, 'AtbildesProjektsApstiprinats', $2, FALSE, $3)""",
                        doc_id, actor.get("id"), json.dumps({"scenarijs": ap["scenarijs"], "vestules": len(ap.get("vestules") or [])}))
    m["uapf_draft"] = draft_meta
    d["metadata"] = m
    d["source_package"] = "lv.example.atbildes-projekts"
    triggers = [t for t in await find_matching_triggers("document.decided", d)
                if t["package_id"] == "lv.example.izejosa-dokumenta-aprite"]
    if not triggers:
        raise RuntimeError("izejošā dokumenta aprites process nav pieslēgts")
    asyncio.get_running_loop().create_task(_dispatch_trigger(triggers[0], d))
    return {"ok": True, "process": triggers[0]["package_id"]}
