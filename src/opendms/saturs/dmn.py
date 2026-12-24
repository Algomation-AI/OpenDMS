"""DMN decision tables as editable rows, and an evaluator with the same matching rules
as the UAPF engine's DmnTableEvaluator (literals, lists, comparisons, intervals, not(),
dash = any), so the test bench gives the answer the engine will give."""

from __future__ import annotations

import re
from typing import Any, Optional

from lxml import etree

NS = "https://www.omg.org/spec/DMN/20191111/MODEL/"
N = {"d": NS}


def _q(tag: str) -> str:
    return "{%s}%s" % (NS, tag)


def _text(el) -> str:
    t = el.find("d:text", N) if el is not None else None
    return (t.text or "") if t is not None else ""


def parse(xml: bytes) -> dict:
    root = etree.fromstring(xml)
    dec = root.find("d:decision", N)
    tab = dec.find("d:decisionTable", N)
    desc = dec.find("d:description", N)
    inputs = [{"id": i.get("id"), "label": i.get("label") or "",
               "expr": _text(i.find("d:inputExpression", N)),
               "typeRef": i.find("d:inputExpression", N).get("typeRef") or "string"}
              for i in tab.findall("d:input", N)]
    outputs = [{"id": o.get("id"), "name": o.get("name") or o.get("label") or o.get("id"),
                "label": o.get("label") or "", "typeRef": o.get("typeRef") or "string"}
               for o in tab.findall("d:output", N)]
    rules = []
    for r in tab.findall("d:rule", N):
        d = r.find("d:description", N)
        rules.append({"id": r.get("id"), "apraksts": (d.text or "") if d is not None else "",
                      "ievade": [_text(e) for e in r.findall("d:inputEntry", N)],
                      "izvade": [_text(e) for e in r.findall("d:outputEntry", N)]})
    return {"decisionId": dec.get("id"), "nosaukums": dec.get("name") or "",
            "apraksts": (desc.text or "") if desc is not None else "",
            "hitPolicy": (tab.get("hitPolicy") or "UNIQUE").upper(),
            "inputs": inputs, "outputs": outputs, "rules": rules}


def check(model: dict) -> list[str]:
    """Problems an administrator must fix before the table can be saved."""
    errs = []
    ni, no = len(model["inputs"]), len(model["outputs"])
    ids = set()
    for k, r in enumerate(model["rules"], 1):
        rid = (r.get("id") or "").strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_\-]*", rid):
            errs.append(f"{k}. noteikumam nav derīga identifikatora (piem., R7).")
        elif rid in ids:
            errs.append(f"Noteikuma identifikators {rid} atkārtojas.")
        ids.add(rid)
        if len(r.get("ievade") or []) != ni or len(r.get("izvade") or []) != no:
            errs.append(f"Noteikumam {rid}: jābūt {ni} nosacījumiem un {no} rezultātiem.")
            continue
        for cell in r["ievade"]:
            if cell.count('"') % 2:
                errs.append(f"Noteikumam {rid}: nosacījumā «{cell}» trūkst pēdiņas.")
        for cell in r["izvade"]:
            if cell.count('"') % 2:
                errs.append(f"Noteikumam {rid}: rezultātā «{cell}» trūkst pēdiņas.")
    return errs


def save(xml: bytes, model: dict) -> bytes:
    """Replace the table's rules (and the decision description) with the model's; inputs
    and outputs (the columns) stay as they are."""
    parser = etree.XMLParser(remove_blank_text=False)
    root = etree.fromstring(xml, parser)
    dec = root.find("d:decision", N)
    tab = dec.find("d:decisionTable", N)
    desc = dec.find("d:description", N)
    if desc is not None and model.get("apraksts") is not None:
        desc.text = model["apraksts"]
    old = tab.findall("d:rule", N)
    indent = (old[0].getprevious().tail if old and old[0].getprevious() is not None else "\n      ")
    for r in old:
        tab.remove(r)
    last = tab.findall("d:output", N)[-1]
    last.tail = indent
    for r in model["rules"]:
        rid = r["id"].strip()
        el = etree.SubElement(tab, _q("rule"), id=rid)
        el.tail = indent
        if r.get("apraksts"):
            d = etree.SubElement(el, _q("description"))
            d.text = r["apraksts"]
        for i, cell in enumerate(r["ievade"]):
            e = etree.SubElement(el, _q("inputEntry"), id=f"{rid}_I{i}")
            etree.SubElement(e, _q("text")).text = cell.strip() or "-"
        for i, cell in enumerate(r["izvade"]):
            e = etree.SubElement(el, _q("outputEntry"), id=f"{rid}_O{i}")
            etree.SubElement(e, _q("text")).text = cell.strip()
    if tab.findall("d:rule", N):
        tab.findall("d:rule", N)[-1].tail = "\n    "
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


# ─────────────── evaluation (same rules as the engine) ───────────────

def _literal(t: str) -> Any:
    t = str(t).strip()
    if t == "true":
        return True
    if t == "false":
        return False
    if t == "null":
        return None
    if re.fullmatch(r"-?\d+(\.\d+)?", t):
        return float(t)
    if re.fullmatch(r'"[^"]*"', t) or re.fullmatch(r"'[^']*'", t):
        return t[1:-1]
    return t


def _num(v) -> Optional[float]:
    try:
        if isinstance(v, bool):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _eq(value, lit) -> bool:
    if isinstance(lit, float) and isinstance(value, str):
        return _num(value) == lit
    if isinstance(lit, float) and isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) == lit
    return value == lit


def match(entry: str, value: Any) -> bool:
    t = str(entry).strip()
    if t in ("-", ""):
        return True
    m = re.fullmatch(r"not\s*\((.*)\)", t, re.S)
    if m:
        return not match(m.group(1), value)
    m = re.fullmatch(r"([\[\](])\s*(.+?)\s*\.\.\s*(.+?)\s*([\[\])])", t)
    if m:
        lo, hi, v = _num(_literal(m.group(2))), _num(_literal(m.group(3))), _num(value)
        if lo is None or hi is None or v is None:
            return False
        return (v >= lo if m.group(1) == "[" else v > lo) and (v <= hi if m.group(4) == "]" else v < hi)
    if "," in t:
        parts, depth, buf = [], 0, ""
        for ch in t:
            if ch in "[(":
                depth += 1
            elif ch in "])":
                depth -= 1
            if ch == "," and depth <= 0:
                parts.append(buf); buf = ""
            else:
                buf += ch
        parts.append(buf)
        if len(parts) > 1:
            return any(match(p, value) for p in parts)
    m = re.fullmatch(r"(<=|>=|<|>|!=|==)\s*(.+)", t)
    if m:
        op, rhs = m.group(1), _literal(m.group(2))
        if op == "==":
            return _eq(value, rhs)
        if op == "!=":
            return not _eq(value, rhs)
        a, b = _num(value), _num(rhs)
        if a is None or b is None:
            return False
        return {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
    return _eq(value, _literal(t))


def lookup(ctx: dict, path: str):
    cur: Any = ctx
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


def evaluate(model: dict, ctx: dict) -> dict:
    """{'result': {...} | None, 'rulesFired': [...]} — FIRST/PRIORITY/UNIQUE as the engine."""
    hits = []
    for r in model["rules"]:
        if all(match(r["ievade"][i], lookup(ctx, inp["expr"])) for i, inp in enumerate(model["inputs"])):
            hits.append(r)
    if not hits:
        return {"result": None, "rulesFired": []}
    r = hits[0]
    out = {}
    for i, o in enumerate(model["outputs"]):
        v = _literal(r["izvade"][i]) if i < len(r["izvade"]) else None
        if o["typeRef"] == "number" and isinstance(v, str):
            v = _num(v)
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        out[o["name"]] = v
    return {"result": out, "rulesFired": [r["id"]]}
