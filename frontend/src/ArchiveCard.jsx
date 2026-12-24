// Arhivēšana dokumenta kartītē: lieta (nomenklatūras ieraksta perioda eksemplārs), mantotā glabāšana,
// dokuments lietā (arhīva ID, vieta, datnes, gatavība) un piešķiršanas notikums.
import { useEffect, useState } from "react";

const STATUSI = [["Visparpieejama", "Vispārpieejama"], ["IerobezotasPieejamibas", "Ierobežotas pieejamības"], ["DienestaVajadzibam", "Dienesta vajadzībām"]];
const INFO = { Visparpieejama: "vispārpieejama", IerobezotasPieejamibas: "ierobežotas pieejamības", DienestaVajadzibam: "dienesta vajadzībām" };
const RICIBA = { Saglabat: "saglabā", KonvertetPDFA: "slēdzot lietu → PDF/A", Noraidit: "neder" };
const NES = { E: "elektronisks", P: "papīrs", H: "hibrīds", C: "cits" };
const SAK = { NoLietasSlegsanas: "no lietas slēgšanas", NoDokumentaDatuma: "no dokumenta datuma", NoJautajumaIzbeigsanas: "no jautājuma izbeigšanas" };
const PEC = { NodotArhivam: "nodot LNA", Iznicinat: "iznīcināt", Parskatit: "pārskatīt ekspertu komisijā" };
const SHEMA = { Apstiprinats: "apstiprināta", Projekts: "projekts", IzskatitsEK: "izskatīta EK", IesniegtsLNA: "iesniegta LNA",
  SaskanotsLNA: "saskaņota ar LNA", NoraiditsLNA: "LNA noraidīta", NavJasaskano: "nav jāsaskaņo", Aizstata: "aizstāta" };
const LIETA = { Atverta: "atvērta", Slegta: "slēgta", Izverteta: "izvērtēta", GlabaIestade: "glabā iestādē", Nodota: "nodota LNA", Iznicinata: "iznīcināta" };
const dt = (x) => (x ? new Date(x).toLocaleDateString("lv-LV") : "—");

export async function call(path, opts = {}) {
  const token = localStorage.getItem("opendms_token") || "";
  const r = await fetch("/api" + path, { ...opts, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : `HTTP ${r.status}`);
  return d;
}

// Lietas izvēle jauna dokumenta formā: atvērtās šā gada lietas; obligāta, ja P2 ieslēgts.
export function CasePicker({ value, onChange }) {
  const [cases, setCases] = useState([]); const [required, setRequired] = useState(false);
  useEffect(() => { (async () => {
    try { const s = await call("/archive/settings"); setRequired(!!s.enforce_registration_minimum); } catch { /* nav tiesību vai nav iestatīts */ }
    try { setCases((await call(`/archive/cases?gads=${new Date().getFullYear()}&statuss=Atverta`)).filter((c) => c.scheme_entry_id)); } catch { setCases([]); }
  })(); }, []);
  if (!cases.length && !required) return null;
  return (<div>
    <select value={value || ""} onChange={(e) => onChange(e.target.value ? parseInt(e.target.value) : null)} className="w-full text-sm px-3 py-2 border rounded">
      <option value="">{required ? "— lieta (obligāta) —" : "— lieta (var izvēlēties vēlāk) —"}</option>
      {cases.map((c) => <option key={c.id} value={c.id}>{c.case_index} {c.case_name}</option>)}</select>
  </div>);
}

// Reģistrācijas procesa uzdevums KlasificetManuali: lēmumu tabula lietu nenoteica — lietvedis izvēlas
// nomenklatūras lietu un dokumenta veidu; process turpinās (MK 282 21., 31. p.). Nekas netiek piešķirts pēc noklusējuma.
export function ClassifyCard({ doc, notify, onDone }) {
  const [o, setO] = useState(null); const [idx, setIdx] = useState(""); const [veids, setVeids] = useState(""); const [busy, setBusy] = useState(false);
  const load = async () => { try { setO(await call(`/archive/documents/${doc.id}/classification`)); } catch { setO(null); } };
  useEffect(() => { if (doc?.id) load(); }, [doc?.id]);
  if (!o?.uzdevums) return null;
  const u = o.uzdevums;
  if (u.status === "klasificets") return null;
  if (u.status === "kluda") return (<div className="border border-red-200 bg-red-50 rounded-lg p-3 text-sm text-red-800">
    Klasificēšana neizdevās: {u.kluda}</div>);
  const send = async () => {
    setBusy(true);
    try {
      const r = await call(`/archive/documents/${doc.id}/classification`, { method: "POST",
        body: JSON.stringify({ lietas_indekss: idx, dokumenta_veids: veids }) });
      notify(`Klasificēts: lieta ${idx}; process ${r.process?.stavoklis || r.process?.state || "turpināts"}`);
      await load(); onDone && onDone();
    } catch (e) { notify(e.message, "error"); } finally { setBusy(false); }
  };
  const ent = (o.lietas || []).find((e) => e.idx === idx);
  return (<div className="border border-sky-200 bg-sky-50 rounded-lg p-3 space-y-2">
    <div className="text-sm font-medium text-sky-900">Jāklasificē: nomenklatūras lieta un dokumenta veids</div>
    <div className="text-xs text-sky-900">Reģistrācijas noteikumi šim dokumentam lietu nenosaka, tāpēc lieta netiek piešķirta automātiski.
      Izvēlieties lietu, kurai dokuments pēc satura atbilst (MK 282 21. p.); reģistrācija turpināsies ar šo lietu.</div>
    {!o.shema ? <div className="text-sm text-amber-800">{o.gads}. gadam nav apstiprinātas lietu klasifikācijas shēmas.</div> : <>
      <div className="text-xs text-gray-600">Nomenklatūra: {o.shema.nosaukums}, v{o.shema.versija}</div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
        <select value={idx} onChange={(e) => setIdx(e.target.value)} className="text-sm px-2 py-1.5 border rounded bg-white">
          <option value="">— nomenklatūras lieta —</option>
          {o.lietas.map((e) => <option key={e.idx} value={e.idx}>{e.idx} {e.name}</option>)}</select>
        <select value={veids} onChange={(e) => setVeids(e.target.value)} className="text-sm px-2 py-1.5 border rounded bg-white">
          <option value="">— dokumenta veids —</option>
          {o.veidi.map((t) => <option key={t.kods} value={t.kods}>{t.nosaukums} ({t.kods})</option>)}</select>
      </div>
      {o.veiduKluda && <div className="text-xs text-red-700">Dokumentu veidu klasifikators nav pieejams: {o.veiduKluda}</div>}
      {ent && <div className="text-xs text-gray-600">Glabāšana: {ent.retention_kind === "Pastavigi" ? "pastāvīgi" : `${ent.retention_years} g.`}
        {ent.disposition === "NodotArhivam" ? " → nodot LNA" : ent.disposition === "Iznicinat" ? " → iznīcināt" : ""}</div>}
      <button disabled={!idx || !veids || busy} onClick={send} className="text-sm px-3 py-1.5 bg-sky-700 text-white rounded disabled:opacity-40">
        {busy ? "Turpina reģistrāciju…" : "Klasificēt un turpināt reģistrāciju"}</button>
    </>}
  </div>);
}

const Row = ({ l, children }) => (<div className="flex gap-3 py-1 border-b border-gray-100 last:border-0">
  <div className="w-48 shrink-0 text-xs text-gray-500 pt-0.5">{l}</div><div className="min-w-0 text-sm">{children}</div></div>);
const Section = ({ t, children }) => (<div className="bg-white border rounded-lg p-3">
  <div className="text-xs font-semibold uppercase tracking-wide text-gray-500 mb-1">{t}</div>{children}</div>);

export default function ArchiveCard({ doc, notify }) {
  const [r, setR] = useState(null);
  const [caseId, setCaseId] = useState(""); const [status, setStatus] = useState(""); const [basis, setBasis] = useState("");
  const load = async () => { try { setR(await call(`/archive/documents/${doc.id}/readiness`)); } catch { setR(null); } };
  useEffect(() => { if (doc?.id) load(); }, [doc?.id]);
  if (!r) return null;
  const prepare = async () => {
    try {
      const out = await call(`/archive/documents/${doc.id}/prepare`, { method: "POST", body: JSON.stringify({
        case_id: caseId ? parseInt(caseId) : null, info_status: status || null, access_basis: basis || null }) });
      notify(out.gatavs ? "Dokuments sagatavots arhivēšanai" : `Vēl trūkst: ${out.trukumi.join("; ")}`, out.gatavs ? undefined : "error");
      load();
    } catch (e) { notify(e.message, "error"); }
  };
  const L = r.lietaPilna; const g = L?.glabasana || {}; const e = L?.ieraksts;
  const needCase = !r.lieta || r.lieta.statuss !== "Atverta";
  const needStatus = !r.parbaude.irStatuss || (r.parbaude.statuss !== "Visparpieejama" && !r.parbaude.irPamatojums);
  return (<div className="space-y-3">
    <ClassifyCard doc={doc} notify={notify} onDone={load} />
    <div className={`flex items-center justify-between rounded-lg px-3 py-2 text-sm border ${r.gatavs ? "bg-emerald-50 border-emerald-200 text-emerald-900" : "bg-amber-50 border-amber-200 text-amber-900"}`}>
      <span className="font-medium">{r.gatavs ? "✓ Gatavs arhivēšanai" : `Nav gatavs arhivēšanai — ${r.trukumi.length} ${r.trukumi.length === 1 ? "trūkums" : "trūkumi"}`}</span>
      {L && <span className="text-xs">lieta {L.indekss}/{L.gads}</span>}
    </div>

    {L ? <>
      <Section t="Lieta">
        <Row l="Lieta"><span className="font-mono">{L.indekss}</span> {L.nosaukums}</Row>
        <Row l="Lietas identifikators"><span className="font-mono text-xs break-all">{L.lietasId}</span></Row>
        <Row l="Periods">{L.gads}. gads{e?.ilgstosa ? " · ilgstoša lieta" : ""}</Row>
        <Row l="Stāvoklis">{LIETA[L.statuss] || L.statuss}{L.slegta ? `, slēgta ${dt(L.slegta)}` : ""}</Row>
        <Row l="Nomenklatūra">{L.nomenklatura
          ? <>{L.nomenklatura.nosaukums}, v{L.nomenklatura.versija} — {SHEMA[L.nomenklatura.statuss] || L.nomenklatura.statuss}</>
          : <span className="text-amber-700">nav sasaistīta ar nomenklatūras ierakstu</span>}</Row>
        <Row l="Izveidota">{dt(L.atverta)}{L.arPirmoDokumentu ? " — kopā ar šo dokumentu"
          : L.pirmaisDokuments ? ` · pirmais dokuments lietā ${L.pirmaisDokuments.registracijasNr || "#" + L.pirmaisDokuments.id} (${dt(L.pirmaisDokuments.datums)})` : ""}</Row>
        <Row l="Atbildīgā struktūrvienība">{e?.atbildigais || <span className="text-gray-400">nomenklatūrā nav norādīta</span>}</Row>
        <Row l="Nesējs">{NES[e?.nesejs] || "—"}</Row>
      </Section>

      <Section t="Glabāšana — mantota no lietas">
        <Row l="Termiņš">{g.veids === "Pastavigi" ? "pastāvīgi" : g.gadi ? `${g.gadi} gadi ${SAK[g.sakums] || ""}` : "—"}
          {e?.terminaPamats && <span className="text-xs text-gray-500"> · {e.terminaPamats}</span>}</Row>
        <Row l="Pēc termiņa">{PEC[g.pecTermina] || "—"}</Row>
        <Row l="Termiņa beigas">{g.veids === "Pastavigi" ? "—" : g.beigas ? dt(g.beigas) : "aprēķina, kad lieta slēgta"}</Row>
        <Row l="Pieejamība">{INFO[r.parbaude.statuss] || <span className="text-amber-700">nav noteikta</span>}
          {e?.pieejamibasPamats && r.parbaude.statuss && r.parbaude.statuss !== "Visparpieejama" && <span className="text-xs text-gray-500"> · {e.pieejamibasPamats}</span>}</Row>
      </Section>

      <Section t="Dokuments lietā">
        <Row l="Arhīva ID">{r.arhivaId ? <span className="font-mono text-xs break-all">{r.arhivaId}</span> : <span className="text-amber-700">nav piešķirts</span>}</Row>
        <Row l="Vieta lietā">{L.vietaLieta}. no {L.dokumentuSkaits}</Row>
        <Row l="Datnes">{r.datnes.length ? r.datnes.map((f) => <div key={f.datne}>
          <span className={f.derigs ? "text-emerald-700" : "text-red-700"}>{f.derigs ? "✓" : "✗"}</span> {f.datne}
          <span className="text-xs text-gray-500"> — {RICIBA[f.riciba] || f.riciba}</span></div>) : <span className="text-gray-400">nav datņu</span>}</Row>
        <Row l="Gatavība arhivēšanai">{r.gatavs
          ? <span className="text-emerald-700">✓ reģistrācijas minimums izpildīts{r.sagatavotsUz ? ` · ${dt(r.sagatavotsUz)}` : ""}</span>
          : <ul className="list-disc ml-4 text-amber-900">{r.trukumi.map((t) => <li key={t}>{t}</li>)}</ul>}</Row>
      </Section>

      <Section t="Notikumi">
        {L.pieskirta
          ? <Row l={dt(L.pieskirta.kad)}><span className="font-mono text-xs">LietaPieskirta</span> — {L.indekss}/{L.gads}
              {L.pieskirta.detalas?.atjaunots && <span className="text-xs text-gray-500"> · dokuments lietā kopš reģistrācijas, notikums ierakstīts atjaunojot</span>}</Row>
          : <div className="text-sm text-amber-700">LietaPieskirta nav ierakstīts</div>}
        {r.sagatavotsUz && <Row l={dt(r.sagatavotsUz)}><span className="font-mono text-xs">SagatavotsArhivesanai</span> — piešķirts arhīva ID</Row>}
      </Section>
    </> : <Section t="Lieta"><div className="text-sm text-amber-800">Dokuments nav ievietots lietā.</div></Section>}

    {!r.gatavs && <Section t="Papildināt">
      <div className="space-y-2">
        {false && needCase && <select value={caseId} onChange={(ev) => setCaseId(ev.target.value)} className="w-full text-sm px-2 py-1.5 border rounded bg-white">
          <option value="">— lieta {r.lietuIeteikums?.gads} —</option>
          {(r.lietuIeteikums?.iespejas || []).map((c) => <option key={c.id} value={c.id}>{c.case_index} {c.case_name}{c.id === r.lietuIeteikums.ieteikta ? " (ieteikta)" : ""}</option>)}</select>}
        {needStatus && <div className="flex gap-2">
          <select value={status} onChange={(ev) => setStatus(ev.target.value)} className="text-sm px-2 py-1.5 border rounded bg-white">
            <option value="">— informācijas statuss —</option>{STATUSI.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
          {status && status !== "Visparpieejama" && <input value={basis} onChange={(ev) => setBasis(ev.target.value)} placeholder="Tiesiskais pamatojums" className="flex-1 text-sm px-2 py-1.5 border rounded" />}
        </div>}
        <button onClick={prepare} className="text-sm px-3 py-1.5 bg-emerald-600 text-white rounded">Pārbaudīt un sagatavot arhivēšanai</button>
      </div>
    </Section>}
  </div>);
}
