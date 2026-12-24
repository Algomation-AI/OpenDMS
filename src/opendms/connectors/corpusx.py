"""CorpusX connector — Latvian and EU law, case law and Tiesībsarga practice (api.corpusx.lv).

The DVS uses CorpusX as its legal source: the legal analysis, the reply letters, the
information requests and the opinions cite only units fetched from here. Every unit a
document relies on is fetched again and stored as a *citation record*: the verbatim
text, its SHA-256, the act's consolidated version date and the CorpusX dataset commit.
A later reader can check the quote against the same version (corpusx.lv/parluks/#<id>).

Access: server to server with the DVS's own API key (header X-API-Key). The key is
issued per client on the CorpusX gateway and can be revoked there alone. Only text with
personal data masked is ever sent (search queries); CorpusX holds no DVS documents.

Failures never raise (see connectors/base.py).
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

import httpx

from opendms.connectors.base import Field, Operation, Result, missing_fields

KIND = "corpusx"
DISPLAY_NAME = "CorpusX"
IMPLEMENTED = True
SUMMARY = "CorpusX tiesību datubāze — normas, tiesu prakse, Tiesībsarga prakse; pārbaudītas atsauces."
PARLUKS = "https://corpusx.lv/parluks/#"
KINDS = ("law", "mkn", "eu", "tb", "st", "at", "atp", "apg", "ecthr", "cjeu", "kp", "sprk", "statute", "lp")

CONFIG_FIELDS = (
    Field("base_url", "CorpusX API adrese", placeholder="https://api.corpusx.lv/v1",
          help="Publiskā CorpusX API bāzes adrese ar /v1."),
    Field("default_kinds", "Avotu veidi pēc noklusējuma", required=False, placeholder="law,mkn,tb,st,at",
          help="Komatiem atdalīti: " + ", ".join(KINDS) + ". Tukšs = visi."),
)

SECRET_FIELDS = (
    Field("api_key", "API atslēga", kind="password",
          help="DVS klienta atslēga (CorpusX vārtejā). Glabājas šifrēta, netiek atgriezta."),
)

OPERATIONS = (
    Operation("retrieve", "connector/corpusx.retrieve",
              "Ranžēta meklēšana tiesību vienībās (likumi, MK noteikumi, prakse).", direction="inbound"),
    Operation("unit", "connector/corpusx.unit",
              "Vienas vienības precīzs teksts ar versiju un izcelsmi.", direction="inbound"),
    Operation("verify", "connector/corpusx.verify",
              "Atsauču pārbaude: katru vienību iegūst no jauna un saglabā tekstu, SHA-256 un versiju.",
              direction="inbound"),
)

SPEC: tuple[str, ...] = ()


def _base(config: dict) -> str:
    return str(config.get("base_url") or "https://api.corpusx.lv/v1").rstrip("/")


def _headers(secret: dict) -> dict:
    return {"X-API-Key": secret.get("api_key") or "", "Accept": "application/json"}


async def _get(config: dict, secret: dict, path: str, params: dict | None = None, timeout: float = 60.0):
    async with httpx.AsyncClient(timeout=timeout) as c:
        return await c.get(_base(config) + path, params=params, headers=_headers(secret))


def citation(payload: dict) -> dict:
    """Citation record from a /unit response — what a document stores for each norm it relies on."""
    u = payload.get("unit") or {}
    act = payload.get("act") or {}
    vri = payload.get("vri") or {}
    prov = payload.get("provenance") or {}
    db = payload.get("database") or {}
    text = u.get("text") or ""
    return {
        "id": u.get("id"),
        "atsauce": vri.get("citation") or u.get("id"),
        "akts": act.get("title"),
        "aktaId": act.get("id"),
        "vieta": u.get("place"),
        "virsraksts": u.get("heading"),
        "teksts": text,
        "tekstaSha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None,
        "statuss": u.get("status"),
        "aktaVersija": act.get("version_as_of"),
        "tekstaPamats": act.get("text_basis"),
        "avots": prov.get("ssot_url"),
        "avotaSha256": prov.get("source_sha256"),
        "datuKopa": db.get("dataset_commit"),
        "datuKopaAtjaunota": db.get("dataset_updated"),
        "parluks": PARLUKS + str(u.get("id") or ""),
        "iegutsLaiks": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


async def test(config: dict, secret: dict) -> Result:
    miss = missing_fields(CONFIG_FIELDS, config) + missing_fields(SECRET_FIELDS, secret)
    if miss:
        return Result.fail("trūkst: " + ", ".join(miss))
    try:
        r = await _get(config, secret, "/me", timeout=20.0)
    except httpx.HTTPError as e:
        return Result.fail(f"CorpusX nav sasniedzams: {type(e).__name__}")
    if r.status_code in (401, 403):
        return Result.fail("CorpusX neatpazina API atslēgu")
    if r.status_code != 200:
        return Result.fail(f"CorpusX atbildēja {r.status_code}")
    return Result.good(klients=(r.json() or {}).get("username"))


async def invoke(operation: str, config: dict, secret: dict, inputs: dict, ctx: dict) -> Result:
    if not secret.get("api_key"):
        return Result.fail("CorpusX savienojumam nav API atslēgas")
    try:
        if operation == "retrieve":
            q = str(inputs.get("q") or inputs.get("query") or "").strip()[:500]
            if len(q) < 2:
                return Result.fail("meklēšanai vajag vismaz 2 rakstzīmes")
            kinds = inputs.get("kinds") or config.get("default_kinds") or ""
            if isinstance(kinds, (list, tuple)):
                kinds = ",".join(kinds)
            r = await _get(config, secret, "/retrieve",
                           {"q": q, "kinds": kinds, "mode": inputs.get("mode") or "any",
                            "limit": int(inputs.get("limit") or 10)})
            if r.status_code != 200:
                return Result.fail(f"CorpusX meklēšana: {r.status_code}")
            items = [{k: i.get(k) for k in ("id", "kind", "act_id", "act_title", "place", "heading", "text", "score")}
                     | {"parluks": PARLUKS + str(i.get("id"))} for i in (r.json() or {}).get("items") or []]
            return Result.good(items=items, q=q, kinds=kinds)

        if operation == "unit":
            uid = str(inputs.get("id") or "").strip()
            r = await _get(config, secret, f"/unit/{uid}")
            if r.status_code == 404:
                return Result.fail(f"vienība nav atrasta: {uid}", not_found=True)
            if r.status_code != 200:
                return Result.fail(f"CorpusX vienība {uid}: {r.status_code}")
            return Result.good(citation=citation(r.json()), raw=r.json())

        if operation == "verify":
            ids = [str(x).strip() for x in (inputs.get("ids") or []) if str(x).strip()][:50]
            out, bad = [], []
            async with httpx.AsyncClient(timeout=60.0) as c:
                for uid in dict.fromkeys(ids):
                    try:
                        r = await c.get(f"{_base(config)}/unit/{uid}", headers=_headers(secret))
                    except httpx.HTTPError as e:
                        bad.append({"id": uid, "iemesls": f"nav sasniedzams ({type(e).__name__})"})
                        continue
                    if r.status_code != 200:
                        bad.append({"id": uid, "iemesls": "nav atrasts" if r.status_code == 404 else f"kļūda {r.status_code}"})
                        continue
                    cit = citation(r.json())
                    if not cit["teksts"]:
                        bad.append({"id": uid, "iemesls": "vienībai nav teksta (virsraksts vai izslēgta)"})
                        continue
                    if cit["statuss"] and cit["statuss"] != "in_force":
                        cit["bridinajums"] = f"statuss: {cit['statuss']}"
                    out.append(cit)
            return Result(ok=not bad, reason="" if not bad else f"{len(bad)} atsauces nav pārbaudītas",
                          data={"atsauces": out, "nepārbaudītas": bad})
    except httpx.HTTPError as e:
        return Result.fail(f"CorpusX nav sasniedzams: {type(e).__name__}")
    return Result.fail(f"nezināma darbība: {operation}")
