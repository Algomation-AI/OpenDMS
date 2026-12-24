"""
Builds a document package of the Dokumentu metadatu standarts v2.2:

    <LV-DOK_...>/
        metadati.xml      DokumentaPakotne  (dokumenta-metadati-v2.xsd)
        aprite.xml        DokumentuAprite   (dokumenta-aprite-v2.xsd)
        datnes/<name>     the document's files
        SHA256SUMS        checksums of every other file in the package

Pure functions: plain dicts in, bytes out. Loading from the database and
writing to storage is done by opendms.standard.service.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from lxml import etree

from opendms.standard.ids import (
    ORG_DID_RE,
    RIGA,
    document_did,
    package_folder,
)

NS_META = "urn:lv:dvs:dokumentu-metadati:2.0"
NS_TRACK = "urn:lv:dvs:dokumentu-aprite:2.2"
SCHEMA_DIR = Path(__file__).parent / "schemas"
META_XSD = SCHEMA_DIR / "dokumenta-metadati-v2.xsd"
TRACK_XSD = SCHEMA_DIR / "dokumenta-aprite-v2.xsd"

# OpenDMS lifecycle event -> standard event type and the status it leads to
EVENT_MAP = {
    "DocumentCreated":  ("DokumentsIzveidots", "Projekts"),
    "DocumentSent":     ("DokumentsNosutits", None),
    "DocumentReceived": ("DokumentsSanemts", "Registrets"),
    "DocumentAssigned": ("DokumentsPieskirtsIzpildei", "Izpilde"),
    "DocumentDecided":  ("DokumentsLemums", None),
    "DocumentArchived": ("DokumentsNodotsArhivam", "NodotsArhivam"),
    "Vizets":           ("DokumentsVizets", None),          # arhivēšana 08: vīza
    "ParakstitsDVS":    ("DokumentsParakstits", None),      # MK 282 30. p.
    # iekšējā virzība: maršrutēšanas priekšlikums nodots struktūrvienībai un tās lēmums
    "uapf.review.requested": ("DokumentsIzskatisana", "Izskatisana"),
    "uapf.review.decided":   ("DokumentsLemums", None),
}

ROLE_LV = {"nodalas-jurists": "Nodaļas jurists", "nodalas-vaditajs": "Nodaļas vadītājs",
           "lietvedis": "Lietvedis", "padomnieks": "Padomnieks"}
REVIEW_LV = {"apstiprinats": "apstiprināts", "labots": "labots", "noraidits": "noraidīts"}


def _review(ev: dict, details: dict) -> tuple[Optional[dict], Optional[str]]:
    """Izpilde block and note for the internal routing events (uapf.review.*)."""
    prop = details.get("proposal") or {}
    dept = details.get("department") or prop.get("department")
    role = details.get("role") or prop.get("role")
    if ev.get("event_type") == "uapf.review.requested":
        izp = {"vards": ROLE_LV.get(role, role or "Struktūrvienības darbinieks"), "vieniba": dept,
               "uzdevums": "Izskatīt virzības priekšlikumu un pieņemt lēmumu"} if dept else None
        note = "; ".join(x for x in [f"Nodots izskatīšanai: {dept}" if dept else None,
                                      prop.get("virzibasPamats")] if x)
        return izp, note or None
    st = REVIEW_LV.get(details.get("status"), details.get("status"))
    note = "; ".join(x for x in [f"Virzības priekšlikums {st}" + (f": {dept}" if dept else "") if st else None,
                                  details.get("comment")] if x)
    return None, note or None
STANDARD_EVENTS = {
    "DokumentsIzveidots": "Projekts", "DokumentsRegistrets": "Registrets",
    "PavadvestuleIzveidota": "Projekts", "DokumentsNosutits": None,
    "DokumentsSanemts": "Registrets", "DokumentsParsutits": None,
    "DokumentsPieskirtsIzpildei": "Izpilde", "DokumentsIzskatisana": "Izskatisana",
    "DokumentsVizets": None, "DokumentsParakstits": None, "DokumentsLemums": None,
    "DokumentsIzpildits": "Izpildits", "DokumentsAtgriezts": None,
    "DokumentsSlegts": "Slegts", "DokumentsNodotsArhivam": "NodotsArhivam",
    "DokumentsArhivets": "Arhivets", "DokumentsIznicinats": "Iznicinats",
    "TerminsNoteikts": None, "TerminsPagarinats": None, "EskalacijaUzsakta": None, "TerminsKavets": None,
}

PRONOM = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "fmt/412",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "fmt/214",
    "application/vnd.oasis.opendocument.text": "fmt/291",
    "text/plain": "x-fmt/111",
    "application/xml": "fmt/101",
    "text/xml": "fmt/101",
}

CHANNELS = {"EAdrese", "EPasts", "DVSIntegracija", "API", "Portals", "Klatiene", "Pasts", "DVSLietotajs"}
PARTY_TYPES = {"ValstsIestade", "Pasvaldiba", "JuridiskaPersona", "FiziskaPersona", "Cits"}
INFO_STATUS = {"Visparpieejama", "IerobezotasPieejamibas", "DienestaVajadzibam"}
DISPOSITIONS = {"Iznicinat", "NodotArhivam", "Parskatit"}
TRIGGERS = {"NoDokumentaDatuma", "NoLietasSlegsanas", "NoIzpildes", "NoNotikuma"}



SEM_NS = "urn:lv:dvs:dokumentu-semantika:1.0"
SEM_TIPS = {"iestade": "ValstsIestade", "pasvaldiba": "Pasvaldiba", "juridiska-persona": "JuridiskaPersona",
            "fiziska-persona": "FiziskaPersona"}


def semantic_parties(semantic_xml) -> list[dict]:
    """Named participants of the semantic description: [{loma, tips, nosaukums}].
    Unnamed ones (persons whose name is not kept) are left out — nothing is invented."""
    if not semantic_xml:
        return []
    try:
        root = etree.fromstring(semantic_xml if isinstance(semantic_xml, bytes) else semantic_xml.encode())
    except Exception:
        return []
    out = []
    for d in root.iter(f"{{{SEM_NS}}}Dalibnieks"):
        name = (d.findtext(f"{{{SEM_NS}}}Nosaukums") or "").strip()
        if name:
            out.append({"loma": (d.findtext(f"{{{SEM_NS}}}Loma") or "").strip(),
                        "tips": SEM_TIPS.get((d.findtext(f"{{{SEM_NS}}}Tips") or "").strip(), "Cits"),
                        "nosaukums": name})
    return out

# ── helpers ────────────────────────────────────────────────────────────────

def _ts(value: Any) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str) and value:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    else:
        dt = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _riga(value: Any) -> str:
    return _ts(value).astimezone(RIGA).isoformat(timespec="seconds")


def _el(parent, ns: str, name: str, text: Any = None, **attrs) -> etree._Element:
    e = etree.SubElement(parent, f"{{{ns}}}{name}")
    for k, v in attrs.items():
        if v is not None:
            e.set(k, str(v))
    if text is not None:
        e.text = str(text)
    return e


def _opt(parent, ns: str, name: str, text: Any) -> None:
    if text not in (None, ""):
        _el(parent, ns, name, text)


def _pick(value: Optional[str], allowed: set, default: str) -> str:
    return value if value in allowed else default


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ── metadati.xml ───────────────────────────────────────────────────────────

def build_metadata_xml(
    *,
    org: dict,
    document: dict,
    files: list[dict],
    rules: dict,
    creator: Optional[dict] = None,
    system: Optional[dict] = None,
    generated_at: Optional[datetime] = None,
    semantic_xml: Optional[bytes] = None,
    semantic_version: Optional[str] = None,
    extras: Optional[dict] = None,
) -> bytes:
    """
    org       {std_code, name, org_did?, reg_number?, e_address?}
    document  {doc_uid, title, content_summary?, created_at, registration_number?,
               id, sdk_did?, metadata{}}
    files     [{std_id, file_name, mime_type?, file_size, checksum_sha256,
                is_primary, storage_key}]
    rules     process decisions: documentType{code,name}, case{id,index,name,year},
              schemeId, schemeVersion?, retention{years|permanent, trigger,
              disposition}, infoStatus, personalData, legalBasis?, archiveLevel?
    creator   {id, full_name, department?, email?}
    extras    arhivēšana (archive/docmeta.package_extras): fonds, addressees, signatures,
              extension (ark:DokumentaArhivaMetadati elements)
    """
    extras = extras or {}
    M = NS_META
    root = etree.Element(f"{{{M}}}DokumentaPakotne", nsmap={"dm": M})
    root.set("shemasVersija", "2.0")
    root.set("izveidotsUz", _riga(generated_at))

    system = system or {}
    ctx = _el(root, M, "SistemasKonteksts")
    _el(ctx, M, "SistemasNosaukums", system.get("name") or "OpenDMS")
    _opt(ctx, M, "SistemasInstance", system.get("instance"))
    _el(ctx, M, "Vide", _pick(system.get("environment"), {"PROD", "TEST", "DEV"}, "TEST"))

    o = _el(root, M, "IpasniekaOrganizacija")
    _el(o, M, "OrgKods", org["std_code"])
    _el(o, M, "OrgNosaukums", org["name"])
    if org.get("org_did") and ORG_DID_RE.match(org["org_did"]):
        _el(o, M, "OrgDID", org["org_did"])
    _opt(o, M, "RegistracijasNumurs", org.get("reg_number"))
    if org.get("e_address"):
        k = _el(o, M, "Kontakti")
        _el(k, M, "EAdrese", org["e_address"])

    meta = document.get("metadata") or {}
    d = _el(root, M, "Dokuments")
    _el(d, M, "DokumentaID", document["doc_uid"])
    did = document_did(org.get("org_did"), document["doc_uid"])
    if did:
        _el(d, M, "DokumentaDID", did)

    ext = _el(d, M, "ArejieIdentifikatori")
    if document.get("registration_number"):
        _el(ext, M, "Identifikators", document["registration_number"],
            tips="RegistracijasNumurs", avots=system.get("instance") or "OpenDMS")
    _el(ext, M, "Identifikators", str(document["id"]), tips="DVSIeksejaisID",
        avots=system.get("instance") or "OpenDMS")
    if document.get("sdk_did"):
        _el(ext, M, "Identifikators", document["sdk_did"], tips="Cits", avots="VeriDocs SDK")

    _el(d, M, "Virsraksts", document["title"])
    _opt(d, M, "Apraksts", document.get("content_summary"))
    created = _ts(document.get("created_at"))
    _el(d, M, "DokumentaDatums", meta.get("documentDate") or created.astimezone(RIGA).date().isoformat())
    _el(d, M, "RegistretsUz", _riga(created))
    _el(d, M, "Valoda", meta.get("language") or "lv")

    dt = rules.get("documentType") or {}
    v = _el(d, M, "DokumentaVeids")
    _el(v, M, "VeidaKods", dt.get("code") or "VISP")
    _el(v, M, "VeidaNosaukums", dt.get("name") or "Vispārīgs dokuments")
    _opt(v, M, "KlasifikatoraVersija", dt.get("version"))

    case = rules.get("case") or {}
    k = _el(d, M, "Klasifikacija")
    _el(k, M, "ShemasID", rules.get("schemeId") or f"urn:lv:dvs:nomenklatura:{org['std_code']}")
    _opt(k, M, "ShemasVersija", rules.get("schemeVersion"))
    kl = _el(k, M, "KlasifikacijasLieta")
    _el(kl, M, "LietasID", case["id"])
    _el(kl, M, "LietasIndekss", case.get("index") or "0")
    _el(kl, M, "LietasNosaukums", case.get("name") or "Nenoteikta lieta")
    _opt(kl, M, "LietasGads", case.get("year"))

    ret = rules.get("retention") or {}
    g = _el(d, M, "Glabasana")
    if ret.get("permanent"):
        _el(g, M, "GlabasanasTermins", "", veids="Pastavigi")
    else:
        _el(g, M, "GlabasanasTermins", int(ret.get("years") or 5), veids="Gadi")
    _el(g, M, "GlabasanasTriggeris", _pick(ret.get("trigger"), TRIGGERS, "NoLietasSlegsanas"))
    _el(g, M, "IznicinasanasDarbiba", _pick(ret.get("disposition"), DISPOSITIONS, "Iznicinat"))
    _el(g, M, "JuridiskaisAizliegums", "true" if ret.get("legalHold") else "false")
    _opt(g, M, "NomenklaturasKods", case.get("index"))

    a = _el(d, M, "Arhivs")
    _opt(a, M, "FondaNumurs", extras.get("fonds"))
    _el(a, M, "AprakstaLimenis", "dokuments")
    nodots = extras.get("nodots") or {}
    _opt(a, M, "NodosanasPlanaID", nodots.get("plans") and f"plans-{nodots['plans']}")
    _opt(a, M, "NodosanasPakotnesID", nodots.get("pakotne"))
    _opt(a, M, "NodotsArhivamUz", nodots.get("datums"))

    s = _el(d, M, "Drosiba")
    status = _pick(rules.get("infoStatus"), INFO_STATUS, "IerobezotasPieejamibas")
    _el(s, M, "InformacijasStatuss", status)
    _el(s, M, "SaturPersonasDatus", "true" if rules.get("personalData", True) else "false")
    if status != "Visparpieejama":
        p = _el(s, M, "PiekluvesIerobezojums")
        _el(p, M, "TiesiskaisPamatojums", rules.get("legalBasis")
            or "Informācijas atklātības likuma 5. panta otrā daļa")

    parties = semantic_parties(semantic_xml)
    addressees = extras.get("addressees") or [
        {"tips": x["tips"], "nosaukums": x["nosaukums"]} for x in parties if x["loma"] == "adresats"]
    if addressees:
        ad = _el(d, M, "Adresati")
        for x in addressees:
            pa = _el(ad, M, "Adresats")
            _el(pa, M, "PusesTips", _pick(x.get("tips"), PARTY_TYPES, "Cits"))
            _el(pa, M, "Nosaukums", x["nosaukums"])
            if x.get("did") and ORG_DID_RE.match(x["did"]):
                _el(pa, M, "OrgDID", x["did"])
            if x.get("eAdrese"):
                kk = _el(pa, M, "Kontakti")
                _el(kk, M, "EAdrese", x["eAdrese"])

    dn = _el(d, M, "Datnes")
    for n, f in enumerate(files, start=1):
        x = _el(dn, M, "Datne", loma="Pamatdatne" if f.get("is_primary") else "Pielikums",
                kartasNumurs=n)
        _el(x, M, "DatnesID", f["std_id"])
        _el(x, M, "DatnesNosaukums", f["file_name"])
        mime = f.get("mime_type") or "application/octet-stream"
        _el(x, M, "MimeVeids", mime)
        _opt(x, M, "FormataID", PRONOM.get(mime))
        _el(x, M, "IzmersBaitos", int(f.get("file_size") or 0))
        _el(x, M, "Kontrolsumma", f["checksum_sha256"], algoritms="SHA-256", kodejums="hex")
        _el(x, M, "GlabasanasAtsauce", f"datnes/{f['file_name']}", tips="Pakotne")

    i = _el(d, M, "Izcelsme")
    _el(i, M, "IzveidotsUz", _riga(created))
    c = _el(i, M, "Izveidotajs")
    creator = creator or {}
    _opt(c, M, "LietotajaID", creator.get("email") or (creator.get("id") and f"user-{creator['id']}"))
    _el(c, M, "VardsUzvards", creator.get("full_name") or "OpenDMS")
    _opt(c, M, "Strukturvieniba", creator.get("department"))
    sender = meta.get("sender") or {}
    if not sender.get("name"):
        sub = next((x for x in parties if x["loma"] == "iesniedzejs"), None)
        if sub:
            sender = {"name": sub["nosaukums"], "type": sub["tips"]}
    if sender.get("name"):
        ie = _el(i, M, "Iesniedzejs")
        _el(ie, M, "PusesTips", _pick(sender.get("type"), PARTY_TYPES, "FiziskaPersona"))
        _el(ie, M, "Nosaukums", sender["name"])
        if sender.get("email"):
            kk = _el(ie, M, "Kontakti")
            _el(kk, M, "Epasts", sender["email"])
    if meta.get("receivedAt"):
        _el(i, M, "SanemtsUz", _riga(meta["receivedAt"]))
    if meta.get("channel"):
        _el(i, M, "SanemsanasKanals", _pick(meta["channel"], CHANNELS, "DVSLietotajs"))

    # 12. Paraksti — DVS apstiprinājums bez droša e-paraksta (MK 282 30. p.; pierādījumi parakstisana.xml)
    if extras.get("signatures"):
        pr = _el(d, M, "Paraksti")
        for sg in extras["signatures"]:
            for fid in (sg.get("datnes") or [None]):
                x = _el(pr, M, "Paraksts")
                pp = _el(x, M, "Parakstitajs")
                per = sg["persona"]
                _opt(pp, M, "LietotajaID", per.get("lietotajaId"))
                _el(pp, M, "VardsUzvards", per.get("vardsUzvards") or "—")
                _opt(pp, M, "Amats", per.get("amats"))
                _opt(pp, M, "Strukturvieniba", per.get("strukturvieniba"))
                _el(x, M, "ParakstitsUz", _riga(sg["laiks"]))
                _el(x, M, "ParakstaVeids", "Vizesana")
                if fid and str(fid).startswith("LV-DATNE:"):
                    _el(x, M, "ParakstitaDatnesID", fid)

    # 13. Semantiskais kopsavilkums — dvs/dokumentu-semantikas-formats (lokālais slānis)
    if semantic_xml:
        sk = _el(d, M, "SemantiskaisKopsavilkums")
        if semantic_version:
            sk.set("shemasVersija", semantic_version)
        sk.append(etree.fromstring(semantic_xml))

    # 14. Paplašinājumi — ark:DokumentaArhivaMetadati (dvs/dokumentu-arhivesanas-standarts 08)
    if extras.get("extension") is not None:
        pl = _el(d, M, "Paplasinajumi")
        pl.append(extras["extension"])

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


# ── aprite.xml ─────────────────────────────────────────────────────────

def standard_events(events: Iterable[dict]) -> list[dict]:
    """Map OpenDMS document_events rows to standard events, dropping domain events."""
    out = []
    previous_status = None
    for ev in events:
        etype = ev.get("event_type")
        if etype in EVENT_MAP:
            std, status = EVENT_MAP[etype]
        elif etype in STANDARD_EVENTS:
            std, status = etype, STANDARD_EVENTS[etype]
        else:
            continue
        out.append({**ev, "std_type": std, "status_from": previous_status if status else None,
                    "status_to": status})
        if status:
            previous_status = status
    return out


def _termins(parent, T, t: dict) -> None:
    """da:TerminsType from metadata.termins / event details.termins."""
    pam = t.get("pamats") or {}
    if not (t.get("sanemtsUz") and t.get("atbildesTermins") and pam.get("apraksts") and pam.get("ilgums")):
        return
    x = _el(parent, T, "Termins")
    _el(x, T, "SanemtsUz", str(t["sanemtsUz"])[:10])
    _el(x, T, "AtbildesTermins", str(t["atbildesTermins"])[:10])
    p = _el(x, T, "TerminaPamats")
    _el(p, T, "Apraksts", pam["apraksts"])
    _opt(p, T, "VRI", pam.get("vri"))
    _el(p, T, "Ilgums", str(int(pam["ilgums"])))
    _el(p, T, "Vieniba", pam.get("vieniba") or "DarbaDienas")
    for e in t.get("pagarinajumi") or []:
        g = _el(x, T, "Pagarinajums")
        _el(g, T, "Datums", str(e["datums"])[:10])
        _el(g, T, "Lidz", str(e["lidz"])[:10])
        _el(g, T, "Iemesls", e.get("iemesls") or "-")
        _el(g, T, "PazinotsIesniedzejam", "true" if e.get("pazinotsIesniedzejam") else "false")
    if t.get("darbaDienasAtlikusas") is not None:
        _el(x, T, "DarbaDienasAtlikusas", str(int(t["darbaDienasAtlikusas"])))
    _el(x, T, "EskalacijasLimenis", str(int(t.get("eskalacijasLimenis") or 0)))
    if t.get("kavets") is not None:
        _el(x, T, "Kavets", "true" if t["kavets"] else "false")


def build_tracking_xml(
    *,
    org: dict,
    document: dict,
    events: list[dict],
    users: dict[int, dict],
    generated_at: Optional[datetime] = None,
) -> bytes:
    """events: output of standard_events(), each with a persisted std_id."""
    T = NS_TRACK
    root = etree.Element(f"{{{T}}}DokumentuAprite", nsmap={"da": T})
    root.set("shemasVersija", "2.2")
    root.set("izveidotsUz", _riga(generated_at))

    h = _el(root, T, "DokumentaVesture")
    ref = _el(h, T, "DokumentaAtsauce")
    _el(ref, T, "DokumentaID", document["doc_uid"])
    did = document_did(org.get("org_did"), document["doc_uid"])
    if did:
        _el(ref, T, "DokumentaDID", did)
    _el(ref, T, "Virsraksts", document["title"])
    _meta = document.get("metadata")
    if isinstance(_meta, str):
        import json as _json
        _meta = _json.loads(_meta or "{}")
    if (_meta or {}).get("termins"):
        _termins(h, T, _meta["termins"])

    for ev in events:
        details = ev.get("details") or {}
        n = _el(h, T, "Notikums")
        _el(n, T, "NotikumaID", ev["std_id"])
        _el(n, T, "NotikumaTips", ev["std_type"])
        _el(n, T, "NotikumaLaiks", _riga(ev.get("created_at")))
        iz = _el(n, T, "Izdevejs")
        _el(iz, T, "OrgKods", org["std_code"])
        _el(iz, T, "OrgNosaukums", org["name"])
        if org.get("org_did") and ORG_DID_RE.match(org["org_did"]):
            _el(iz, T, "OrgDID", org["org_did"])
        actor = users.get(ev.get("actor_id")) if ev.get("actor_id") else None
        if actor:
            w = _el(n, T, "Darbinieks")
            _opt(w, T, "LietotajaID", actor.get("email"))
            _el(w, T, "VardsUzvards", actor.get("full_name") or actor.get("email"))
            _opt(w, T, "Strukturvieniba", actor.get("department"))
        else:
            w = _el(n, T, "Darbinieks", veids="Sistema")
            _el(w, T, "VardsUzvards", details.get("performedBy") or "OpenDMS process")
        if ev["std_type"] in ("DokumentsRegistrets", "DokumentsSanemts") and details.get("registration_number"):
            _el(n, T, "LokalaisRegistracijasNumurs", details["registration_number"])
        if ev.get("status_to"):
            sm = _el(n, T, "StatusaMaina")
            _opt(sm, T, "NoStatusa", ev.get("status_from"))
            _el(sm, T, "UzStatusu", ev["status_to"])
        izp, review_note = (_review(ev, details) if str(ev.get("event_type", "")).startswith("uapf.review.")
                            else (None, None))
        if izp:
            z = _el(n, T, "Izpilde")
            w2 = _el(z, T, "Izpilditajs")
            _el(w2, T, "VardsUzvards", izp["vards"])
            _opt(w2, T, "Strukturvieniba", izp["vieniba"])
            _opt(z, T, "Uzdevums", izp["uzdevums"])
        if details.get("termins"):
            _termins(n, T, details["termins"])
        note = review_note or details.get("note") or details.get("recipient_org_did")
        _opt(n, T, "Piezime", note)

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=True)


# ── assembling and checking ────────────────────────────────────────────────

def assemble(metadata_xml: bytes, tracking_xml: bytes, files: dict[str, bytes],
             technical: Optional[dict[str, bytes]] = None) -> dict[str, bytes]:
    """Return {relative path: bytes} for the whole package, SHA256SUMS included.
    technical: extra top-level files (e.g. parakstisana.xml, MK 282 30. p.)."""
    out: dict[str, bytes] = {"metadati.xml": metadata_xml, "aprite.xml": tracking_xml, **(technical or {})}
    for name, data in files.items():
        out[f"datnes/{name}"] = data
    lines = [f"{sha256_hex(data)}  {path}" for path, data in out.items()]
    out["SHA256SUMS"] = ("\n".join(lines) + "\n").encode("utf-8")
    return out


_schemas: dict[str, etree.XMLSchema] = {}
STANDARD_REPO = "dvs/dokumentu-metadatu-standarts"
_remote = {"dir": None, "rev": ""}


async def refresh_standard_schemas() -> dict:
    """Read the standard's XSDs from ProcessGit (STANDARD_REPO, main) — the single
    source. The copies in schemas/ are used only while ProcessGit cannot be read."""
    import io, logging, tempfile, zipfile
    from opendms.uapf.learning import fetch_repo_zip
    try:
        data = await fetch_repo_zip(*STANDARD_REPO.split("/"))
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            rev = (z.comment or b"").decode("ascii", "ignore")[:12] or sha256_hex(data)[:12]
            if rev != _remote["rev"]:
                d = Path(tempfile.gettempdir()) / "opendms-standarts" / rev
                d.mkdir(parents=True, exist_ok=True)
                for n in z.namelist():
                    rel = n.split("/", 1)[-1]
                    if rel.startswith("shemas/") and rel.endswith(".xsd"):
                        (d / rel[len("shemas/"):]).write_bytes(z.read(n))
                _remote.update(dir=d, rev=rev)
    except Exception as e:
        logging.getLogger(__name__).warning("Standard XSDs not readable from ProcessGit (%s); using built-in copies", e)
    return schema_source()


def schema_source() -> dict:
    return {"avots": "processgit" if _remote["dir"] else "iebuveta-kopija",
            "repozitorijs": STANDARD_REPO, "revizija": _remote["rev"]}


def _schema(path: Path) -> etree.XMLSchema:
    if _remote["dir"] is not None and (_remote["dir"] / path.name).exists():
        path = _remote["dir"] / path.name
    key = str(path)
    if key not in _schemas:
        _schemas[key] = etree.XMLSchema(etree.parse(str(path)))
    return _schemas[key]


def validate(package: dict[str, bytes]) -> list[str]:
    """Check a package against the standard. Returns a list of problems (empty = valid)."""
    problems: list[str] = []
    for name, xsd in (("metadati.xml", META_XSD), ("aprite.xml", TRACK_XSD)):
        if name not in package:
            problems.append(f"{name}: missing")
            continue
        try:
            doc = etree.fromstring(package[name])
        except etree.XMLSyntaxError as e:
            problems.append(f"{name}: not well-formed: {e}")
            continue
        schema = _schema(xsd)
        if not schema.validate(doc):
            problems.extend(f"{name}: line {err.line}: {err.message}" for err in schema.error_log)

    if "metadati.xml" in package:
        try:
            meta = etree.fromstring(package["metadati.xml"])
            ns = {"dm": NS_META}
            for datne in meta.iterfind(".//dm:Datne", ns):
                name = datne.findtext("dm:DatnesNosaukums", namespaces=ns)
                size = int(datne.findtext("dm:IzmersBaitos", namespaces=ns) or -1)
                digest = datne.findtext("dm:Kontrolsumma", namespaces=ns)
                data = package.get(f"datnes/{name}")
                if data is None:
                    problems.append(f"datnes/{name}: listed in metadati.xml but missing")
                    continue
                if len(data) != size:
                    problems.append(f"datnes/{name}: size {len(data)} != IzmersBaitos {size}")
                if sha256_hex(data) != digest:
                    problems.append(f"datnes/{name}: checksum does not match metadati.xml")
        except Exception as e:  # noqa: BLE001
            problems.append(f"metadati.xml: could not check files: {e}")

    sums = package.get("SHA256SUMS", b"").decode("utf-8").splitlines()
    listed = {}
    for line in sums:
        if "  " in line:
            digest, path = line.split("  ", 1)
            listed[path] = digest
    for path, data in package.items():
        if path == "SHA256SUMS":
            continue
        if listed.get(path) != sha256_hex(data):
            problems.append(f"SHA256SUMS: wrong or missing entry for {path}")
    return problems


def folder_name(doc_uid: str) -> str:
    return package_folder(doc_uid)
