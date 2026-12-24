"""Juridiskā analīze — the legal analysis of an incoming letter, from CorpusX.

Runs when routing has produced its proposal (uapf.review.requested), so the analysis
is there when the lawyer opens the letter. Steps:

  1. the letter text with personal data masked (the same redaction as for routing);
  2. the model lists the legal questions the letter raises, each with a search query;
  3. CorpusX search per question: norms (laws, MK noteikumi) and practice
     (ombudsman practice, Satversmes tiesa, Augstākā tiesa);
  4. the model writes the analysis, citing ONLY units from step 3 by their id;
  5. every cited unit is fetched again from CorpusX (connector `verify`): the stored
     citation keeps the verbatim text, its SHA-256, the act's version date and the
     CorpusX dataset commit. A citation that is not in the search results or does not
     verify is removed from the text and listed as rejected.

The result is kept in documents.metadata.juridiska_analize; the event
JuridiskaAnalizeSagatavota records it. The instructions come from the routing package
in ProcessGit (resources/uzvednes/juridiska-analize.md); the text below is the fallback.
The model never sees personal data, and nothing here decides anything — the analysis
is advice for the lawyer.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Optional

from opendms.database import get_pool

logger = logging.getLogger(__name__)
PKG = os.getenv("OPENDMS_SATURS_PACKAGE", "lv.example.iesnieguma-virzisana")
PROMPT_PATH = "resources/uzvednes/juridiska-analize.md"
# An institution's package may define its own document analysis instead (title, outcomes, CorpusX kinds
# in the header above "---"): resources/uzvednes/dokumenta-analize.md is read first.
PROMPT_PATHS = ("resources/uzvednes/dokumenta-analize.md", PROMPT_PATH)
CONFIG: dict = {}
NORM_KINDS = "law,mkn"
PRACTICE_KINDS = "tb,st,at"
MAX_QUESTIONS = 5
# Modelis analīzei (vārtejas nosaukums); tukšs = DVS noklusējuma modelis. Personas datu aizklāšana
# vienmēr notiek ar noklusējuma modeli, tāpēc šim modelim tiek tikai aizklāts teksts un CorpusX vienības.
ANALYSIS_MODEL = os.getenv("OPENDMS_LLM_MODEL_ANALYSIS") or None
_sem = asyncio.Semaphore(3)

QUESTIONS_PROMPT = """Tu esi iestādes jurista palīgs. Tev dots iesnieguma teksts ar aizklātiem personas datiem.
Nosaki, kādus juridiskus jautājumus iesniegums uzdod iestādei (ne vairāk kā 5, svarīgākais pirmais).
Katram jautājumam uzraksti īsu meklēšanas vaicājumu latviski tiesību normu atrašanai (3–8 atslēgvārdi, juridiski termini, nevis personu vai iestāžu vārdi).
Atbildi tikai ar JSON:
{"jautajumi": [{"jautajums": "<viens teikums>", "vaicajums": "<atslēgvārdi>"}], "iestade": "<iestāde, par kuras rīcību sūdzas, vai null>", "butiba": "<viens neitrāls teikums par iesnieguma būtību>"}"""

QUESTION_PROMPT = """Tu esi iestādes jurista palīgs. Izvērtē VIENU iesnieguma juridisko jautājumu.
Tev dots: iesnieguma būtība, jautājums un CorpusX atrastās vienības (id un teksts).
Noteikumi:
- Atsaucies TIKAI uz dotajām vienībām, norādot to precīzu id. Neizdomā normas, pantus vai lietas, kuru nav sarakstā.
- Izmanto tikai tās vienības, kuru teksts tiešām attiecas uz jautājumu: ne vairāk kā 4 normas un 3 prakses vienības.
- "kapec" — viens īss teikums. Ja piemērotu vienību nav, to pasaki laukā "trukst".
- Raksti lietišķā, formālā latviešu valodā, bez personas datiem.
Atbildi tikai ar JSON:
{"normas": [{"id": "...", "kapec": "..."}], "prakse": [{"id": "...", "kapec": "..."}],
 "vertejums": "<2–4 teikumi>", "trukst": "<kas vēl jānoskaidro vai null>"}"""

SUMMARY_PROMPT = """Tu esi iestādes jurista palīgs. Tev doti iesnieguma juridiskie jautājumi un katra jautājuma izvērtējums ar atsaucēm (id).
Sagatavo kopsavilkumu un ieteikumu, kā iesniegumu virzīt. Atsaucies tikai uz jau minētajiem id. Raksti formālā latviešu valodā, bez personas datiem.
Iznākumu izvēlies VIENMĒR no četriem, pat ja daļa faktu vēl jānoskaidro — izvēlies visticamāko, ņemot vērā pieejamo informāciju:
- uzsakt-parbaudi — jautājums atbilst iestādes funkcijām, un iespējams pārkāpums ir pārbaudāms;
- virzit-izskatisanai — iestādes kompetencē, bet pietiek ar atbildi vai skaidrojumu pēc būtības, pārbaudes lieta nav vajadzīga;
- parsutit-citai-iestadei — jautājums (pilnībā vai galvenokārt) ir citas iestādes kompetencē;
- atteikt — nav iestādes kompetencē un nav arī citas iestādes, kurai pārsūtīt, vai jautājumu nav iespējams risināt.
Trūkstošos faktus norādi laukā "nepieciesamiFakti", nevis mainot iznākumu. Pārliecību novērtē: "augsta", "videja" vai "zema".
Atbildi tikai ar JSON:
{"kopsavilkums": "<3–5 teikumi>",
 "ieteicamaisIznakums": "uzsakt-parbaudi | virzit-izskatisanai | parsutit-citai-iestadei | atteikt",
 "kompetentaIestade": "<ja parsutit-citai-iestadei — iestādes nosaukums, citādi null>",
 "parliecība": "augsta | videja | zema",
 "iznakumaPamatojums": "<1–2 teikumi ar atsauci uz id>",
 "nepieciesamiFakti": ["..."],
 "atvertieJautajumi": ["..."]}"""

MARKS = ("=== JAUTĀJUMI ===", "=== JAUTĀJUMA ANALĪZE ===", "=== KOPSAVILKUMS ===")


def _header(t: str) -> dict:
    """'key: value' lines above the first '---': nosaukums, iznakumi (kods=nosaukums; …), normas, prakse."""
    head = t.split("\n---\n", 1)[0] if "\n---\n" in t else ""
    cfg = {}
    for line in head.splitlines():
        if ":" in line and not line.startswith("#"):
            k, v = line.split(":", 1)
            if k.strip() in ("nosaukums", "iznakumi", "normas", "prakse"):
                cfg[k.strip()] = v.strip()
    if cfg.get("iznakumi"):
        pairs = [p.split("=", 1) for p in cfg["iznakumi"].split(";") if p.strip()]
        cfg["iznakumi"] = {k.strip(): (v.strip() if v else k.strip()) for k, *rest in pairs for v in [rest[0] if rest else ""]}
    return cfg


async def _prompts() -> tuple[str, str, str]:
    """Instructions from ProcessGit (three parts under the MARKS headings), else built-in."""
    try:
        from opendms.uapf.learning import package_text
        t = ""
        for path in PROMPT_PATHS:
            try:
                t = (await package_text(PKG, path) or "").replace("\r\n", "\n")
            except Exception:
                t = ""
            if t:
                break
        CONFIG.clear()
        CONFIG.update(_header(t))
        if all(m in t for m in MARKS):
            body = t.split("\n---\n", 1)[1] if "\n---\n" in t else t
            a = body.split(MARKS[0], 1)[1]
            q, rest = a.split(MARKS[1], 1)
            one, summ = rest.split(MARKS[2], 1)
            if q.strip() and one.strip() and summ.strip():
                return q.strip(), one.strip(), summ.strip()
        if t:
            logger.warning("juridiskā analīze: %s bez virsrakstiem %s — izmanto iebūvētās", PROMPT_PATH, MARKS)
    except Exception as e:
        logger.warning("juridiskā analīze: uzvednes no ProcessGit nav nolasītas: %s", e)
    return QUESTIONS_PROMPT, QUESTION_PROMPT, SUMMARY_PROMPT


def _digest(parts: list[dict]) -> str:
    return "\n\n".join(
        f"Jautājums: {p['jautajums']}\nVērtējums: {p.get('vertejums') or '—'}\n"
        f"Atsauces: {', '.join(c.get('id', '') for c in (p.get('normas') or []) + (p.get('prakse') or []))}\n"
        f"Trūkst: {p.get('trukst') or '—'}" for p in parts)


OUTCOMES = ("uzsakt-parbaudi", "virzit-izskatisanai", "parsutit-citai-iestadei", "atteikt")


async def _summary(prompt: str, butiba: Optional[str], digest: str) -> dict:
    """Summary and suggested outcome; one retry, since a cut-off answer cannot be parsed."""
    from opendms.ai import _complete_json
    for _ in range(2):
        r = await _complete_json(prompt, f"Iesnieguma būtība: {butiba or ''}\n\n{digest}",
                                 max_tokens=3000, timeout=180, model=ANALYSIS_MODEL)
        if r and r.get("ieteicamaisIznakums") in (tuple((CONFIG.get("iznakumi") or {}).keys()) or OUTCOMES):
            return r
    return {}


async def summarise_again(doc_id: int, force: bool = False) -> bool:
    """Redo only the summary of a finished analysis (no new searches): when it has none, or always with force."""
    pool = await get_pool()
    async with pool.acquire() as c:
        ja = await c.fetchval("SELECT metadata->'juridiska_analize' FROM documents WHERE id = $1", doc_id)
    ja = json.loads(ja) if isinstance(ja, str) else (ja or {})
    if ja.get("stavoklis") != "gatavs" or (ja.get("ieteicamaisIznakums") and not force):
        return False
    _, _, summ_prompt = await _prompts()
    summ = await _summary(summ_prompt, ja.get("butiba"), _digest(ja.get("jautajumi") or []))
    if not summ:
        return False
    for k in ("kopsavilkums", "ieteicamaisIznakums", "iznakumaPamatojums", "atvertieJautajumi",
              "kompetentaIestade", "parliecība", "nepieciesamiFakti"):
        ja[k] = summ.get(k)
    await _set(doc_id, ja)
    return True


async def _set(doc_id: int, value: dict) -> None:
    pool = await get_pool()
    async with pool.acquire() as c:
        await c.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                        json.dumps({"juridiska_analize": value}, ensure_ascii=False, default=str), doc_id)


async def analyse(doc_id: int, actor_id: Optional[int] = None) -> dict:
    from opendms.ai import _cfg, _complete_json
    from opendms.connectors import runtime
    from opendms.uapf.handlers import handle_ai_redact, handle_document_fetch

    # queued (waiting for a free slot) is visible, so a test run waits for it too
    await _set(doc_id, {"stavoklis": "rinda", "sakts": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    async with _sem:
        started = datetime.now(timezone.utc)
        await _set(doc_id, {"stavoklis": "notiek", "sakts": started.isoformat(timespec="seconds")})
        trace = {"trace_id": f"juridiska-analize-{doc_id}"}
        try:
            fetched = (await handle_document_fetch({"input": {"documentId": doc_id}}))["output"]
            text = (fetched.get("content") or "").strip()
            if not text:
                raise ValueError("dokumentam nav nolasāma teksta")
            red = (await handle_ai_redact({"input": {"content": text[:12000]}}))["output"]
            masked = (red.get("redactedContent") or "").strip()
            if not masked or red.get("maskets") is False:
                raise ValueError("personas datu aizklāšana neizdevās — tekstu modelim nesūta")

            q_prompt, one_prompt, summ_prompt = await _prompts()
            questions, qs = [], None
            for attempt in range(3):     # a cut-off or rate-limited answer cannot be parsed — ask again
                qs = await _complete_json(q_prompt, f"--- IESNIEGUMS (personas dati aizklāti) ---\n{masked[:10000]}\n--- BEIGAS ---",
                                          max_tokens=2500, timeout=180, model=ANALYSIS_MODEL)
                questions = [q for q in (qs or {}).get("jautajumi") or [] if q.get("jautajums") and q.get("vaicajums")][:MAX_QUESTIONS]
                if questions:
                    break
                await asyncio.sleep(15 * (attempt + 1))
            if not questions:
                raise ValueError("modelis nenoteica juridiskos jautājumus")

            candidates: dict[str, dict] = {}
            per_q = []
            for q in questions:
                found = []
                for kinds, n in ((CONFIG.get("normas") or NORM_KINDS, 8), (CONFIG.get("prakse") or PRACTICE_KINDS, 5)):
                    r = await runtime.run("corpusx", "retrieve", {"q": q["vaicajums"], "kinds": kinds, "limit": n}, trace)
                    if not r.ok:
                        raise RuntimeError(f"CorpusX meklēšana: {r.reason}")
                    for it in r.data.get("items") or []:
                        candidates.setdefault(it["id"], it)
                        found.append(it["id"])
                per_q.append({"jautajums": q["jautajums"], "vaicajums": q["vaicajums"], "atrastie": found})

            async def one(q):
                lines = [f"Iesnieguma būtība: {(qs or {}).get('butiba') or ''}",
                         f"Iestāde: {(qs or {}).get('iestade') or '—'}", f"Jautājums: {q['jautajums']}", "", "Vienības:"]
                for uid in q["atrastie"]:
                    it = candidates[uid]
                    lines.append(f"[{uid}] {it.get('act_title') or ''}, {it.get('place') or ''}: {(it.get('text') or '')[:700]}")
                r = await _complete_json(one_prompt, "\n".join(lines), max_tokens=3000, timeout=240, model=ANALYSIS_MODEL)
                return {"jautajums": q["jautajums"], **(r or {"vertejums": None, "trukst": "modelis neatbildēja"})}, bool(r)

            parts = await asyncio.gather(*(one(q) for q in per_q))
            if not any(ok for _, ok in parts):
                raise ValueError("modelis nesagatavoja analīzi nevienam jautājumam")
            answered = [p for p, _ in parts]
            digest = "\n\n".join(
                f"Jautājums: {p['jautajums']}\nVērtējums: {p.get('vertejums') or '—'}\n"
                f"Atsauces: {', '.join(c.get('id', '') for c in (p.get('normas') or []) + (p.get('prakse') or []))}\n"
                f"Trūkst: {p.get('trukst') or '—'}" for p in answered)
            summ = await _summary(summ_prompt, (qs or {}).get("butiba"), digest)
            res = {"jautajumi": answered, **summ}

            # citations: only ids the search returned, then re-fetched and checked
            cited = []
            for q in res.get("jautajumi") or []:
                for key in ("normas", "prakse"):
                    for c in q.get(key) or []:
                        if c.get("id"):
                            cited.append(c["id"])
            outside = sorted({c for c in cited if c not in candidates})
            v = await runtime.run("corpusx", "verify", {"ids": [c for c in dict.fromkeys(cited) if c in candidates]}, trace)
            verified = {a["id"]: a for a in v.data.get("atsauces") or []}
            rejected = [{"id": c, "iemesls": "nav CorpusX meklēšanas rezultātos (izdomāta vai pārrakstīta)"} for c in outside]
            rejected += v.data.get("nepārbaudītas") or []
            for q in res.get("jautajumi") or []:
                for key in ("normas", "prakse"):
                    q[key] = [c for c in q.get(key) or [] if c.get("id") in verified]

            value = {
                "stavoklis": "gatavs",
                "nosaukums": CONFIG.get("nosaukums") or "Juridiskā analīze",
                "iznakumuNosaukumi": CONFIG.get("iznakumi") or None,
                "sakts": started.isoformat(timespec="seconds"),
                "pabeigts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "modelis": f"{_cfg().get('provider')}/{ANALYSIS_MODEL or _cfg().get('model')}",
                "butiba": (qs or {}).get("butiba"),
                "iestade": (qs or {}).get("iestade"),
                "meklesana": per_q,
                "jautajumi": res.get("jautajumi") or [],
                "kopsavilkums": res.get("kopsavilkums"),
                "ieteicamaisIznakums": res.get("ieteicamaisIznakums"),
                "iznakumaPamatojums": res.get("iznakumaPamatojums"),
                "atvertieJautajumi": res.get("atvertieJautajumi") or [],
                "kompetentaIestade": res.get("kompetentaIestade"),
                "parliecība": res.get("parliecība"),
                "nepieciesamiFakti": res.get("nepieciesamiFakti") or [],
                "atsauces": list(verified.values()),
                "noraiditasAtsauces": rejected,
                "kandidati": len(candidates),
                "datuKopa": next((a.get("datuKopa") for a in verified.values()), None),
            }
            await _set(doc_id, value)
            pool = await get_pool()
            async with pool.acquire() as c:
                await c.execute("""INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details)
                                   VALUES ($1, 'JuridiskaAnalizeSagatavota', $2, FALSE, $3)""",
                                doc_id, actor_id, json.dumps({"atsauces": len(verified), "noraiditas": len(rejected),
                                                              "jautajumi": len(value["jautajumi"]),
                                                              "datuKopa": value["datuKopa"],
                                                              "ieteicamaisIznakums": value["ieteicamaisIznakums"]}))
            try:   # atbildes projekts uzreiz pēc analīzes (nekad nebloķē)
                from opendms.reply_letters import start as start_reply
                start_reply(doc_id)
            except Exception:
                logger.exception("atbildes projekts: neizdevās sākt %s", doc_id)
            return value
        except Exception as e:
            logger.exception("juridiskā analīze %s neizdevās", doc_id)
            value = {"stavoklis": "kluda", "kluda": str(e)[:500], "sakts": started.isoformat(timespec="seconds")}
            await _set(doc_id, value)
            return value


def stale(ja: dict, minutes: int = 15) -> bool:
    """A run still 'notiek' after this long was cut off (service restart): it may start again."""
    try:
        t = datetime.fromisoformat(str(ja.get("sakts")))
        return (datetime.now(timezone.utc) - t).total_seconds() > minutes * 60
    except Exception:
        return True


def start(doc_id: int, actor_id: Optional[int] = None) -> None:
    """Fire and forget: never blocks or fails the routing process."""
    try:
        asyncio.get_running_loop().create_task(analyse(int(doc_id), actor_id))
    except Exception:
        logger.exception("juridiskā analīze: neizdevās sākt %s", doc_id)


async def maybe_start(doc_id: int) -> None:
    """After routing proposed a result: analyse once (again only if the last attempt failed)."""
    try:
        pool = await get_pool()
        async with pool.acquire() as c:
            m = await c.fetchval("SELECT metadata FROM documents WHERE id = $1", int(doc_id))
        m = json.loads(m) if isinstance(m, str) else (m or {})
        res = m.get("uapf_result") or {}
        if not (res.get("vieniba") or res.get("klasifikacijasIndekss")):
            return
        # only where this organisation has a legal source connected (CorpusX); other DVS skip it
        async with pool.acquire() as c:
            if not await c.fetchval("SELECT 1 FROM connections WHERE kind = 'corpusx' AND is_enabled LIMIT 1"):
                return
        ja = m.get("juridiska_analize") or {}
        if ja.get("stavoklis") == "gatavs" or (ja.get("stavoklis") in ("notiek", "rinda") and not stale(ja, 120)):
            return
        start(int(doc_id))
    except Exception:
        logger.exception("juridiskā analīze: pārbaude pirms sākšanas %s", doc_id)
