// Atkļūdošana — kāpēc dokuments virzīts tā, kā virzīts, un kā tas sakrīt ar iestādes atbildi (testa vēstulēm).
// Dati: GET /api/procesi/dokuments/{id}/atkludosana — etalons, lēmumu tabulu noteikumi ar ievadēm, modeļa izsaukumi.
import { useEffect, useState } from "react";

const fmt = (v) => {
  if (v === null || v === undefined || v === "") return "—";
  if (typeof v === "boolean") return v ? "jā" : "nē";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
};
const Mark = ({ ok }) => ok === true ? <span className="text-emerald-700 font-semibold">✓</span>
  : ok === false ? <span className="text-red-700 font-semibold">✗</span> : <span className="text-gray-400">–</span>;

// Benchmark rows -> «Kāpēc?» decisions (one-sentence reason on each side)
const WHY_OF = { "Nodaļa": "Nodaļa", "Tēmas (1. līmenis)": "Galvenā tēma", "Prioritāte": "Prioritāte", "Iznākums": "Virzības priekšlikums" };

function Benchmark({ e, why }) {
  const w = Object.fromEntries((why?.lemumi || []).map((x) => [x.lauks, x]));
  if (!e) return (
    <div className="border rounded p-3 text-sm text-gray-500">
      Šis dokuments nav testa kopā — iestādes atbildes, ar ko salīdzināt, nav.
    </div>
  );
  return (
    <div className="border rounded">
      <div className="px-3 py-2 border-b bg-gray-50 text-sm font-medium flex justify-between">
        <span>Salīdzinājums ar iestādes atbildi · iestādes nr. {e.biroja_nr}{e.piezime ? ` · ${e.piezime}` : ""}</span>
        <span className="text-xs text-gray-500 font-normal">{e.avots}</span>
      </div>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-gray-500">
          <th className="px-3 py-1 w-40"></th><th className="px-3 py-1">Iestāde</th><th className="px-3 py-1">Sistēma</th><th className="px-3 py-1 w-10"></th>
        </tr></thead>
        <tbody>{e.rindas.map((r) => (
          <tr key={r.lauks} className={`border-t ${r.sakrit === false ? "bg-red-50" : ""}`}>
            <td className="px-3 py-1.5 text-gray-600 align-top">{r.lauks}</td>
            <td className="px-3 py-1.5 align-top">
              <div>{w[WHY_OF[r.lauks]]?.biroja_vertiba || fmt(r.birojs)}{!w[WHY_OF[r.lauks]]?.biroja_vertiba && r.birojsLimeni?.length ? <span className="text-xs text-gray-500"> ({r.birojsLimeni.join(", ")})</span> : null}</div>
              {why && <div className={`text-xs mt-0.5 ${w[WHY_OF[r.lauks]]?.biroja_isi ? "text-gray-600" : "text-amber-800"}`}>
                <span className="text-gray-400">Kāpēc: </span>{w[WHY_OF[r.lauks]]?.biroja_isi || "pamatojumu iestāde nav sniedzis."}</div>}
            </td>
            <td className="px-3 py-1.5 align-top">
              <div>{w[WHY_OF[r.lauks]]?.vertiba || fmt(r.sistema)}{!w[WHY_OF[r.lauks]]?.vertiba && r.sistemaLimeni?.length ? <span className="text-xs text-gray-500"> ({r.sistemaLimeni.join(", ")})</span> : null}</div>
              {why && w[WHY_OF[r.lauks]]?.musu_isi && <div className="text-xs mt-0.5 text-gray-600">
                <span className="text-gray-400">Kāpēc: </span>{w[WHY_OF[r.lauks]].musu_isi}</div>}
            </td>
            <td className="px-3 py-1.5 align-top"><Mark ok={r.sakrit} /></td>
          </tr>))}
        </tbody>
      </table>
    </div>
  );
}

function Decision({ d }) {
  const [open, setOpen] = useState(d.lemums === "RouteToDepartment" || d.lemums === "NoteiktIesniegumaVeidu");
  const used = d.ievades.filter((i) => i.izmantots);
  return (
    <div className="border rounded">
      <button onClick={() => setOpen(!open)} className="w-full text-left px-3 py-2 text-sm flex flex-wrap gap-x-3 items-baseline hover:bg-gray-50">
        <span className="font-medium">{d.nosaukums || d.lemums}</span>
        <span className="font-mono text-xs bg-emerald-50 text-emerald-800 px-1.5 rounded">{(d.noteikums || []).join(", ") || "neviens noteikums"}</span>
        <span className="text-gray-600 truncate">→ {Object.entries(d.rezultats || {}).slice(0, 3).map(([k, v]) => `${k}: ${fmt(v)}`).join(" · ")}</span>
        <span className="ml-auto text-xs text-gray-400">{d.process} · {d.fails || d.lemums}</span>
      </button>
      {open && <div className="border-t px-3 py-2 space-y-2 text-sm">
        {d.noteikumaApraksts && <div className="text-gray-700">{d.noteikumaApraksts}</div>}
        <table className="w-full text-xs">
          <thead><tr className="text-left text-gray-500">
            <th className="py-1 pr-2">Ievade</th><th className="py-1 pr-2">Vērtība procesā</th><th className="py-1">Noteikuma nosacījums</th>
          </tr></thead>
          <tbody>{d.ievades.map((i) => (
            <tr key={i.izteiksme} className={`border-t ${i.izmantots ? "bg-amber-50" : "text-gray-500"}`}>
              <td className="py-1 pr-2">{i.nosaukums}<span className="text-gray-400 font-mono"> {i.izteiksme !== i.nosaukums ? i.izteiksme : ""}</span></td>
              <td className="py-1 pr-2 font-mono break-all">{i.velak ? <span className="text-gray-400">vēl nebija zināms</span> : fmt(i.vertiba)}</td>
              <td className="py-1 font-mono">{i.nosacijums ?? "—"}</td>
            </tr>))}
          </tbody>
        </table>
        {!d.ievades.length && <div className="text-xs text-gray-500">Lēmumu tabula pakotnē nav atrasta.</div>}
        {d.ievades.length > 0 && <div className="text-xs text-gray-500">
          Iekrāsotās rindas noteica izvēlēto noteikumu ({used.length} no {d.ievades.length}); pārējām noteikumā ir «-» (jebkura vērtība).
        </div>}
        <details><summary className="text-xs text-gray-500 cursor-pointer">Viss rezultāts</summary>
          <pre className="text-xs bg-gray-50 p-2 rounded overflow-auto">{JSON.stringify(d.rezultats, null, 1)}</pre></details>
      </div>}
    </div>
  );
}

function ModelCall({ t }) {
  const n = t.notes || {};
  return (
    <details className="border rounded">
      <summary className="px-3 py-2 text-sm cursor-pointer flex flex-wrap gap-x-3">
        <span className="font-medium">{t.step_id}</span>
        <span className="text-gray-500">{t.capability}</span>
        <span className="text-gray-500">{t.model}</span>
        <span className="text-gray-500">{t.ms != null ? `${(t.ms / 1000).toFixed(1)} s` : ""}</span>
        {t.error ? <span className="text-red-700">{t.error}</span> : null}
      </summary>
      <div className="border-t px-3 py-2 space-y-2 text-xs">
        {(n.pienemti || n.noraiditi) && <div>
          <div><b>Saimnieks pieņēma:</b> {fmt((n.pienemti || []).map((x) => x.kods || x).join(", "))}</div>
          <div><b>Saimnieks noraidīja:</b> {(n.noraiditi || []).length ? (n.noraiditi || []).map((x, i) =>
            <span key={i} className="mr-2">{x.kods || ""} <span className="text-gray-500">({x.iemesls || x.reason || ""})</span></span>) : "—"}</div>
        </div>}
        <div><b>Modeļa atbilde (apstrādāta)</b><pre className="bg-gray-50 p-2 rounded overflow-auto max-h-80">{JSON.stringify(t.parsed, null, 1)}</pre></div>
        <details><summary className="cursor-pointer text-gray-500">Neapstrādāta atbilde</summary>
          <pre className="bg-gray-50 p-2 rounded overflow-auto max-h-80 whitespace-pre-wrap">{t.raw_answer}</pre></details>
        <div className="text-gray-500">Ievade modelim: {t.user_message_chars} zīmes · sistēmas uzvedne {t.system_sha?.slice(0, 10)}</div>
      </div>
    </details>
  );
}

export default function DebugTab({ doc, api }) {
  const [d, setD] = useState(null);
  const [why, setWhy] = useState(null);
  const [err, setErr] = useState("");
  const load = () => {
    setErr("");
    api(`/procesi/dokuments/${doc.id}/atkludosana`).then(setD).catch((e) => setErr(e.message));
    api(`/procesi/dokuments/${doc.id}/kapec`).then(setWhy).catch(() => setWhy(null));
  };
  useEffect(load, [doc?.id]);
  if (err) return <div className="text-sm text-red-700">{err}</div>;
  if (!d) return <div className="text-sm text-gray-500">Ielādē…</div>;
  return (
    <div className="space-y-4">
      <div className="flex justify-end"><button onClick={load} className="text-xs border rounded px-2 py-1">Atjaunot</button></div>
      <Benchmark e={d.etalons} why={why} />
      <div className="space-y-2">
        <div className="text-sm font-medium">Lēmumu tabulas ({d.lemumi.length}) — kurš noteikums izpildījās un ar kādām ievadēm</div>
        {d.lemumi.map((x, i) => <Decision key={i} d={x} />)}
      </div>
      <div className="space-y-2">
        <div className="text-sm font-medium">Modeļa izsaukumi ({d.mi.length})</div>
        {d.mi.map((t) => <ModelCall key={t.id} t={t} />)}
      </div>
    </div>
  );
}
