// Automatizācijas stāsts: ko sistēma ar dokumentu darīja, soli pa solim, un kāpēc — ar citātiem un atsaucēm.
// Stāsts salikts no ierakstītajiem datiem ar fiksētām veidnēm (nevis modeļa rakstīts).
import { useEffect, useState } from "react";

const PROC = { "Reģistrācija": "bg-sky-50 text-sky-800", "Iesnieguma virzība": "bg-emerald-50 text-emerald-800",
  "Termiņu uzraudzība": "bg-amber-50 text-amber-800", "DVS": "bg-gray-100 text-gray-700" };
const KIND = { mi: "MI", lemums: "Noteikums" };

export default function StoryTab({ doc, api }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [proc, setProc] = useState("");
  useEffect(() => { api(`/procesi/dokuments/${doc.id}/stasts`).then(setD).catch((e) => setErr(e.message)); }, [doc?.id]);
  if (err) return <div className="text-sm text-red-700">{err}</div>;
  if (!d) return <div className="text-sm text-gray-500">Ielādē…</div>;
  const procs = [...new Set(d.soli.map((s) => s.process))];
  const soli = d.soli.filter((s) => !proc || s.process === proc);
  return (
    <div className="space-y-4">
      <div className="border rounded p-3 bg-gray-50 text-sm space-y-1">
        <div className="font-medium">Īsumā</div>
        {d.kopsavilkums.map((t, i) => <p key={i}>{t}</p>)}
        <p className="text-xs text-gray-500 pt-1">Šo stāstu nav rakstījis valodas modelis: tas salikts no procesa ierakstiem — soļiem,
          lēmumu tabulu noteikumiem un modeļa atbildēm ar citātiem.</p>
      </div>
      <div className="flex flex-wrap gap-1 text-xs">
        <button onClick={() => setProc("")} className={`px-2 py-1 rounded border ${!proc ? "bg-gray-800 text-white" : ""}`}>Visi procesi</button>
        {procs.map((p) => <button key={p} onClick={() => setProc(p)} className={`px-2 py-1 rounded border ${proc === p ? "bg-gray-800 text-white" : ""}`}>{p}</button>)}
      </div>
      <ol className="relative border-l border-gray-200 ml-2 space-y-4">
        {soli.map((s, i) => (
          <li key={i} className="ml-4">
            <div className="absolute -left-1.5 mt-1.5 w-3 h-3 rounded-full bg-white border-2 border-emerald-600" />
            <div className="flex flex-wrap items-baseline gap-2 text-xs text-gray-500">
              <span className="font-mono">{new Date(s.laiks).toLocaleTimeString("lv-LV")}</span>
              <span className={`px-1.5 rounded ${PROC[s.process] || "bg-gray-100"}`}>{s.process}</span>
              {KIND[s.veids] && <span className="px-1.5 rounded border">{KIND[s.veids]}</span>}
            </div>
            <div className="font-medium text-sm mt-0.5">{s.virsraksts}</div>
            <div className="text-sm text-gray-800 space-y-1 mt-1">{s.teksts.map((t, j) => <p key={j}>{t}</p>)}</div>
            {s.atsauces.length > 0 && <div className="mt-1 space-y-1">
              {s.atsauces.map((a, j) => a.veids === "citats"
                ? <blockquote key={j} className="text-sm italic border-l-2 border-amber-400 pl-2 text-gray-700">„{a.teksts}”
                    <span className="not-italic text-xs text-gray-400"> — citāts no iesnieguma</span></blockquote>
                : <div key={j} className="text-xs">{a.veids === "norma" ? "Tiesību norma: " : "Noteikums pakotnē: "}
                    <a href={a.saite} target="_blank" rel="noreferrer" className="text-emerald-700 underline">{a.teksts}</a></div>)}
            </div>}
          </li>))}
      </ol>
    </div>
  );
}
