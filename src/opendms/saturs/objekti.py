"""Classifier entries and their explanations, read and edited in place.

Two XML formats are handled:
* the example classifier format (urn:lv:example:klasifikators:1.0, klasifikators.xml):
  Joma / Kategorija / Apakskategorija / Tema, explanations carry avots and statuss attributes;
* the unified classifier format (urn:lv:dvs:klasifikatori:1.0): nested Vieniba elements,
  plain explanation text, provenance as Ipasiba skaidrojumaAvots / skaidrojumaStatuss.

Only the explanation elements (Skaidrojums, Ieklauj, Neieklauj, Piemers) are changed; the
rest of the file, codes and names included, is left exactly as it is.
"""

from __future__ import annotations

from typing import Optional

from lxml import etree

TB_NS = "urn:lv:example:klasifikators:1.0"
UNI_NS = "urn:lv:dvs:klasifikatori:1.0"
EXPL = ("Skaidrojums", "Ieklauj", "Neieklauj", "Piemers")
TB_LEVELS = ("Joma", "Kategorija", "Apakskategorija", "Tema")
MAX_LEN = {"Skaidrojums": 800, "Ieklauj": 300, "Neieklauj": 300, "Piemers": 300}
STATUSES = ("melnraksts", "apstiprinats")


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _name(el) -> str:
    for c in el:
        if _local(c.tag) == "Nosaukums" and (c.get("valoda") in (None, "lv")):
            return (c.text or "").strip()
    return ""


def _parse(xml: bytes):
    return etree.fromstring(xml, etree.XMLParser(remove_blank_text=False))


def fmt(xml: bytes) -> str:
    ns = etree.QName(_parse(xml)).namespace
    return "tb" if ns == TB_NS else "uni" if ns == UNI_NS else "cits"


def _expl_tb(el) -> dict:
    out = {k: [] for k in EXPL}
    for c in el:
        t = _local(c.tag)
        if t in EXPL:
            out[t].append({"teksts": (c.text or "").strip(), "avots": c.get("avots") or "",
                           "statuss": c.get("statuss") or "melnraksts"})
    return out


def _props(el) -> dict:
    return {c.get("nosaukums"): (c.text or "").strip() for c in el if _local(c.tag) == "Ipasiba"}


def _expl_uni(el) -> dict:
    p = _props(el)
    av, st = p.get("skaidrojumaAvots", ""), p.get("skaidrojumaStatuss", "melnraksts")
    out = {k: [] for k in EXPL}
    for c in el:
        t = _local(c.tag)
        if t in EXPL:
            out[t].append({"teksts": (c.text or "").strip(), "avots": av, "statuss": st})
    return out


def entries(xml: bytes) -> list[dict]:
    """Every entry in document order: kods, limenis, nosaukums, joma, vecaks, izvelams, statuss, skaidrojums."""
    root = _parse(xml)
    out: list[dict] = []
    if etree.QName(root).namespace == TB_NS:
        def walk(el, joma, parent):
            for c in el:
                t = _local(c.tag)
                if t not in TB_LEVELS:
                    continue
                k = c.get("kods")
                j = k if t == "Joma" else joma
                out.append({"kods": k, "limenis": t, "nosaukums": _name(c), "joma": j, "vecaks": parent,
                            "izvelams": t != "Joma" and c.get("izvelams") != "false",
                            "statuss": c.get("statuss") or "aktivs", "skaidrojums": _expl_tb(c)})
                walk(c, j, k)
        walk(root, None, None)
    else:
        def walk(el, top, parent):
            for c in el:
                if _local(c.tag) != "Vieniba":
                    continue
                k = c.get("kods")
                t = top or k
                out.append({"kods": k, "limenis": c.get("limenis"), "nosaukums": _name(c), "joma": t,
                            "vecaks": parent, "izvelams": c.get("izvelams") != "false",
                            "statuss": c.get("statuss") or "aktivs", "skaidrojums": _expl_uni(c)})
                walk(c, t, k)
        walk(root, None, None)
    return out


def check(data: dict) -> list[str]:
    errs = []
    for k in EXPL:
        items = data.get(k) or []
        if k == "Skaidrojums" and len(items) > 1:
            errs.append("Skaidrojums var būt tikai viens.")
        for it in items:
            txt = (it.get("teksts") or "").strip()
            if txt and len(txt) < 2:
                errs.append(f"{k}: teksts par īsu.")
            if len(txt) > MAX_LEN[k]:
                errs.append(f"{k}: teksts garāks par {MAX_LEN[k]} rakstzīmēm ({len(txt)}).")
            if (it.get("statuss") or "melnraksts") not in STATUSES:
                errs.append(f"{k}: nederīgs statuss.")
    return errs


def _find(root, kods: str):
    for el in root.iter():
        if el.get("kods") == kods and _local(el.tag) in TB_LEVELS + ("Vieniba",):
            return el
    return None


def _clean(data: dict) -> dict:
    return {k: [dict(it, teksts=(it.get("teksts") or "").strip()) for it in (data.get(k) or [])
                if (it.get("teksts") or "").strip()] for k in EXPL}


def set_explanations(xml: bytes, kods: str, data: dict, with_provenance: Optional[bool] = None) -> bytes:
    """Replace one entry's explanations; returns the whole file."""
    root = _parse(xml)
    ns = etree.QName(root).namespace
    el = _find(root, kods)
    if el is None:
        raise KeyError(kods)
    data = _clean(data)
    for c in list(el):
        if _local(c.tag) in EXPL:
            prev = c.getprevious()
            if prev is not None:
                prev.tail = c.tail
            else:
                el.text = c.tail
            el.remove(c)
    names = [c for c in el if _local(c.tag) == "Nosaukums"]
    anchor = names[-1]
    before = anchor.getprevious()
    sib = (before.tail if before is not None else el.text) or "\n    "   # indentation between siblings
    pos = list(el).index(anchor) + 1
    tb = ns == TB_NS
    last = None
    for k in EXPL:
        for it in data[k]:
            attrs = {"avots": it.get("avots") or "pienemums", "statuss": it.get("statuss") or "melnraksts"} \
                if tb and with_provenance is not False else {}
            new = etree.Element("{%s}%s" % (ns, k), attrs)
            new.text = it["teksts"]
            new.tail = sib
            el.insert(pos, new)
            pos += 1
            last = new
    if last is not None:
        last.tail, anchor.tail = anchor.tail, sib
    if ns == UNI_NS and with_provenance:
        first = next((it for k in EXPL for it in data[k]), None)
        _set_prop(el, "skaidrojumaAvots", (first or {}).get("avots") or "")
        _set_prop(el, "skaidrojumaStatuss", (first or {}).get("statuss") or "melnraksts")
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def _set_prop(el, name: str, value: str) -> None:
    ns = etree.QName(el).namespace
    cur = next((c for c in el if _local(c.tag) == "Ipasiba" and c.get("nosaukums") == name), None)
    if not value:
        if cur is not None:
            el.remove(cur)
        return
    if cur is None:
        # Ipasiba comes after everything but child Vieniba elements
        kids = list(el)
        idx = next((i for i, c in enumerate(kids) if _local(c.tag) == "Vieniba"), len(kids))
        cur = etree.Element("{%s}Ipasiba" % ns, nosaukums=name)
        if idx:
            prev = kids[idx - 1]
            cur.tail = prev.tail                                   # what followed prev now follows cur
            prev.tail = kids[idx - 2].tail if idx >= 2 else el.text  # sibling indentation
        el.insert(idx, cur)
    cur.text = value


def entry_changes(before: bytes, after: bytes) -> list[dict]:
    """Entries whose explanations differ between two versions of a file."""
    a = {e["kods"]: e for e in entries(before)} if before else {}
    b = {e["kods"]: e for e in entries(after)} if after else {}
    out = []
    for k, e in b.items():
        if a.get(k, {}).get("skaidrojums") != e["skaidrojums"]:
            out.append({"kods": k, "nosaukums": e["nosaukums"], "bija": (a.get(k) or {}).get("skaidrojums"),
                        "ir": e["skaidrojums"]})
    return out
