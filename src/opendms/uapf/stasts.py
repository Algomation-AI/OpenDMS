"""Automatizācijas stāsts: ko sistēma ar dokumentu darīja, soli pa solim, un kāpēc.

Stāstu NERAKSTA modelis. To saliek no ierakstītajiem datiem ar fiksētām teikumu veidnēm:
- procesu notikumi (kurš solis, kad, kurā pakotnē);
- lēmumu tabulu rezultāti (noteikums, tā nosacījumi un ievades vērtības — skat. atkludosana.decisions);
- modeļa izsaukumu izsekošana (ko modelis atbildēja un ar kādu citātu, ko saimnieks pieņēma vai noraidīja).
Katrs apgalvojums norāda avotu: citātu no iesnieguma, noteikumu un failu pakotnē vai tiesību normu (VRI).
"""
from __future__ import annotations

import json
from typing import Optional

from opendms.database import get_pool

PG = "https://processgit.org"
CX = "https://corpusx.lv/parluks/#"
PROCESI = {
    "lv.dvs.ienakosa-dokumenta-registresana": "Reģistrācija",
    "lv.example.iesnieguma-virzisana": "Iesnieguma virzība",
    "lv.example.terminu-uzraudziba": "Termiņu uzraudzība",
}
FAKTI_LV = {
    "urgency": "steidzams", "ongoingHarm": "kaitējums turpinās", "courtPending": "lieta tiek skatīta tiesā",
    "socialRights": "skar sociālās tiesības", "mentionsChild": "minēts bērns", "mentionsChildren": "minēti bērni",
    "civilPolitical": "skar pilsoniskās un politiskās tiesības", "mentionsHealth": "minēta veselība",
    "mentionsPolice": "minēta policija", "mentionsPrisons": "minētas ieslodzījuma vietas", "mentionsPrivacy": "minēta privātums",
    "vulnerablePerson": "neaizsargāta persona", "discriminationGround": "norādīts diskriminācijas pamats",
    "mentionsDiscrimination": "minēta diskriminācija", "mentionsSocialServices": "minēti sociālie pakalpojumi",
    "mentionsPublicAdministration": "minēta valsts pārvalde", "publicAuthorityConduct": "iestādes rīcība",
    "addressedAuthorityFirst": "vispirms vērsies iestādē", "competentAuthorityKnown": "kompetentā iestāde zināma",
}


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
    if isinstance(x, (list, dict)):
        return json.dumps(x, ensure_ascii=False)[:160]
    return str(x)


def _cit(text: Optional[str]) -> Optional[dict]:
    return {"veids": "citats", "teksts": text.strip()} if text and str(text).strip() else None


async def _repo(pkg: Optional[str], cache: dict) -> Optional[str]:
    if not pkg:
        return None
    if pkg not in cache:
        from opendms.uapf.learning import package_repo
        try:
            cache[pkg] = await package_repo(pkg)
        except Exception:
            cache[pkg] = None
    return cache[pkg]


def _decision_step(d: dict, repo: Optional[str]) -> dict:
    rule = ", ".join(d.get("noteikums") or []) or "neviens"
    used = [i for i in d.get("ievades") or [] if i.get("izmantots")]
    if used:
        why = "; ".join(f"{i['nosaukums'] or i['izteiksme']} ir {_v(i['vertiba'])} (nosacījums: {i['nosacijums']})" for i in used)
        teikums = f"Lēmumu tabula piemēroja noteikumu {rule}, jo {why}."
    elif d.get("noteikums"):
        prev = d.get("ieprieksejie") or []
        vals = "; ".join(f"{i['nosaukums'] or i['izteiksme']} ir {_v(i['vertiba'])}" if not i.get("velak")
                         else f"{i['nosaukums'] or i['izteiksme']} vēl nebija zināms"
                         for i in d.get("ievades") or [] if i.get("vertiba") is not None or i.get("velak"))
        if prev:
            teikums = (f"Neviens no iepriekšējiem noteikumiem ({', '.join(prev)}) neatbilda"
                       + (f" ievadēm ({vals})" if vals else "") + f", tāpēc piemērots noklusējuma noteikums {rule} (bez nosacījumiem).")
        else:
            teikums = f"Piemērots noteikums {rule}; tam nav nosacījumu, tas attiecas uz visiem gadījumiem."
    else:
        teikums = "Neviens lēmumu tabulas noteikums neizpildījās."
    res = d.get("rezultats") or {}
    rez = ", ".join(f"{k} = {_v(v)}" for k, v in list(res.items())[:5])
    teksts = [teikums]
    if d.get("noteikumaApraksts"):
        teksts.append(f"Noteikuma apraksts pakotnē: {d['noteikumaApraksts']}")
    if rez:
        teksts.append(f"Rezultāts: {rez}.")
    refs = []
    if d.get("fails") and repo:
        refs.append({"veids": "noteikums", "teksts": f"{d.get('nosaukums') or d.get('lemums')} · noteikums {rule}",
                     "saite": f"{PG}/{repo}/src/branch/main/{d['fails']}"})
    for k, v in res.items():
        if "vri" in k.lower() and v:
            refs.append({"veids": "norma", "teksts": f"{res.get('terminaPamats') or v}", "saite": CX + str(v)})
    return {"virsraksts": d.get("nosaukums") or d.get("lemums"), "teksts": teksts, "atsauces": refs, "veids": "lemums"}


def _ai_step(cap: str, t: dict, out: dict) -> tuple[list[str], list[dict]]:
    p = t.get("parsed") or {}
    n = t.get("notes") or {}
    model = t.get("model") or "valodas modelis"
    txt, refs = [], []
    if t.get("error"):
        return [f"Modelis ({model}) neatbildēja: {t['error']}. Solis turpinājās bez šī rezultāta."], []
    if cap.startswith("ai.redact"):
        cats = out.get("detectedCategories") or p.get("detectedCategories") or []
        txt.append(f"Personas dati iesnieguma tekstā aizstāti ar apzīmējumiem (modelis {model}); atrastās kategorijas: "
                   f"{', '.join(map(str, cats)) or 'nav norādītas'}. Turpmākie soļi strādā ar aizklāto tekstu.")
    elif cap.startswith("submission.structure"):
        facts, claims = p.get("facts") or [], p.get("claims") or p.get("requests") or []
        txt.append(f"Iesniegums strukturēts (modelis {model}): {len(facts)} fakti, {len(claims)} prasījumi.")
        for f in facts[:3]:
            txt.append(f"Fakts: {f.get('statement')}")
            c = _cit(f.get("sourceExcerpt"))
            if c:
                refs.append(c)
    elif cap.startswith("ai.extract"):
        yes = [FAKTI_LV.get(k, k) for k, v in p.items() if v is True]
        txt.append(f"Modelis ({model}) atbildēja uz faktu jautājumiem ar «jā»: {', '.join(yes) or 'nevienu'}. "
                   f"Šiem faktiem modelis NEsniedz citātu — tos nevar pārbaudīt pret tekstu.")
        for k in ("respondentType", "competentAuthority"):
            if p.get(k):
                txt.append(f"{'Atbildētāja veids' if k == 'respondentType' else 'Kompetentā iestāde'}: {p[k]}.")
    elif cap.startswith("ai.classify"):
        kand = p.get("kandidati") or []
        if kand:
            k0 = kand[0]
            txt.append(f"Modelis ({model}) kā galveno tēmu ieteica {k0.get('kods')}: {k0.get('pamatojums') or ''}")
            c = _cit(k0.get("citats"))
            if c:
                refs.append(c)
            if len(kand) > 1:
                txt.append("Citi kandidāti: " + "; ".join(f"{x.get('kods')} — {x.get('pamatojums') or ''}" for x in kand[1:3]))
        for x in p.get("papildkodi") or []:
            if isinstance(x, dict):
                txt.append(f"Papildkods {x.get('kods')}: {x.get('pamatojums') or ''}")
                c = _cit(x.get("citats"))
                if c:
                    refs.append(c)
        if p.get("iesniegumaVeids"):
            txt.append(f"Iesnieguma veidu modelis noteica pats: {p['iesniegumaVeids']} — {p.get('veidaPamatojums') or ''}")
        if n.get("pienemti") is not None:
            pien = ", ".join(str(x.get("kods") if isinstance(x, dict) else x) for x in n.get("pienemti") or []) or "neviens"
            nor = "; ".join(f"{x.get('kods')} ({x.get('iemesls') or ''})" for x in n.get("noraiditi") or [] if isinstance(x, dict))
            txt.append(f"Sistēma pieņēma: {pien}." + (f" Noraidīja: {nor}." if nor else ""))
        if not kand:
            txt.append(f"Modeļa atbildi nevarēja nolasīt (iespējams, tā tika nogriezta); tēma netika noteikta.")
    elif cap.startswith("document.title"):
        txt.append(f"Virsraksta priekšmetu ieteica modelis ({model}): «{p.get('prieksmets') or '—'}». "
                   f"Virsrakstu sastādīja pēc kopīgajiem noteikumiem (dvs/dokumentu-metadatu-standarts, virsraksts.yaml).")
    elif cap.startswith("semantics"):
        txt.append(f"Semantiskais apraksts sagatavots (modelis {model}); tas ir informatīvs un virzību neietekmē.")
    else:
        txt.append(f"Modelis ({model}) izpildīja soli.")
    return txt, refs


def _service_text(cap: str, name: str, out: dict) -> Optional[str]:
    c = cap.split("@")[0]
    if c == "document.fetch":
        return "Sistēma nolasīja dokumentu un tā tekstu no DVS."
    if c == "identifier.assign":
        return f"Piešķirts vienotais identifikators {out.get('dokumentaId') or out.get('docUid') or ''}".strip() + "."
    if c == "task.deliver":
        return f"Iesnieguma veids nodots reģistrācijas procesam (nodots: {_v(out.get('nodots'))}, reģistrācija turpināta: {_v(out.get('turpinats'))})."
    if c == "data.write":
        return "Virzības priekšlikums saglabāts dokumentā."
    if c == "register.submit":
        return "Metadati bez personas datiem nodoti centrālajam dokumentu reģistram."
    if c == "storage.prepare":
        return "Izveidota dokumenta pakotnes glabātuve."
    if c == "package.build":
        return "Sagatavoti metadati, aprites vēsture un pārbaudīta pakotne; dokuments ievietots lietā."
    if c == "deadline.basis":
        return f"Termiņa pamats: {out.get('pamats') or '—'}, saņemts {out.get('sanemtsUz') or '—'}."
    if c == "deadline.compute":
        return f"Atbildes termiņš aprēķināts pēc darba dienu kalendāra: {out.get('atbildesTermins') or out.get('termins') or '—'}."
    if c == "escalation.raise":
        return "Eskalācija nav vajadzīga." if not out.get("eskalets") else "Izsaukta eskalācija."
    return f"Sistēma izpildīja soli «{name}»."


async def story(doc_id: int) -> dict:
    from opendms.uapf import trace, atkludosana
    pool = await get_pool()
    async with pool.acquire() as c:
        meta = _j(await c.fetchval("SELECT metadata FROM documents WHERE id=$1", doc_id))
        rows = await c.fetch("SELECT id, created_at, event_type, details FROM document_events WHERE document_id=$1 ORDER BY id", doc_id)
    decisions = await atkludosana.decisions(doc_id)
    by_dec = {}
    for d in decisions:
        by_dec.setdefault((d.get("sesija"), d.get("solis")), []).append(d)
    traces = await trace.for_document(doc_id, full=False)
    by_tr = {}
    for t in traces:
        by_tr.setdefault((t.get("session_id"), t.get("step_id")), []).append(t)
    invoked = {}
    for r in rows:
        det = _j(r["details"])
        if r["event_type"].endswith("capability.invoked"):
            invoked[(det.get("uapfsessionid"), det.get("uapfstepid"))] = (det.get("data") or {})
    repos: dict = {}
    soli = []
    used_dec = set()
    for r in rows:
        et, det = r["event_type"], _j(r["details"])
        data = det.get("data") or {}
        laiks = r["created_at"].isoformat()
        sess, step, pkg = det.get("uapfsessionid"), det.get("uapfstepid"), det.get("uapfpackageid")
        proc = PROCESI.get(pkg, pkg or "DVS")
        if et == "DocumentReceived":
            soli.append({"laiks": laiks, "process": "DVS", "virsraksts": "Dokuments saņemts",
                         "teksts": [f"Dokuments saņemts pa kanālu {det.get('kanals') or '—'} ({det.get('datnes') or 0} datne)."], "atsauces": []})
        elif et.endswith("step.entered") and data.get("nodeType") == "businessRuleTask":
            ds = [d for d in by_dec.get((sess, step), []) if id(d) not in used_dec]
            if ds:
                used_dec.add(id(ds[0]))
                s = _decision_step(ds[0], await _repo(pkg, repos))
                s.update({"laiks": laiks, "process": proc, "solis": step, "virsraksts": data.get("nodeName") or s["virsraksts"]})
                soli.append(s)
        elif et.endswith("step.entered") and data.get("nodeType") == "serviceTask":
            inv = invoked.get((sess, step)) or {}
            cap = inv.get("capability") or ""
            tr = by_tr.get((sess, step))
            if tr:
                t = tr.pop(0)
                txt, refs = _ai_step(t.get("capability") or cap, t, inv.get("output") or {})
                soli.append({"laiks": laiks, "process": proc, "solis": step, "virsraksts": data.get("nodeName"),
                             "teksts": txt, "atsauces": refs, "veids": "mi"})
            else:
                soli.append({"laiks": laiks, "process": proc, "solis": step, "virsraksts": data.get("nodeName"),
                             "teksts": [_service_text(cap, data.get("nodeName") or step, inv.get("output") or {})], "atsauces": []})
        elif et == "ProcessGaida":
            soli.append({"laiks": laiks, "process": "Reģistrācija", "virsraksts": "Reģistrācija gaida virzības rezultātu",
                         "teksts": ["Reģistrācijas noteikumi pēc ienākošā dokumenta tipa nenoteica dokumenta veidu un lietu, "
                                    "tāpēc reģistrācija gaida, kamēr iesnieguma virzības process noteiks iesnieguma veidu."],
                         "atsauces": []})
        elif et == "DokumentsRegistrets":
            soli.append({"laiks": laiks, "process": "Reģistrācija", "virsraksts": "Dokuments reģistrēts",
                         "teksts": [f"Reģistrācijas numurs {det.get('registration_number')}, identifikators {det.get('doc_uid')}."], "atsauces": []})
        elif et == "LietaPieskirta":
            soli.append({"laiks": laiks, "process": "Reģistrācija", "virsraksts": "Dokuments ievietots lietā",
                         "teksts": [f"Lieta {det.get('indekss')} ({det.get('gads')})."], "atsauces": []})
        elif et == "uapf.review.requested":
            soli.append({"laiks": laiks, "process": "Iesnieguma virzība", "virsraksts": "Nodots darbiniekam",
                         "teksts": [f"Priekšlikums nodots lomai «{det.get('role')}» struktūrvienībā {det.get('unitId')}; "
                                    f"darbinieks to apstiprina vai labo. Līdz tam neviens priekšlikums nav galīgs."], "atsauces": []})
    res = meta.get("uapf_result") or {}
    kopsavilkums = []
    route = next((d for d in decisions if d.get("lemums") == "RouteToDepartment"), None)
    if route:
        used = [i for i in route.get("ievades") or [] if i.get("izmantots")]
        kopsavilkums.append(
            f"Nodaļu ({_v((route.get('rezultats') or {}).get('department'))}) noteica tabula «{route.get('nosaukums')}», noteikums "
            f"{', '.join(route.get('noteikums') or [])}" + (", jo " + "; ".join(f"{i['nosaukums']} ir {_v(i['vertiba'])}" for i in used) if used else "") + ".")
    if res.get("kods"):
        kopsavilkums.append(f"Tēmu kodus ({res.get('visiKodi') or res.get('kods')}) ieteica valodas modelis — "
                            f"pamatojums un citāti ir solī «Tēmas klasifikācija pēc klasifikatora un precedentiem».")
    if res.get("iesniegumaVeids"):
        kopsavilkums.append(f"Iesnieguma veidu {res.get('iesniegumaVeids')} modelis izvēlējās tieši — šis lēmums vēl nav lēmumu tabulā.")
    et = atkludosana.benchmark(meta)
    if et:
        bad = [r["lauks"] for r in et["rindas"] if r["sakrit"] is False]
        kopsavilkums.append(f"Salīdzinājumā ar biroja atbildi (nr. {et['biroja_nr']}) nesakrīt: {', '.join(bad) or 'nekas'}.")
    soli.sort(key=lambda s: s["laiks"])
    return {"kopsavilkums": kopsavilkums, "soli": soli}
