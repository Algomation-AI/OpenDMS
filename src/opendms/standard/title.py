"""
document.title@1 — dokumenta virsraksts (metadatu lauks Virsraksts).

Noteikumi: dvs/dokumentu-metadatu-standarts/noteikumi/virsraksts.yaml (ProcessGit,
procesa schemaRef). Virsraksts = "{veids} par {priekšmets}". Priekšmets: dokumenta paša
"Par …" virsraksts, citādi MI no iesnieguma satura; pēc tam noteiktas pārbaudes
(personas dati, datņu nosaukumi, garums). Ja priekšmets nav derīgs — rezerves virsraksts.
Darbinieka labots virsraksts netiek pārrakstīts. Datnes nosaukums nekad nav virsraksts.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import Optional

import yaml

logger = logging.getLogger(__name__)

DEFAULT_RULES = "dvs/dokumentu-metadatu-standarts/noteikumi/virsraksts.yaml"
CHANNEL_LV = {"epasts": "e-pasts", "tiessaistes-forma": "tiešsaistes forma", "e-adrese": "e-adrese",
              "a2a": "citas iestādes MI aģents", "mape": "dokumentu kopa", "API": "API", "GUI": "DVS"}
_HEADING = re.compile(r"^\s*Par\s+(\S.{8,240}?)\s*\.?\s*$")


async def load_rules(schema_ref: Optional[str]) -> tuple[dict, str]:
    from opendms.uapf.learning import fetch_file, parse_refs
    ref = parse_refs(schema_ref).get("virsraksts.yaml") or DEFAULT_RULES
    return yaml.safe_load(await fetch_file(ref)), ref


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", (s or "").lower())


def cut(text: str, n: int, no_end: tuple = ()) -> str:
    text = re.sub(r"\s+", " ", text).strip().rstrip(".;:,")
    if len(text) > n:
        head = text[:n + 1]
        text = (head.rsplit(" ", 1)[0] if " " in head else text[:n]).rstrip(" ,;:-")
        # never end on a conjunction or preposition after cutting (rules: neizbeigt_ar)
        ends = sorted((str(w).lower() for w in no_end if isinstance(w, str)), key=len, reverse=True)
        changed = True
        while changed and " " in text:
            changed = False
            for w in ends:
                if text.lower().endswith(" " + w):
                    text = text[: -len(w) - 1].rstrip(" ,;:-")
                    changed = True
                    break
    return text


def check(subject: str, rules: dict, *, sender: dict, file_names: list[str]) -> tuple[Optional[str], Optional[str]]:
    """Returns (subject, None) when valid, else (None, reason)."""
    p = rules.get("prieksmets") or {}
    lim = p.get("garums") or {}
    lo, hi = int(lim.get("min", 30)), int(lim.get("max", 80))
    if not subject:
        return None, "tukšs"
    s = cut(subject, hi, tuple((rules.get("parbaudes") or {}).get("neizbeigt_ar") or ()))
    if re.match(r"(?i)^par\s+", s):
        s = s[4:].strip()
    if len(s) < lo:
        return None, f"īsāks par {lo} zīmēm"
    if "[" in s and "_" in s:
        return None, "maskēšanas zīme"
    chk = rules.get("parbaudes") or {}
    for g in chk.get("personas_dati") or []:
        if g.get("regex") and re.search(g["regex"], s):
            return None, f"personas dati ({g['id']})"
    low = s.lower()
    for part in re.split(r"[\s,]+", " ".join(filter(None, [sender.get("name"), sender.get("address")]))):
        if len(part) >= 4 and part.lower() in low:
            return None, "personas dati (iesniedzejs)"
    for g in chk.get("nederigs") or []:
        if g.get("regex") and re.search(g["regex"], s, re.IGNORECASE):
            return None, f"nederīgs ({g['id']})"
    ns = _norm(s)
    for f in file_names:
        if ns and ns == _norm(f.rsplit(".", 1)[0]):
            return None, "nederīgs (datnes-nosaukums)"
    return s, None


def own_heading(text: str) -> Optional[str]:
    for line in (text or "").splitlines()[:60]:
        m = _HEADING.match(line)
        if m:
            return m.group(1)
    return None


def _system_prompt(rules: dict) -> str:
    p = rules.get("prieksmets") or {}
    lim = p.get("garums") or {}
    lines = [
        "Tu sastādi valsts iestādes ienākošā dokumenta priekšmetu dokumenta virsrakstam.",
        f"Virsraksta forma: \"{rules.get('forma', '{veids} par {prieksmets}')}\". Tu raksti tikai {{prieksmets}}.",
        f"Valoda: {p.get('valoda', 'lv')}. {p.get('gramatika', '')}",
        f"Garums: {lim.get('min', 30)}–{lim.get('max', 80)} rakstzīmes.",
        "Noteikumi:",
        *[f"- {r}" for r in p.get("mi_noteikumi") or []],
        "Teksta personas dati ir aizstāti ar zīmēm, piem. [P1_VARDS]; tās nekad neiekļauj.",
        "Piemēri:",
        *[f"- \"{e['ievade']}\" -> \"{e['prieksmets']}\"" for e in p.get("piemeri") or []],
        "Atbildi tikai ar JSON: {\"prieksmets\": \"...\"}",
    ]
    return "\n".join(lines)


async def _document_text(doc_id: int) -> str:
    from opendms.uapf.handlers import handle_document_fetch
    out = (await handle_document_fetch({"input": {"documentId": doc_id}})).get("output") or {}
    return out.get("content") or ""


VEIDI_LV = {"vestule": "Vēstule", "pieteikums": "Pieteikums", "parskats": "Pārskats", "apliecinajums": "Apliecinājums",
            "informacijas-pieprasijums": "Informācijas pieprasījums", "priekslikums": "Priekšlikums",
            "pazinojums": "Paziņojums", "uzaicinajums": "Uzaicinājums", "iesniegums": "Iesniegums",
            "sudziba": "Sūdzība", "lugums": "Lūgums"}


def _semantic(meta: dict) -> tuple[Optional[str], Optional[str]]:
    """(text for the subject, document type name) from the semantic description, when it is valid
    (dvs/dokumentu-semantikas-formats): its subject predicate and summary are already de-identified."""
    sem = meta.get("semantika") or {}
    lok = sem.get("lokals") or {}
    if not lok or sem.get("kludas"):
        return None, None
    subj = next((a.get("vertiba") for a in lok.get("apgalvojumi") or []
                 if a.get("predikats") in ("dokumenta-prieksmets", "iesnieguma-prieksmets") and a.get("vertiba")), None)
    summ = (lok.get("kopsavilkums") or {}).get("teksts") if isinstance(lok.get("kopsavilkums"), dict) else lok.get("kopsavilkums")
    if not subj and not summ:
        return None, None
    d = lok.get("dokuments") or {}
    kind = lok.get("dokumentaVeids") or d.get("dokumentaVeids") or d.get("veids")
    parts = [f"Dokumenta priekšmets: {subj}" if subj else "", f"Semantiskais kopsavilkums: {summ}" if summ else ""]
    return "\n".join(p for p in parts if p), VEIDI_LV.get(str(kind or "").lower())


def _ai_input(text: str, meta: dict) -> str:
    """The structured summary when there is one (shorter, already about the request), else the text."""
    st = meta.get("iesniegumaStruktura") or {}
    if st.get("izklasts"):
        claims = "\n".join(f"- {c.get('teksts', '')}" for c in st.get("prasijumi") or [])
        return f"Izklāsts: {st['izklasts']}\nLūgumi:\n{claims}"
    return text[:6000]


async def compose(doc_id: int, veids: Optional[str], schema_ref: Optional[str]) -> dict:
    from opendms.database import get_pool
    from opendms.intake.structuring import mask
    pool = await get_pool()
    async with pool.acquire() as conn:
        d = await conn.fetchrow("SELECT id, title, metadata, created_at FROM documents WHERE id = $1", int(doc_id))
        files = [r["file_name"] for r in await conn.fetch(
            "SELECT file_name FROM document_files WHERE document_id = $1", int(doc_id))]
    if not d:
        raise ValueError(f"document {doc_id} not found")
    meta = d["metadata"]
    meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
    prev = meta.get("virsraksts") or {}
    if prev.get("avots") == "cilveks":        # darbinieka labojums uzvar
        return {"virsraksts": d["title"], "avots": "cilveks", "mainits": False}

    rules, ref = await load_rules(schema_ref)
    sem_text, sem_kind = _semantic(meta)
    veids = (veids or "").strip() or sem_kind or "Dokuments"
    ievade = meta.get("ievade") or {}
    sender = ievade.get("sender") or meta.get("sender") or {}
    text = await _document_text(int(doc_id))
    ai_text = _ai_input(text, meta)

    subject, source, reasons = None, None, []
    if sem_text:
        # virsraksts no semantiskā apraksta (priekšmets un kopsavilkums), ne no datnes vai neapstrādāta teksta
        try:
            from opendms.ai import _complete_json, is_configured
            if is_configured():
                r = await _complete_json(_system_prompt(rules), sem_text, max_tokens=200, timeout=45.0)
                cand = (r or {}).get("prieksmets") if isinstance(r, dict) else None
                subject, why = check(cand or "", rules, sender=sender, file_names=files)
                source = "semantika" if subject else None
                if why:
                    reasons.append(f"semantika: {why}")
        except Exception as e:
            reasons.append(f"semantika: MI kļūda: {str(e)[:120]}")
    h = None if subject else own_heading(text)
    if h:
        subject, why = check(h, rules, sender=sender, file_names=files)
        source = "dokumenta-virsraksts" if subject else None
        if why:
            reasons.append(f"dokumenta virsraksts: {why}")
    if not subject and ai_text.strip() and source != "semantika":
        try:
            from opendms.ai import _complete_json, is_configured
            if is_configured():
                masked, _ = mask(ai_text, sender.get("name"))
                r = await _complete_json(_system_prompt(rules), masked, max_tokens=200, timeout=45.0)
                cand = (r or {}).get("prieksmets") if isinstance(r, dict) else None
                subject, why = check(cand or "", rules, sender=sender, file_names=files)
                source = "mi" if subject else None
                if why:
                    reasons.append(f"MI: {why}")
            else:
                reasons.append("MI nav konfigurēts")
        except Exception as e:   # MI nepieejams — rezerves virsraksts, process turpinās
            reasons.append(f"MI kļūda: {str(e)[:120]}")
    elif not ai_text.strip():
        reasons.append("nav nolasāma teksta")

    if subject:
        title = rules.get("forma", "{veids} par {prieksmets}").format(veids=veids, prieksmets=subject)
    else:
        ch = str(ievade.get("channel") or meta.get("channel") or ievade.get("kanals") or "").split(":")[0]
        kanals = CHANNEL_LV.get(ch) or CHANNEL_LV.get(ch.lower(), "DVS")
        when = d["created_at"] if isinstance(d["created_at"], datetime) else datetime.now()
        title = (rules.get("rezerves") or {}).get("forma", "{veids} ({kanals}, {datums})").format(
            veids=veids, kanals=kanals, datums=when.strftime("%d.%m.%Y"))
        source = "rezerves"

    info = {"teksts": title, "avots": source, "prieksmets": subject, "noteikumi": ref,
            "noteikumuVersija": rules.get("versija"), "sakotnejais": prev.get("sakotnejais") or d["title"],
            "iemesli": reasons, "laiks": datetime.now().isoformat(timespec="seconds")}
    async with pool.acquire() as conn:
        await conn.execute("UPDATE documents SET title = $1, metadata = metadata || $2::jsonb, updated_at = now() WHERE id = $3",
                           title, json.dumps({"virsraksts": info}, ensure_ascii=False), int(doc_id))
    return {"virsraksts": title, "avots": source, "prieksmets": subject, "noteikumi": ref,
            "iemesli": reasons, "mainits": title != d["title"]}


async def handle_document_title(ctx: dict) -> dict:
    """
    document.title@1 — sastāda dokumenta virsrakstu pēc noteikumiem schemaRef
    (dvs/dokumentu-metadatu-standarts/noteikumi/virsraksts.yaml).

    Input:  { documentId, dokumentaVeidaNosaukums? }
    Output: { virsraksts, avots (dokumenta-virsraksts|mi|rezerves|cilveks), prieksmets, noteikumi, iemesli[] }
    """
    inp = ctx.get("input") or {}
    if inp.get("documentId") is None:
        raise ValueError("documentId is required")
    return {"output": await compose(int(inp["documentId"]), inp.get("dokumentaVeidaNosaukums"), ctx.get("schema_ref"))}
