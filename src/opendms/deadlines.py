"""
Atbildes termiņš un eskalācija — DVS spējas procesam example/terminu-uzraudziba.

    deadline.basis@1     termiņa pamats: iesniegums | iesniegums-papildu | parbaudes-lieta
    deadline.compute@1   termiņš pēc DMN (ilgums, vienība, norma) un dvs/darba-dienu-kalendars
    escalation.raise@1   eskalācija, ja līmenis paaugstinās: atzīme, aģenta ziņa, notikums, reģistrs

Termiņš glabājas documents.metadata.termins un aprites vēsturē (aprite.xml, Termins).
"""
from __future__ import annotations

import calendar as _calendar
import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import yaml

logger = logging.getLogger(__name__)
RIGA = ZoneInfo("Europe/Riga")
DEFAULT_CAL = "dvs/darba-dienu-kalendars/kalendars.yaml"
CLOSED = {"decided", "archived", "sent"}          # izlemts, arhivēts, nosūtīts
ROLE_LV = {"nodalas-jurists": "nodaļas jurists", "nodalas-vaditajs": "nodaļas vadītājs",
           "biroja-vaditajs": "biroja vadītājs", "iestades-vaditajs": "iestādes vadītājs"}


def _d(v) -> date:
    if isinstance(v, datetime):
        return v.astimezone(RIGA).date() if v.tzinfo else v.date()
    if isinstance(v, date):
        return v
    s = str(v)
    if "T" in s or " " in s:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(RIGA).date()
    return date.fromisoformat(s[:10])


def _j(v) -> dict:
    if isinstance(v, str):
        try:
            return json.loads(v or "{}")
        except Exception:
            return {}
    return v or {}


def today() -> date:
    return datetime.now(RIGA).date()


class Calendar:
    def __init__(self, data: dict, ref: str):
        self.ref, self.version = ref, data.get("versija")
        self.holidays, self.off, self.work, self.years = set(), set(), set(), set()
        for y, g in (data.get("gadi") or {}).items():
            self.years.add(int(y))
            for h in g.get("svetku_dienas") or []:
                self.holidays.add(_d(h["datums"]))
            for p in g.get("parceltas_darba_dienas") or []:
                self.off.add(_d(p["brivdiena"]))
                self.work.add(_d(p["darba_diena"]))

    def working(self, d: date) -> bool:
        if d in self.work:
            return True
        if d in self.holidays or d in self.off:
            return False
        return d.weekday() < 5

    def next_working(self, d: date) -> date:
        while not self.working(d):
            d += timedelta(days=1)
        return d

    def add_working_days(self, start: date, n: int) -> date:
        d, c = start, 0
        while c < n:
            d += timedelta(days=1)
            if self.working(d):
                c += 1
        return d

    def add_months(self, start: date, n: int) -> date:
        m = start.month - 1 + n
        y, m = start.year + m // 12, m % 12 + 1
        day = min(start.day, _calendar.monthrange(y, m)[1])
        return self.next_working(date(y, m, day))

    def left(self, now: date, deadline: date) -> int:
        """Working days after `now` up to and including the deadline; negative when overdue."""
        if now <= deadline:
            return sum(1 for i in range(1, (deadline - now).days + 1) if self.working(now + timedelta(days=i)))
        # past the deadline day = overdue, even if only a weekend has passed since
        return -max(1, sum(1 for i in range(1, (now - deadline).days + 1) if self.working(deadline + timedelta(days=i))))

    def deadline(self, start: date, amount: int, unit: str) -> date:
        if unit == "DarbaDienas":
            return self.add_working_days(start, amount)
        if unit == "Menesi":
            return self.add_months(start, amount)
        if unit == "Gadi":
            return self.add_months(start, 12 * amount)
        return self.next_working(start + timedelta(days=amount))          # KalendaraDienas


async def load_calendar(schema_ref: Optional[str]) -> Calendar:
    from opendms.uapf.learning import fetch_file, parse_refs
    ref = parse_refs(schema_ref).get("kalendars.yaml") or DEFAULT_CAL
    return Calendar(yaml.safe_load(await fetch_file(ref)), ref)


async def _doc(conn, doc_id: int) -> dict:
    r = await conn.fetchrow("SELECT id, doc_did, doc_uid, title, registration_number, status, org_id, created_at, metadata "
                            "FROM documents WHERE id = $1", int(doc_id))
    if not r:
        raise ValueError(f"document {doc_id} not found")
    d = dict(r)
    d["metadata"] = _j(d["metadata"])
    return d


def basis_of(doc: dict) -> dict:
    m = doc["metadata"]
    t = m.get("termins") or {}
    received = _d(m.get("receivedAt") or (m.get("ievade") or {}).get("receivedAt") or doc["created_at"])
    review = m.get("uapf_review") or {}
    outcome = (review.get("proposal") or {}).get("outcome") or (m.get("uapf_result") or {}).get("outcome")
    approved = review.get("status") in ("apstiprinats", "labots")
    if approved and outcome == "uzsakt-parbaudi":
        pamats, start = "parbaudes-lieta", _d(review.get("decidedAt") or received)
    elif t.get("papildu"):
        pamats, start = "iesniegums-papildu", received
    else:
        pamats, start = "iesniegums", received
    open_ = doc["status"] not in CLOSED and not t.get("atbildets") and review.get("status") != "noraidits"
    return {"atverts": bool(open_), "pamats": pamats, "sakumaDatums": start.isoformat(), "sanemtsUz": received.isoformat()}


async def _event(conn, doc_id: int, event_type: str, details: dict) -> None:
    await conn.execute("INSERT INTO document_events (document_id, event_type, actor_id, vc_submitted, details) "
                       "VALUES ($1, $2, NULL, FALSE, $3)", int(doc_id), event_type, json.dumps(details, ensure_ascii=False))


async def _save(conn, doc_id: int, termins: dict) -> None:
    await conn.execute("UPDATE documents SET metadata = metadata || $1::jsonb WHERE id = $2",
                       json.dumps({"termins": termins}, ensure_ascii=False), int(doc_id))


def snapshot(t: dict) -> dict:
    """The standard's Termins block (aprite.xml) from the stored state."""
    return {k: t.get(k) for k in ("sanemtsUz", "atbildesTermins", "pamats", "pagarinajumi",
                                  "darbaDienasAtlikusas", "eskalacijasLimenis", "kavets")}


async def _register(doc: dict, event_type: str, t: dict) -> bool:
    try:
        from opendms.registry_events import submit_event
        return await submit_event(doc, event_type, snapshot(t))
    except Exception as e:
        logger.info("termiņa notikums reģistram netika nodots (%s): %s", doc.get("id"), e)
        return False


async def _agent_message(conn, doc: dict, text: str) -> None:
    run_id = await conn.fetchval("SELECT id FROM agent_runs WHERE goal = 'Termiņu uzraudzība' AND org_id IS NOT DISTINCT FROM $1 "
                                 "ORDER BY id LIMIT 1", doc.get("org_id"))
    if not run_id:
        run_id = await conn.fetchval("INSERT INTO agent_runs (run_uuid, goal, org_id, status) VALUES ($1, 'Termiņu uzraudzība', $2, 'completed') "
                                     "RETURNING id", str(uuid.uuid4()), doc.get("org_id"))
    await conn.execute("INSERT INTO agent_messages (run_id, role, content) VALUES ($1, 'agent', $2)", run_id, text)


async def _refresh_package(doc_id: int) -> None:
    try:
        from opendms.standard.service import refresh_package
        await refresh_package(int(doc_id))
    except Exception:
        pass


# ── capabilities ─────────────────────────────────────────────────────────────

async def handle_deadline_basis(ctx: dict) -> dict:
    """deadline.basis@1 — Input {documentId}; Output {atverts, pamats, sakumaDatums, sanemtsUz}."""
    from opendms.database import get_pool
    pool = await get_pool()
    async with pool.acquire() as conn:
        doc = await _doc(conn, (ctx.get("input") or {})["documentId"])
    return {"output": basis_of(doc)}


async def handle_deadline_compute(ctx: dict) -> dict:
    """deadline.compute@1 — Input {documentId, terminaIlgums, terminaVieniba, terminaPamats, terminaVRI};
    Output {atbildesTermins, darbaDienasAtlikusas, kavets}. Records TerminsNoteikts / TerminsPagarinats on change."""
    from opendms.database import get_pool
    inp = dict(ctx.get("input") or {})
    if inp.get("terminaIlgums") in (None, ""):
        # a flow that only decided a number of days (e.g. dvs/sanemto-dokumentu-plusma DetermineDeadline → termins)
        try:
            days = int(float(inp.get("termins") or 0))
        except (TypeError, ValueError):
            days = 0
        if days <= 0:
            return {"output": {"atbildesTermins": None, "mainits": False,
                               "terminaPamats": "termiņš netiek piemērots (0 dienas)"}}
        inp.update({"terminaIlgums": days, "terminaVieniba": inp.get("terminaVieniba") or "KalendaraDienas",
                    "terminaPamats": inp.get("terminaPamats") or f"Izpildes termiņš {days} dienas (procesa lēmuma tabula DetermineDeadline)"})
    cal = await load_calendar(ctx.get("schema_ref"))
    pool = await get_pool()
    async with pool.acquire() as conn:
        doc = await _doc(conn, inp["documentId"])
        b = basis_of(doc)
        prev = doc["metadata"].get("termins") or {}
        amount, unit = int(float(inp["terminaIlgums"])), str(inp["terminaVieniba"])
        due = cal.deadline(date.fromisoformat(b["sakumaDatums"]), amount, unit)
        ext = prev.get("pagarinajumi") or []
        if ext:
            due = max(due, _d(ext[-1]["lidz"]))
        now = today()
        left = cal.left(now, due)
        pamats = {"apraksts": inp.get("terminaPamats"), "vri": inp.get("terminaVRI"), "ilgums": amount, "vieniba": unit,
                  "veids": b["pamats"]}
        t = {**prev, "sanemtsUz": b["sanemtsUz"], "sakumaDatums": b["sakumaDatums"], "atbildesTermins": due.isoformat(),
             "pamats": pamats, "pagarinajumi": ext, "darbaDienasAtlikusas": left, "kavets": left < 0,
             "eskalacijasLimenis": prev.get("eskalacijasLimenis") or 0, "kalendars": {"ref": cal.ref, "versija": cal.version},
             "parbaudits": datetime.now(RIGA).isoformat(timespec="seconds")}
        if due.year not in cal.years:
            t["bridinajums"] = f"Darba dienu kalendārā nav {due.year}. gada"
        changed = prev.get("atbildesTermins") != t["atbildesTermins"] or (prev.get("pamats") or {}).get("veids") != b["pamats"]
        etype = None
        if changed:
            etype = "TerminsPagarinats" if ext and len(ext) != len(prev.get("pagarinajumi") or []) else "TerminsNoteikts"
            t["registrs"] = None
            await _event(conn, doc["id"], etype, {"termins": snapshot(t), "performedBy": "Termiņu uzraudzība"})
        await _save(conn, doc["id"], t)
    retry = not etype and t.get("registrs") is False        # the register did not take it last time
    if etype or retry:
        t["registrs"] = await _register(doc, etype or "TerminsNoteikts", t)
        async with pool.acquire() as conn:
            await _save(conn, doc["id"], t)
    if etype:
        await _refresh_package(doc["id"])
    return {"output": {"atbildesTermins": t["atbildesTermins"], "darbaDienasAtlikusas": left, "kavets": left < 0,
                       "terminaPamats": pamats["apraksts"], "mainits": bool(etype)}}


async def handle_escalation_raise(ctx: dict) -> dict:
    """escalation.raise@1 — Input {documentId, eskalacijasLimenis, adresati, zinojums};
    Output {jauns, limenis}. Acts only when the level goes up; a later deadline lowers it silently."""
    from opendms.database import get_pool
    inp = ctx.get("input") or {}
    level = int(float(inp.get("eskalacijasLimenis") or 0))
    pool = await get_pool()
    async with pool.acquire() as conn:
        doc = await _doc(conn, inp["documentId"])
        t = doc["metadata"].get("termins") or {}
        prev = int(t.get("eskalacijasLimenis") or 0)
        if level <= prev:
            if level < prev:
                t["eskalacijasLimenis"] = level
                await _save(conn, doc["id"], t)
            return {"output": {"jauns": False, "limenis": level}}
        roles = [r.strip() for r in str(inp.get("adresati") or "").split(",") if r.strip()]
        msg = inp.get("zinojums") or f"Eskalācija, {level}. līmenis"
        item = {"limenis": level, "laiks": datetime.now(RIGA).isoformat(timespec="seconds"), "adresati": roles,
                "zinojums": msg, "atbildesTermins": t.get("atbildesTermins"), "darbaDienasAtlikusas": t.get("darbaDienasAtlikusas"),
                "iepazinies": None}
        t["eskalacijasLimenis"] = level
        t["eskalacijas"] = (t.get("eskalacijas") or []) + [item]
        etype = "TerminsKavets" if level >= 3 or t.get("kavets") else "EskalacijaUzsakta"
        await _event(conn, doc["id"], etype, {"termins": snapshot(t), "adresati": roles, "note": msg,
                                              "performedBy": "Termiņu uzraudzība"})
        await _save(conn, doc["id"], t)
        who = ", ".join(ROLE_LV.get(r, r) for r in roles) or "atbildīgie"
        due = t.get("atbildesTermins") or "—"
        text = (f"Eskalācija ({level}. līmenis): {doc.get('registration_number') or ''} „{doc.get('title') or ''}”. "
                f"{msg}. Termiņš {due}, atlikušas darba dienas: {t.get('darbaDienasAtlikusas')}. Informēti: {who}.")
        try:
            await _agent_message(conn, doc, text)
        except Exception as e:
            logger.info("aģenta ziņa netika ierakstīta: %s", e)
    t["eskalacijas"][-1]["registrs"] = await _register(doc, etype, t)
    async with pool.acquire() as conn:
        await _save(conn, doc["id"], t)
    await _refresh_package(doc["id"])
    return {"output": {"jauns": True, "limenis": level}}
