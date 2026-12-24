// Atbildes projekts: vēstule(s) iesniedzējam (un S3 — pavadvēstule iestādei), sagatavota pēc virzības
// priekšlikuma un juridiskās analīzes. Tiesiskais pamats — tikai CorpusX pārbaudītas vienības.
import { useCallback, useEffect, useState } from "react";
import { Citation } from "./JuridiskaAnalizeTab.jsx";

const SCEN = [["S1", "S1 · Pārbaudes lietas ierosināšana"], ["S2", "S2 · Pieņemts izskatīšanai"],
  ["S3", "S3 · Pārsūtīšana citai iestādei"], ["S4", "S4 · Atteikums ierosināt pārbaudes lietu"]];
const OUTCOME_LV = {
  "uzsakt-parbaudi": "uzsākt pārbaudes lietu", "virzit-izskatisanai": "virzīt izskatīšanai",
  "parsutit-citai-iestadei": "pārsūtīt citai iestādei", "atteikt": "atteikt", "manuala-izvertesana": "manuāla izvērtēšana",
};
const fmt = (d) => d ? new Date(d).toLocaleString("lv-LV", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";

function Letter({ ap, L }) {
  const u = ap.uzIesniegumu || {};
  return (<div className="bg-white shadow-sm border mx-auto max-w-[210mm] px-[18mm] py-[14mm] text-[15px] leading-relaxed font-serif text-ink-900">
    <div className="text-center border-b pb-2 mb-4">
      <div className="font-bold tracking-wide">{(ap.iestade || "Iestāde").toUpperCase()}</div>
      <div className="text-[11px] text-red-700">{ap.veidlapa}</div>
    </div>
    <div className="text-right text-[11px] font-bold text-red-700">PROJEKTS</div>
    <div>Rīgā</div>
    <div className="mb-4">{ap.datums}  Nr. [piešķir, reģistrējot]</div>
    <div className="text-right font-bold">{L.adresats}</div>
    <div className="text-right mb-4">{L.adrese}</div>
    <div className="italic mb-4">Uz {u.datums} iesniegumu (reģ. Nr. {u.nr})</div>
    <div className="font-bold mb-3">{L.virsraksts}</div>
    {(L.rindkopas || []).map((p, i) => <p key={i} className="text-justify indent-10 mb-2">{p}</p>)}
    <div className="mt-8 flex justify-between"><span>[Amats]</span><span>[Vārds Uzvārds]</span></div>
    <div className="text-center text-[11px] mt-6">DOKUMENTS IR PARAKSTĪTS AR DROŠU ELEKTRONISKO PARAKSTU UN SATUR LAIKA ZĪMOGU</div>
    <div className="text-[12px] text-ink-500 mt-4">[Izpildītāja vārds, uzvārds, tālrunis, e-pasts]</div>
  </div>);
}

export default function AtbildesProjektsTab({ docId, api, notify, token }) {
  const [ap, setAp] = useState(undefined);
  const [out, setOut] = useState(null);
  const [sc, setSc] = useState("");
  const [idx, setIdx] = useState(0);
  const load = useCallback(() => api(`/documents/${docId}/atbildes-projekts`).then((r) => { setAp(r.projekts || null); setOut(r.izejosais || (r.atbilde?.documentId ? r.atbilde : null)); }).catch(() => setAp(null)), [docId]);
  const [approving, setApproving] = useState(false);
  const approve = async () => {
    setApproving(true);
    try { await api(`/documents/${docId}/atbildes-projekts/apstiprinat`, { method: "POST" });
      notify?.("Projekts apstiprināts — tiek veidots izejošais dokuments (saskaņošana → paraksts → nosūtīšana)");
      setTimeout(load, 4000); setTimeout(load, 12000); }
    catch (e) { notify?.(e.message, "error"); } finally { setApproving(false); }
  };
  useEffect(() => { load(); }, [load]);
  const running = ap?.stavoklis === "notiek";
  useEffect(() => { if (!running) return; const t = setInterval(load, 6000); return () => clearInterval(t); }, [running, load]);
  const run = async () => {
    try { await api(`/documents/${docId}/atbildes-projekts`, { method: "POST", body: JSON.stringify({ scenarijs: sc || null }) });
      notify?.("Atbildes projekts tiek gatavots (~1 min)"); setAp({ stavoklis: "notiek" }); setIdx(0); }
    catch (e) { notify?.(e.message, "error"); }
  };
  const download = async (i) => {
    try {
      const r = await fetch(`/api/documents/${docId}/atbildes-projekts/${i}.docx`, { headers: { Authorization: `Bearer ${token}` } });
      if (!r.ok) throw new Error(`Lejupielāde neizdevās (${r.status})`);
      const name = decodeURIComponent((r.headers.get("content-disposition") || "").split("''")[1] || `atbildes-projekts-${i + 1}.docx`);
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a"); a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url);
    } catch (e) { notify?.(e.message, "error"); }
  };
  if (ap === undefined) return <p className="p-4 text-sm text-ink-400">Ielādē…</p>;
  const letters = ap?.vestules || [];
  const cits = Object.fromEntries((ap?.atsauces || []).map((c) => [c.id, c]));
  return (<div className="p-4 space-y-4">
    <div className="flex items-start justify-between gap-4 flex-wrap">
      <div className="max-w-3xl">
        <h3 className="text-lg font-semibold">Atbildes projekts</h3>
        <p className="text-sm text-ink-500">Sagatavots pēc virzības priekšlikuma un juridiskās analīzes, pirms virzība apstiprināta. Pastāvīgais teksts — no scenārija veidnes; mainīgās daļas raksta valodas modelis tikai no analīzes (bez iesnieguma teksta); tiesiskais pamats — tikai CorpusX pārbaudītas vienības. Projekts netiek nosūtīts.</p>
      </div>
      <div className="flex gap-2 items-center shrink-0">
        <select value={sc} onChange={(e) => setSc(e.target.value)} className="text-sm px-2 py-1.5 border rounded-md">
          <option value="">Scenārijs pēc virzības</option>
          {(ap?.scenariji || SCEN).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <button disabled={running} onClick={run} className="text-sm px-3 py-1.5 border border-emerald-600 text-emerald-700 rounded-md disabled:opacity-40">
          {ap?.stavoklis === "gatavs" || ap?.stavoklis === "kluda" ? "↻ Sagatavot no jauna" : "Sagatavot projektu"}</button>
      </div>
    </div>

    {!ap && <p className="text-sm text-ink-500">Projekts vēl nav sagatavots. Tas tiek sagatavots automātiski uzreiz pēc juridiskās analīzes.</p>}
    {running && <div className="p-3 bg-amber-50 border border-amber-200 rounded-md text-sm">Gatavo atbildes projektu…</div>}
    {ap?.stavoklis === "kluda" && <div className="p-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">Neizdevās: {ap.kluda}</div>}
    {ap?.stavoklis === "nav-vajadzigs" && <div className="p-3 bg-sky-50 border border-sky-200 rounded-md text-sm text-sky-900">Atbildes vēstule nav vajadzīga: {ap.pamatojums} Ja tomēr vajag, izvēlieties scenāriju un sagatavojiet projektu.</div>}

    {ap?.stavoklis === "gatavs" && <>
      <div className="flex items-center justify-between gap-3 flex-wrap p-3 rounded-md border bg-white">
        {out ? <span className="text-sm">✓ Apstiprināts. Izejošais dokuments: <a href={`/documents/${out.doc_uid || String(out.registration_number || out.documentId || out.id).replace(/\//g, "-")}`} className="text-brand-700 font-medium hover:underline">{out.registration_number || out.registrationNumber || `#${out.documentId || out.id}`}</a>{out.status ? ` · ${out.status}` : ""} — tālāk saskaņošana, paraksts un nosūtīšana.</span>
          : <span className="text-sm text-ink-600">Pārskatiet projektu. Apstiprinot tiek izveidots izejošais dokuments ar Word vēstuli(-ēm) un sākas saskaņošana → paraksts → nosūtīšana.</span>}
        {!out && <button disabled={approving} onClick={approve} className="text-sm px-3 py-1.5 rounded-md bg-emerald-600 text-white disabled:opacity-40">✓ Apstiprināt projektu</button>}
      </div>
      <div className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
        <span><span className="text-ink-500">Scenārijs:</span> <b>{ap.scenarijs}</b> · {ap.scenarijaNosaukums}</span>
        <span><span className="text-ink-500">Virzības priekšlikums:</span> {OUTCOME_LV[ap.virziba] || ap.virziba || "—"}</span>
        <span><span className="text-ink-500">Analīzes ieteikums:</span> {OUTCOME_LV[ap.analizesIznakums] || ap.analizesIznakums || "—"}</span>
      </div>
      <div className="flex gap-1 border-b">
        {letters.map((L, i) => <button key={i} onClick={() => setIdx(i)}
          className={`px-3 py-2 text-sm border-b-2 -mb-px ${idx === i ? "border-emerald-600 text-emerald-700 font-medium" : "border-transparent text-ink-500"}`}>{L.nosaukums}</button>)}
        <div className="flex-1" />
        {letters[idx] && <button onClick={() => download(idx)} className="text-sm px-3 py-1.5 mb-1 rounded-md bg-blue-600 text-white hover:bg-blue-700">⬇ Lejupielādēt Word (.docx)</button>}
      </div>
      <div className="bg-ink-50 p-4 rounded-md">{letters[idx] && <Letter ap={ap} L={letters[idx]} />}</div>
      {(ap["nepārbaudītiPieminējumi"] || []).length > 0 && <div className="p-3 bg-amber-50 border border-amber-200 rounded-md text-sm text-amber-900">
        <b>Pārbaudiet pirms parakstīšanas:</b> tekstā pieminētas normas, kuras CorpusX šim projektam nav pārbaudītas: {ap["nepārbaudītiPieminējumi"].join("; ")}.</div>}
      <section>
        <h4 className="font-semibold text-sm mb-1">Tiesiskais pamats (pārbaudīts CorpusX)</h4>
        <ul className="space-y-1.5 max-w-4xl">{(ap.pamats || []).map((id) => <Citation key={id} c={{ id }} cit={cits[id]} />)}</ul>
      </section>
      <p className="text-xs text-ink-500">Sagatavots {fmt(ap.pabeigts)} · modelis {ap.modelis}</p>
    </>}
  </div>);
}
