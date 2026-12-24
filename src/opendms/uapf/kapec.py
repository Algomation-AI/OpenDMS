"""Kāpēc? — katram virzības un klasifikācijas lēmumam: mūsu pamatojums, iestādes pamatojums un, ja tā nav, jautājums iestādei.

Mūsu pamatojums: lēmumu tabulas noteikums ar izšķirošajām ievadēm vai modeļa pamatojums ar citātu.
Iestādes pamatojums: tikai teksts, ko iestāde pats ir devis — iestādes komentāri (noteikumu avots pakotnē)
vai iestādes klasifikatoru skaidrojumi (tēmas, iesnieguma veidi). Ja tāda nav, tas tiek pateikts, un ir jautājums iestādei.
Teksti salikti ar fiksētām veidnēm, nevis modeļa rakstīti.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from typing import Optional

from opendms.database import get_pool

TEMAS = "example/temu-klasifikators/dvs/temas.xml"
VEIDI = "example/temu-klasifikators/dvs/iesnieguma-veidi.xml"
NODALAS: dict[str, str] = {}  # unit code -> name; empty = the code itself
IZNAKUMI = {"uzsakt-parbaudi": "uzsākt pārbaudes lietu", "virzit-izskatisanai": "virzīt izskatīšanai",
            "parsutit-citai-iestadei": "pārsūtīt kompetentajai iestādei", "atteikt": "atteikt izskatīt",
            "manuala-izvertesana": "izvērtēt manuāli"}


def _j(v):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return {}
    return v or {}


def _v(x) -> str:
    if x is None or x == "":
        return "—"
    if isinstance(x, bool):
        return "jā" if x else "nē"
    return str(x)


async def _classifier(ref: str) -> dict:
    """kods -> {nosaukums, skaidrojums, cels} from an Office classifier in the unified format."""
    from opendms.uapf.learning import fetch_file
    try:
        root = ET.fromstring(await fetch_file(ref))
    except Exception:
        return {}
    out = {}

    def walk(el, path):
        for v in el:
            if not v.tag.endswith("Vieniba"):
                continue
            nos = next(((x.text or "").strip() for x in v if x.tag.endswith("Nosaukums")), "")
            sk = next(((x.text or "").strip() for x in v if x.tag.endswith("Skaidrojums")), "")
            out[v.get("kods")] = {"nosaukums": nos, "skaidrojums": sk, "cels": path + [v.get("kods")]}
            walk(v, path + [v.get("kods")])
    walk(root, [])
    return out


SOURCE = "example/temu-klasifikators/klasifikators.xml"
CX = "https://corpusx.lv/parluks/#"


async def _provenance() -> dict:
    """kods -> {kat, entries[{veids, teksts, avots, statuss}]} from the source classifier, where each text has its origin."""
    from opendms.uapf.learning import fetch_file
    try:
        root = ET.fromstring(await fetch_file(SOURCE))
    except Exception:
        return {}
    out = {}

    def walk(el, cat):
        for v in el:
            k = v.get("kods")
            if not k:
                continue
            c = k if v.tag.endswith("Kategorija") else cat
            ent = [{"veids": x.tag.split("}")[-1], "teksts": (x.text or "").strip(), "avots": x.get("avots"),
                    "statuss": x.get("statuss")} for x in v if x.tag.split("}")[-1] in ("Skaidrojums", "Neieklauj")]
            out[k] = {"kat": c, "entries": ent}
            walk(v, c)
    walk(root, None)
    return out


def _label(avots: Optional[str]) -> tuple[str, Optional[str], bool]:
    """(label, link, is_office) for an origin."""
    if not avots:
        return "avots nav norādīts", None, False
    if avots.startswith("iestades-komentari"):
        return "Iestādes komentāri", None, True
    if avots.startswith("lv-"):
        return f"Tiesību norma {avots} (pārstāsts)", CX + avots, False
    if avots == "pienemums":
        return "Pieņēmums — iestāde nav apstiprinājusi", None, False
    return avots, None, False


def _code_sources(prov: dict, code: str) -> tuple[list[dict], list[str]]:
    """Texts that explain a code (the code's own and its category's), each with its origin; questions for assumptions."""
    e = prov.get(code) or {}
    rows, qs = [], []
    seen = set()
    for k in [code] + ([e["kat"]] if e.get("kat") and e.get("kat") != code else []):
        for x in (prov.get(k) or {}).get("entries", []):
            if x["teksts"] in seen:
                continue
            seen.add(x["teksts"])
            lab, link, office = _label(x["avots"])
            rows.append({"kods": k, "veids": "skaidrojums" if x["veids"] == "Skaidrojums" else "neiekļauj",
                         "teksts": x["teksts"], "avots": lab, "saite": link, "birojs": office})
            if x["avots"] == "pienemums" and len(qs) < 2:
                qs.append(f"Vai iestāde apstiprina šo noteikumu kodam {k}: «{x['teksts']}»?")
    return rows, qs


def _office_text(cls: dict, code: str) -> Optional[str]:
    """The Office's own wording for a code: its name, and the explanation of the code or its nearest parent."""
    e = cls.get(code)
    if not e:
        return None
    parts = [f"{code} «{e['nosaukums']}»"]
    if e.get("skaidrojums"):
        parts.append(f"skaidrojums: {e['skaidrojums']}")
    cat = next((k for k in e["cels"] if k.isdigit() and k != code and (cls.get(k) or {}).get("skaidrojums")), None)
    if cat and cat != code:
        parts.append(f"kategorijas {cat} skaidrojums: {cls[cat]['skaidrojums']}")
    return "; ".join(parts)


# Optional: the institution's own description of what a department handles (unit code -> text).
NODALAS_BIROJA_APRAKSTS: dict[str, str] = {}


def _first_sentence(t: Optional[str], n: int = 170) -> str:
    """The essence: the first sentence of a longer explanation, cut at n characters."""
    t = re.sub(r"\s+", " ", (t or "").strip())
    if not t:
        return ""
    m = re.match(r"(.+?[.!?])(\s|$)", t)
    t = m.group(1) if m else t
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _rule_short(d: dict) -> str:
    """One sentence: which rule fired and on what."""
    if not d:
        return "Lēmumu tabulas ieraksts nav atrasts."
    rule = ", ".join(d.get("noteikums") or []) or "—"
    used = [i for i in d.get("ievades") or [] if i.get("izmantots")]
    if used:
        why = ", ".join(f"{i['nosaukums'].lower()} — {'vēl nav zināms' if i.get('velak') else _v(i['vertiba'])}" for i in used)
        return f"Jo {why} (noteikums {rule})."
    return f"Neviena īpaša pazīme neatbilda, tāpēc noklusējums (noteikums {rule})."


def _model_short(code_label: str, citats: Optional[str], pamatojums: Optional[str]) -> str:
    if citats:
        c = citats if len(citats) <= 110 else citats[:109].rstrip() + "…"
        return f"Iesniegumā teikts „{c}” — tas atbilst: {code_label}."
    return _first_sentence(pamatojums) or "—"


def _rule_reason(d: dict) -> str:
    rule = ", ".join(d.get("noteikums") or []) or "—"
    used = [i for i in d.get("ievades") or [] if i.get("izmantots")]
    if used:
        why = "; ".join(f"{i['nosaukums']} ir {'vēl nebija zināms' if i.get('velak') else _v(i['vertiba'])}" for i in used)
        return f"Lēmumu tabula «{d.get('nosaukums')}», noteikums {rule}: {why}."
    prev = d.get("ieprieksejie") or []
    vals = "; ".join(f"{i['nosaukums']} ir {_v(i['vertiba'])}" for i in d.get("ievades") or [] if i.get("vertiba") is not None)
    return (f"Lēmumu tabula «{d.get('nosaukums')}», noklusējuma noteikums {rule}: neviens no iepriekšējiem "
            f"({', '.join(prev) or '—'}) neatbilda" + (f" ({vals})" if vals else "") + ".")


# ── institutions that file by the DVS classification scheme: expected results from the package ──

_EXPECTED: dict = {}          # package -> (time, commit, expected)


async def _expected_results(package_id: str) -> dict:
    """tests/expected-results.json of the institution's process package (cached for 5 minutes)."""
    import time
    from opendms import testu_kampanas as tk
    hit = _EXPECTED.get(package_id)
    if hit and time.time() - hit[0] < 300:
        return hit[2]
    try:
        _repo, commit, et = await tk._package_snapshot(package_id)
    except Exception:
        et, commit = {}, None
    _EXPECTED[package_id] = (time.time(), commit, et or {})
    return et or {}


def _match_expected(meta: dict, et: dict) -> tuple[Optional[str], Optional[dict]]:
    ie = meta.get("ievade") or {}
    name = ((ie.get("partija") or {}).get("cels") or ie.get("temats") or "").rsplit("/", 1)[-1]
    sha = (ie.get("partija") or {}).get("sha256") or str(ie.get("atsauce") or "").split(":", 1)[0]
    by_sha = None
    for cid, c in et.items():
        if cid.startswith("_") or not isinstance(c, dict):
            continue
        if name and name in (c.get("datnes") or []):
            return cid, c
        if sha and sha in (c.get("datnesSha256") or []) and not by_sha:
            by_sha = (cid, c)
    return by_sha or (None, None)


def _find_dec(dec: dict, *words: str) -> dict:
    for k, v in dec.items():
        if any(w in str(k).lower() for w in words):
            return v
    return {}


async def _for_scheme(doc_id: int, meta: dict, res: dict) -> dict:
    """«Kāpēc?» for the DVS scheme: the system's decision next to the institution's expected result."""
    import os
    from opendms.uapf import atkludosana
    from opendms import testu_kampanas as tk
    pkg = os.environ.get("OPENDMS_SATURS_PACKAGE", "lv.dvs.sanemto-dokumentu-plusma")
    et = await _expected_results(pkg)
    cid, e = _match_expected(meta, et)
    e = e or {}
    dec = {d.get("lemums"): d for d in await atkludosana.decisions(doc_id)}
    sem = meta.get("semantika") or {}
    lok = sem.get("lokals") or {}
    topics = [t.get("nosaukums") for t in lok.get("temas") or [] if t.get("nosaukums")]
    who = "Iestāde"
    out = []

    idx, eidx = res.get("klasifikacijasIndekss"), e.get("klasifikacijasIndekss")
    q = []
    if eidx and idx != eidx:
        same = tk._sadala(idx) == tk._sadala(eidx)
        q.append(f"{who} sagaida lietu {eidx}, sistēma izvēlējās {idx}"
                 f"{' (tā pati shēmas sadaļa)' if same else ''}. Pēc kādas dokumenta pazīmes šāda vēstule ir lietā {eidx}, nevis {idx}?")
    out.append({"lauks": "Lieta", "vertiba": f"{idx or '—'} {res.get('klasifikacijasNosaukums') or ''}".strip(),
                "musu": f"Valodas modelis: {res.get('klasifikacijasPamatojums') or '—'}",
                "musu_isi": _first_sentence(res.get("klasifikacijasPamatojums"), 220) or "—",
                "biroja_vertiba": f"{eidx} {e.get('klasifikacijasNosaukums') or ''}".strip() if eidx else None,
                "biroja_isi": _first_sentence(e.get("pamatojums"), 220),
                "sakrit": (idx == eidx) if eidx else None, "jautajumi": q})

    sv_kods, sv = res.get("strukturvienibasKods"), res.get("strukturvieniba")
    q = []
    if e.get("strukturvieniba") and not e.get("strukturvienibasKods"):
        q.append(f"«{e['strukturvieniba']}» nav DVS struktūrvienību sarakstā (vocabularies.xml). Kurai struktūrvienībai (kodam) tas atbilst?")
    out.append({"lauks": "Struktūrvienība", "vertiba": f"{sv_kods or ''} {sv or ''}".strip() or "—",
                "musu_isi": "No klasifikācijas shēmas: lietai norādītā atbildīgā struktūrvienība (departmentRef).",
                "musu": "Struktūrvienību nosaka izvēlētās shēmas lietas departmentRef; nosaukums no vocabularies.xml.",
                "biroja_vertiba": e.get("strukturvieniba"),
                "biroja_isi": "" if e.get("strukturvienibasKods") else ("Nosaukums nav DVS struktūrvienību sarakstā — netiek salīdzināts." if e.get("strukturvieniba") else ""),
                "sakrit": (sv_kods == e["strukturvienibasKods"]) if e.get("strukturvienibasKods") else None, "jautajumi": q})

    d = _find_dec(dec, "flow", "plusm")
    out.append({"lauks": "Plūsma", "vertiba": _v(res.get("plusma")), "musu": _rule_reason(d) if d else "—",
                "musu_isi": _rule_short(d) if d else "—",
                "biroja_vertiba": e.get("apstradesPlusmaTeksta"),
                "biroja_isi": "Precizējams — iestāde plūsmu nav norādījusi." if e.get("apstradesPlusmaTeksta") == "Precizējams" else "",
                "sakrit": (res.get("plusma") == e["plusma"]) if e.get("plusma") else None,
                "jautajumi": ["Pēc kādām pazīmēm dokuments novirzāms izpildes vai iepazīšanās plūsmai?"]
                if e.get("apstradesPlusmaTeksta") == "Precizējams" else []})

    d = _find_dec(dec, "role", "loma")
    out.append({"lauks": "Loma", "vertiba": _v(res.get("loma")), "musu": _rule_reason(d) if d else "—",
                "musu_isi": _rule_short(d) if d else "—",
                "biroja_vertiba": "Nodot sektora atbildīgajam" if e.get("loma") else None,
                "biroja_isi": "", "sakrit": (res.get("loma") == e["loma"]) if e.get("loma") else None, "jautajumi": []})

    d = _find_dec(dec, "deadline", "termin")
    out.append({"lauks": "Izpildes termiņš", "vertiba": f"{res.get('termins')} dienas" if res.get("termins") is not None else "—",
                "musu": _rule_reason(d) if d else "—", "musu_isi": _rule_short(d) if d else "—",
                "biroja_vertiba": None, "biroja_isi": "", "sakrit": None,
                "jautajumi": ["Kāds ir šāda dokumenta izpildes termiņš un pēc kāda noteikuma?"] if e else []})

    kw = e.get("atslegvardi") or []
    found = tk.keywords_found(kw, meta) if kw else []
    out.append({"lauks": "Atslēgvārdi", "vertiba": "; ".join(topics) or "—",
                "musu_isi": "Sistēmas semantiskās analīzes tēmas (EuroVoc).",
                "biroja_vertiba": f"{len(found)}/{len(kw)} atrasti" if kw else None,
                "biroja_isi": "; ".join(f"{k} {'✓' if k in found else '✗'}" for k in kw),
                "sakrit": (len(found) * 2 >= len(kw)) if kw else None, "jautajumi": []})

    out.append({"lauks": "Dokumenta veids", "vertiba": _v((lok.get("dokuments") or {}).get("dokumentaVeids")),
                "musu_isi": "Semantiskās analīzes dokumenta veids.", "biroja_vertiba": e.get("dokumentaVeids"),
                "biroja_isi": "", "sakrit": None, "jautajumi": []})
    out.append({"lauks": "Statusu pāreja", "vertiba": "Saņemts → Reģistrēts → gaida darbinieka lēmumu",
                "musu_isi": "Pašreizējais ceļš sistēmā.", "biroja_vertiba": e.get("statusuPareja"),
                "biroja_isi": "", "sakrit": None, "jautajumi": []})
    for x in out:
        x.setdefault("musu", x.get("musu_isi"))
    return {"lemumi": out, "etalons": bool(e), "iestade": who,
            "etalona_avots": f"{who} sagaidāmais rezultāts {e.get('avots')} ({cid})" if e else None,
            "biroja_nr": e.get("dokumentaNr"),
            "bez_etalona": "Šim dokumentam sagaidāmā rezultāta nav"}


async def for_document(doc_id: int) -> dict:
    from opendms.uapf import atkludosana
    pool = await get_pool()
    async with pool.acquire() as c:
        meta = _j(await c.fetchval("SELECT metadata FROM documents WHERE id=$1", doc_id))
    res = meta.get("uapf_result") or {}
    if not res:
        return {"lemumi": []}
    if res.get("klasifikacijasIndekss") and not res.get("kods"):
        return await _for_scheme(doc_id, meta, res)
    dec = {d.get("lemums"): d for d in await atkludosana.decisions(doc_id)}
    temas = await _classifier(TEMAS)
    prov = await _provenance()
    veidi = await _classifier(VEIDI)
    etalons = atkludosana.benchmark(meta) or {}
    et = {r["lauks"]: r for r in etalons.get("rindas") or []}
    out = []

    # Nodaļa
    r = dec.get("RouteToDepartment") or {}
    pamats = res.get("virzibasPamats") or (r.get("rezultats") or {}).get("virzibasPamats") or ""
    office = None
    if "biroja koment" in pamats.lower():
        office = pamats.split(":", 1)[1].strip()
        office = re.sub(r"^iestādes komentāri \d{2}\.\d{2}\.\d{4}:\s*", "", office)
    q = None
    row = et.get("Nodaļa")
    if row and row.get("sakrit") is False:
        q = (f"Biroja izvēle: {NODALAS.get(row['birojs'], row['birojs'])}. Pēc iestādes dotajiem noteikumiem: "
             f"{NODALAS.get(res.get('vieniba'), res.get('vieniba'))} (noteikums {', '.join(r.get('noteikums') or [])}). "
             f"Kāds kritērijs noteica iestādes izvēli?")
    elif not office:
        q = "Kurai nodaļai iestāde šādu iesniegumu virzītu, un pēc kāda kritērija?"
    out.append({"lauks": "Nodaļa", "vertiba": NODALAS.get(res.get("vieniba"), res.get("vieniba")),
                "musu": _rule_reason(r) if r else "Lēmumu tabulas ieraksts nav atrasts.",
                "biroja": office, "biroja_avots": "iestādes komentāri" if office else None,
                "jautajums": q, "birojs_izvelejas": NODALAS.get(row["birojs"], row["birojs"]) if row and row.get("sakrit") is False else None})

    # Galvenā tēma
    k0 = (res.get("kandidati") or [{}])[0] if res.get("kandidati") else {}
    code = res.get("kods")
    row = et.get("Tēmas (1. līmenis)")
    q = None
    if row and row.get("sakrit") is False:
        q = (f"Birojs šim iesniegumam norādīja tēmu {row['birojs']}, sistēma — {code}. Kura teikuma vai pazīmes dēļ "
             f"birojs izvēlējās {row['birojs']}?")
    src, qs = _code_sources(prov, code)
    out.append({"lauks": "Galvenā tēma", "vertiba": f"{code} {(temas.get(code) or {}).get('nosaukums', '')}".strip(),
                "musu": f"Valodas modelis: {k0.get('pamatojums') or res.get('klasifikacijasPamatojums') or '—'}",
                "citats": k0.get("citats"), "avoti": src,
                "biroja": None, "jautajumi": [x for x in [q] + qs if x]})

    # Papildkodi
    for x in res.get("papildkodi") or []:
        if not isinstance(x, dict):
            continue
        pc = x.get("kods")
        src, qs = _code_sources(prov, pc)
        q = None
        if str(pc).startswith("23"):
            q = ("Vai 23. kategorijas papildkods jāpiešķir arī tad, ja iesniegumā bērns tikai pieminēts vai persona šobrīd "
                 "jau ir pilngadīga? Šis kods vien nosaka virzību uz Bērnu tiesību nodaļu (noteikums R4).")
        elif str(pc).startswith("26"):
            q = ("Vai 26. kategorijas papildkods jāpiešķir tikai tad, ja iesniedzējs apgalvo atšķirīgu attieksmi aizsargātas "
                 "pazīmes dēļ? Šis kods vien nosaka virzību uz Diskriminācijas novēršanas nodaļu (noteikums R2).")
        out.append({"lauks": f"Papildkods {pc}", "vertiba": f"{pc} {(temas.get(pc) or {}).get('nosaukums', '')}".strip(),
                    "musu": f"Valodas modelis: {x.get('pamatojums') or '—'}", "citats": x.get("citats"),
                    "avoti": src, "biroja": None, "jautajumi": [y for y in [q] + qs if y]})

    # Iesnieguma veids
    v = res.get("iesniegumaVeids")
    if v:
        out.append({"lauks": "Iesnieguma veids", "vertiba": f"{v} {(veidi.get(v) or {}).get('nosaukums', '')}".strip(),
                    "musu": f"Valodas modelis izvēlējās veidu tieši (lēmumu tabulā vēl nav): {res.get('veidaPamatojums') or '—'}",
                    "avoti": [{"kods": v, "veids": "skaidrojums", "teksts": (veidi.get(v) or {}).get("skaidrojums") or "—",
                               "avots": "Melnraksts — iestāde nav apstiprinājusi; nosaukums no iestādes vārdnīcas",
                               "saite": None, "birojs": False}],
                    "biroja": None,
                    "jautajums": "Kā iestāde nošķir V1 (informācijas lūgums) no V7 (konsultācija) un ko aptver V3 (citi jautājumi)?"
                    if v in ("V1", "V3", "V7") else None})

    # Prioritāte, piekritība, virzības priekšlikums
    for did, lauks, val, office_q in (
            ("DeterminePriority", "Prioritāte", res.get("priority"), "Pēc kādām pazīmēm iestāde iesniegumu uzskata par steidzamu?"),
            ("AssessJurisdiction", "Piekritība", res.get("jurisdiction"),
             "Kādos gadījumos iestāde iesniegumu uzskata par nepiekritīgu (nav iestādes kompetencē)? Iestādes kritēriji nav doti."),
            ("ProposeOutcome", "Virzības priekšlikums", IZNAKUMI.get(res.get("outcome"), res.get("outcome")),
             "Kāds iznākums iestādei ir parasts šāda veida iesniegumam, un kas to nosaka? (Iestādes kritēriji iznākumam nav doti.)")):
        d = dec.get(did) or {}
        desc = d.get("noteikumaApraksts") or ""
        off = desc if "biroja" in desc.lower() or "koment" in desc.lower() else None
        out.append({"lauks": lauks, "vertiba": _v(val), "musu": _rule_reason(d) if d else "—",
                    "noteikuma_apraksts": desc or None, "biroja": off,
                    "biroja_avots": "iestādes komentāri" if off else None,
                    "jautajums": None if off else office_q})
    # Short form for the comparison table: one sentence per side, the Office answer next to ours.
    piez = etalons.get("piezime")
    for x in out:
        lk = x["lauks"]
        if lk == "Nodaļa":
            x["musu_isi"] = _rule_short(dec.get("RouteToDepartment") or {})
            row = et.get("Nodaļa")
            x["biroja_vertiba"] = NODALAS.get(row["birojs"], row["birojs"]) if row else None
            x["sakrit"] = row.get("sakrit") if row else None
            if row and row.get("sakrit") is False:
                # the Office chose another department: its reason for that choice, not the comment our rule used
                x["biroja_isi"] = NODALAS_BIROJA_APRAKSTS.get(row.get("birojs")) or ""
            else:
                x["biroja_isi"] = _first_sentence(x.get("biroja"), 220)
        elif lk == "Galvenā tēma":
            x["musu_isi"] = _model_short(x["vertiba"], x.get("citats"), x.get("musu", "").replace("Valodas modelis: ", ""))
            row = et.get("Tēmas (1. līmenis)")
            x["sakrit"] = row.get("sakrit") if row else None
            x["biroja_vertiba"] = None
            x["biroja_isi"] = ""
            if row and row.get("birojs") not in (None, "", "—"):
                # the Office's own DVS codes (e.g. 17CA); named by their top-level category from the classifier
                tops = [str(t) for t in (row.get("birojsLimeni") or [])]
                names = [f"{t}. {(temas.get(t) or {}).get('nosaukums', '')}".strip() for t in tops]
                x["biroja_vertiba"] = f"{row['birojs']}" + (f" — {'; '.join(names)}" if names else "")
                if tops:
                    src_b, _ = _code_sources(prov, tops[0])
                    off = next((a for a in src_b if a.get("birojs")), None)
                    if off:
                        x["biroja_isi"] = _first_sentence(f"Biroja klasifikatorā {tops[0]}. kategorijai: {off['teksts']}", 220)
            elif not row:
                off = next((a for a in x.get("avoti") or [] if a.get("birojs")), None)
                x["biroja_isi"] = ""
        elif lk.startswith("Papildkods"):
            x["musu_isi"] = _model_short(x["vertiba"], x.get("citats"), x.get("musu", "").replace("Valodas modelis: ", ""))
            off = next((a for a in x.get("avoti") or [] if a.get("birojs")), None)
            x["biroja_isi"] = _first_sentence(f"Biroja klasifikatorā kodam: {off['teksts']}", 220) if off else ""
        elif lk == "Iesnieguma veids":
            x["musu_isi"] = _first_sentence(res.get("veidaPamatojums")) or "—"
        elif lk in ("Prioritāte", "Piekritība", "Virzības priekšlikums"):
            did = {"Prioritāte": "DeterminePriority", "Piekritība": "AssessJurisdiction",
                   "Virzības priekšlikums": "ProposeOutcome"}[lk]
            x["musu_isi"] = _rule_short(dec.get(did) or {})
            row = et.get({"Prioritāte": "Prioritāte", "Virzības priekšlikums": "Iznākums"}.get(lk, "_"))
            x["biroja_vertiba"] = row.get("birojs") if row else None
            x["sakrit"] = row.get("sakrit") if row else None
            x["biroja_isi"] = _first_sentence(x.get("biroja"))
            if lk == "Virzības priekšlikums" and piez and len(piez) > 30:   # a real note, not just the sender's name
                x["biroja_isi"] = _first_sentence(f"Biroja piezīme šai vēstulei: {piez}", 220)
            if x["biroja_vertiba"] in ("—", ""):
                x["biroja_vertiba"] = None
        x.setdefault("biroja_vertiba", None)
        x.setdefault("sakrit", None)
        x["biroja_isi"] = x.get("biroja_isi") or ""
    for x in out:
        if "jautajumi" not in x:
            x["jautajumi"] = [x["jautajums"]] if x.get("jautajums") else []
        x.pop("jautajums", None)
    return {"lemumi": out, "etalons": bool(etalons), "etalona_avots": etalons.get("avots"),
            "biroja_nr": etalons.get("biroja_nr")}
