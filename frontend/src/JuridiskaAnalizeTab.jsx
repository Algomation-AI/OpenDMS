// Juridiskā analīze: CorpusX normas un prakse katram iesnieguma juridiskajam jautājumam.
// Katra atsauce ir pārbaudīta — teksts iegūts no CorpusX vēlreiz, ar SHA-256, akta versiju un datu kopu.
import { useCallback, useEffect, useState } from "react";

const OUTCOME_LV = {
  "uzsakt-parbaudi": "uzsākt pārbaudes lietu", "virzit-izskatisanai": "virzīt izskatīšanai",
  "parsutit-citai-iestadei": "pārsūtīt citai iestādei", "atteikt": "atteikt", "manuala-izvertesana": "manuāla izvērtēšana",
};
const fmt = (d) => d ? new Date(d).toLocaleString("lv-LV", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
const fmtDay = (d) => d ? new Date(d).toLocaleDateString("lv-LV", { day: "2-digit", month: "2-digit", year: "numeric" }) : "—";

export function Citation({ c, cit }) {
  const [open, setOpen] = useState(false);
  if (!cit) return null;
  return (<li className="border rounded-md bg-white">
    <button onClick={() => setOpen(!open)} className="w-full text-left px-3 py-2 flex items-start gap-2">
      <span className="text-emerald-700 mt-0.5" title="Pārbaudīts CorpusX">✓</span>
      <span className="flex-1">
        <span className="font-medium text-ink-900">{cit.akts}{cit.vieta ? `, ${cit.vieta}` : ""}</span>
        {c.kapec && <span className="block text-sm text-ink-600">{c.kapec}</span>}
      </span>
      <span className="text-xs text-ink-400 shrink-0">{open ? "▲" : "▼"}</span>
    </button>
    {open && <div className="px-3 pb-3 text-sm space-y-2">
      <blockquote className="border-l-4 border-emerald-200 pl-3 text-ink-800 whitespace-pre-wrap">{cit.teksts}</blockquote>
      <dl className="grid grid-cols-[max-content_1fr] gap-x-3 gap-y-0.5 text-xs text-ink-500">
        <dt>Vienība</dt><dd><code>{cit.atsauce}</code></dd>
        {cit.virsraksts && <><dt>Nodaļa / pants</dt><dd>{cit.virsraksts}</dd></>}
        <dt>Akta redakcija</dt><dd>{cit.aktaVersija ? `${fmtDay(cit.aktaVersija)} (${cit.tekstaPamats || "redakcija"})` : "—"}{cit.statuss && cit.statuss !== "in_force" ? ` · ${cit.statuss}` : ""}</dd>
        <dt>Teksta SHA-256</dt><dd className="font-mono break-all">{cit.tekstaSha256}</dd>
        <dt>CorpusX datu kopa</dt><dd><code>{cit.datuKopa}</code> · atjaunota {fmt(cit.datuKopaAtjaunota)} · pārbaudīts {fmt(cit.iegutsLaiks)}</dd>
        {cit.avots && <><dt>Oficiālais avots</dt><dd><a href={cit.avots} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{cit.avots}</a></dd></>}
      </dl>
      <a href={cit.parluks} target="_blank" rel="noreferrer" className="inline-block text-sm px-3 py-1 rounded-md bg-blue-600 text-white hover:bg-blue-700">Atvērt CorpusX pārlūkā ↗</a>
    </div>}
  </li>);
}

export default function JuridiskaAnalizeTab({ docId, api, routing, notify }) {
  const [a, setA] = useState(undefined);
  const load = useCallback(() => api(`/documents/${docId}/juridiska-analize`).then((r) => setA(r.analize || null)).catch(() => setA(null)), [docId]);
  useEffect(() => { load(); }, [load]);
  const running = a?.stavoklis === "notiek";
  useEffect(() => { if (!running) return; const t = setInterval(load, 8000); return () => clearInterval(t); }, [running, load]);
  const run = async () => {
    try { await api(`/documents/${docId}/juridiska-analize`, { method: "POST" }); notify?.("Analīze sākta — aptuveni 1–3 min"); setA({ stavoklis: "notiek" }); }
    catch (e) { notify?.(e.message, "error"); }
  };
  if (a === undefined) return <p className="p-4 text-sm text-ink-400">Ielādē…</p>;
  const cits = Object.fromEntries((a?.atsauces || []).map((c) => [c.id, c]));
  const proposed = routing?.outcome;
  const label = a?.nosaukums || window.OPENDMS_ANALYSIS_LABEL || "Juridiskā analīze";
  const legal = label === "Juridiskā analīze";
  return (<div className="p-4 space-y-5 max-w-5xl">
    <div className="flex items-start justify-between gap-4">
      <div>
        <h3 className="text-lg font-semibold">{label}</h3>
        <p className="text-sm text-ink-500">{legal
          ? "Normas un prakse no CorpusX. Visas atsauces pārbaudītas: teksts iegūts no CorpusX vēlreiz un saglabāts ar SHA-256 un akta redakciju. Tas ir ieteikums juristam, nevis lēmums."
          : "Dokumenta būtība, jautājumi un piemērojamās normas no CorpusX pēc iestādes procesa paketes. Visas atsauces pārbaudītas: teksts iegūts no CorpusX vēlreiz un saglabāts ar SHA-256 un akta redakciju. Tas ir ieteikums darbiniekam, nevis lēmums."}</p>
      </div>
      <button disabled={running} onClick={run} className="shrink-0 text-sm px-3 py-1.5 border border-emerald-600 text-emerald-700 rounded-md disabled:opacity-40">
        {a?.stavoklis === "gatavs" || a?.stavoklis === "kluda" ? "↻ Sagatavot no jauna" : "Sagatavot analīzi"}</button>
    </div>

    {!a && <p className="text-sm text-ink-500">Analīze vēl nav sagatavota. Tā tiek sagatavota automātiski, kad virzība ir izvirzījusi priekšlikumu.</p>}
    {running && <div className="p-3 bg-amber-50 border border-amber-200 rounded-md text-sm">Notiek analīze (sākta {fmt(a.sakts)}): {legal ? "juridisko jautājumu" : "dokumenta jautājumu"} noteikšana, CorpusX meklēšana, atsauču pārbaude…</div>}
    {a?.stavoklis === "kluda" && <div className="p-3 bg-red-50 border border-red-200 rounded-md text-sm text-red-700">Analīze neizdevās: {a.kluda}</div>}

    {a?.stavoklis === "gatavs" && <>
      <section className="grid md:grid-cols-[2fr_1fr] gap-4">
        <div className="bg-white border rounded-lg p-4">
          <div className="text-xs text-ink-500 mb-1">{legal ? "Iesnieguma būtība" : "Dokumenta būtība"}</div>
          <p className="text-sm text-ink-800">{a.butiba}</p>
          {a.iestade && <p className="text-xs text-ink-500 mt-2">Iestāde: {a.iestade}</p>}
          <div className="text-xs text-ink-500 mt-3 mb-1">Kopsavilkums</div>
          <p className="text-sm text-ink-800">{a.kopsavilkums}</p>
        </div>
        <div className="bg-white border rounded-lg p-4">
          <div className="text-xs text-ink-500 mb-1">Ieteicamais iznākums</div>
          <div className="text-base font-semibold">{(a.iznakumuNosaukumi || {})[a.ieteicamaisIznakums] || OUTCOME_LV[a.ieteicamaisIznakums] || a.ieteicamaisIznakums || "—"}</div>
          {proposed && <div className={`text-xs mt-1 ${proposed === a.ieteicamaisIznakums ? "text-emerald-700" : "text-amber-700"}`}>
            {proposed === a.ieteicamaisIznakums ? "✓ sakrīt ar virzības priekšlikumu" : `≠ virzība ieteica: ${OUTCOME_LV[proposed] || proposed}`}</div>}
          {a["parliecība"] && <div className="text-xs text-ink-500 mt-1">Pārliecība: {{ augsta: "augsta", videja: "vidēja", zema: "zema" }[a["parliecība"]] || a["parliecība"]}</div>}
          {a.kompetentaIestade && <div className="text-xs text-ink-500 mt-1">Kompetentā iestāde: {a.kompetentaIestade}</div>}
          {a.iznakumaPamatojums && <p className="text-sm text-ink-600 mt-2">{a.iznakumaPamatojums}</p>}
        </div>
      </section>

      {(a.jautajumi || []).map((q, i) => (<section key={i} className="bg-ink-50/50 border rounded-lg p-4">
        <h4 className="font-semibold text-ink-900">{i + 1}. {q.jautajums}</h4>
        {q.vertejums && <p className="text-sm text-ink-800 mt-1">{q.vertejums}</p>}
        {(q.normas || []).length > 0 && <><div className="text-xs text-ink-500 mt-3 mb-1">Piemērojamās normas</div>
          <ul className="space-y-1.5">{q.normas.map((c) => <Citation key={c.id} c={c} cit={cits[c.id]} />)}</ul></>}
        {(q.prakse || []).length > 0 && <><div className="text-xs text-ink-500 mt-3 mb-1">Prakse (Tiesībsargs, tiesas)</div>
          <ul className="space-y-1.5">{q.prakse.map((c) => <Citation key={c.id} c={c} cit={cits[c.id]} />)}</ul></>}
        {!(q.normas || []).length && !(q.prakse || []).length && <p className="text-sm text-amber-700 mt-2">Pārbaudītu atsauču šim jautājumam nav.</p>}
        {q.trukst && <p className="text-sm text-ink-600 mt-2"><b>Jānoskaidro:</b> {q.trukst}</p>}
      </section>))}

      {(a.nepieciesamiFakti || []).length > 0 && <section>
        <h4 className="font-semibold text-sm mb-1">Jānoskaidro (fakti)</h4>
        <ul className="list-disc pl-5 text-sm text-ink-700">{a.nepieciesamiFakti.map((x, i) => <li key={i}>{x}</li>)}</ul>
      </section>}
      {(a.atvertieJautajumi || []).length > 0 && <section>
        <h4 className="font-semibold text-sm mb-1">Atvērtie jautājumi</h4>
        <ul className="list-disc pl-5 text-sm text-ink-700">{a.atvertieJautajumi.map((x, i) => <li key={i}>{x}</li>)}</ul>
      </section>}

      <details className="text-xs text-ink-500">
        <summary className="cursor-pointer">Kā analīze sagatavota</summary>
        <div className="mt-2 space-y-1">
          <p>{fmt(a.sakts)} – {fmt(a.pabeigts)} · modelis {a.modelis} · CorpusX datu kopa <code>{a.datuKopa || "—"}</code></p>
          <p>Modelim nosūtīts tikai teksts ar aizklātiem personas datiem. CorpusX atrastas {a.kandidati} vienības; analīzē izmantotas un pārbaudītas {(a.atsauces || []).length}.</p>
          {(a.meklesana || []).map((m, i) => <p key={i}>Meklēšana {i + 1}: «{m.vaicajums}» — {m.atrastie?.length || 0} vienības</p>)}
          {(a.noraiditasAtsauces || []).length > 0 && <div className="text-amber-800">Noraidītās atsauces (izņemtas no teksta):
            <ul className="list-disc pl-5">{a.noraiditasAtsauces.map((r, i) => <li key={i}><code>{r.id}</code> — {r.iemesls}</li>)}</ul></div>}
        </div>
      </details>
    </>}
  </div>);
}
