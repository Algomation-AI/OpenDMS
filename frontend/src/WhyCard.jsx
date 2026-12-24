// «Kāpēc?» — sistēmas lēmums pret iestādes atbildi, katram lēmumam viens īss pamatojums abās pusēs.
// Garais pamatojums (klasifikatora teksti ar avotiem) ir zem «Sīkāk». Pieņēmumi kļūst par jautājumiem iestādei.
import { useEffect, useState } from "react";

const tone = (a) => a.birojs ? "bg-emerald-50 text-emerald-800" : (a.saite ? "bg-sky-50 text-sky-800" : "bg-amber-50 text-amber-900");
const mark = (s) => s === true ? <span className="text-emerald-700" title="sakrīt">✓</span>
  : s === false ? <span className="text-red-700 font-bold" title="nesakrīt">✗</span> : <span className="text-gray-300">—</span>;

function Details({ x }) {
  return (
    <details className="mt-1 text-xs text-gray-600">
      <summary className="cursor-pointer text-gray-400 hover:text-gray-600">Sīkāk</summary>
      <div className="mt-1 space-y-1">
        <p><span className="text-gray-500">Pilns pamatojums: </span>{x.musu}</p>
        {x.citats && <blockquote className="italic border-l-2 border-amber-400 pl-2">„{x.citats}”</blockquote>}
        {x.biroja && <p><span className="text-gray-500">Iestādes pamatojums ({x.biroja_avots}): </span>{x.biroja}</p>}
        {(x.avoti || []).map((a, j) => (
          <div key={j} className="flex gap-2">
            <span className={`shrink-0 px-1.5 rounded ${tone(a)}`}>{a.saite
              ? <a href={a.saite} target="_blank" rel="noreferrer" className="underline">{a.avots}</a> : a.avots}</span>
            <span><span className="font-mono text-gray-500">{a.kods}</span> {a.veids === "neiekļauj" ? "neiekļauj: " : ""}{a.teksts}</span>
          </div>))}
      </div>
    </details>
  );
}

export default function WhyCard({ doc, api }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api(`/procesi/dokuments/${doc.id}/kapec`).then(setD).catch((e) => setErr(e.message)); }, [doc?.id]);
  if (err) return <div className="text-xs text-red-700">Kāpēc?: {err}</div>;
  if (!d || !d.lemumi?.length) return null;
  const qs = d.lemumi.flatMap((x) => (x.jautajumi || []).map((q) => ({ lauks: x.lauks, q })));
  const who = d.iestade || "Birojs";        // Iestāde
  return (
    <div className="border rounded">
      <div className="px-3 py-2 border-b bg-gray-50 text-sm font-medium flex justify-between gap-3">
        <span>Kāpēc? — sistēmas lēmums pret {d.iestade ? `${d.iestade} sagaidāmo rezultātu` : "biroja atbildi"}</span>
        <span className="text-xs font-normal text-gray-500">{d.etalons
          ? `Iestādes atbilde: ${d.etalona_avots || "testa iesniegumu tabula"}${d.biroja_nr ? ` · nr. ${d.biroja_nr}` : ""}`
          : (d.bez_etalona || "Šim iesniegumam iestādes atbildes nav")}</span>
      </div>
      <table className="w-full text-sm">
        <thead className="text-xs text-gray-500 text-left">
          <tr className="border-b">
            <th className="px-3 py-1.5 w-36 font-normal">Lēmums</th>
            <th className="px-3 py-1.5 font-normal">Sistēma — ko izvēlējās un kāpēc</th>
            <th className="px-3 py-1.5 font-normal">{d.iestade ? `${d.iestade} — sagaidāmais rezultāts` : "Birojs — ko izvēlējās un kāpēc"}</th>
            <th className="px-2 py-1.5 w-8"></th>
          </tr>
        </thead>
        <tbody className="divide-y align-top">
          {d.lemumi.map((x, i) => (
            <tr key={i}>
              <td className="px-3 py-2 text-xs uppercase tracking-wide text-gray-500">{x.lauks}</td>
              <td className="px-3 py-2">
                <div className="font-medium">{x.vertiba}</div>
                <div className="text-gray-700">{x.musu_isi || "—"}</div>
                <Details x={x} />
              </td>
              <td className="px-3 py-2">
                <div className="font-medium">{x.biroja_vertiba || <span className="text-gray-400 font-normal">{d.iestade ? "nav norādīts" : "nav iestādes atbildes"}</span>}</div>
                <div className={x.biroja_isi ? "text-gray-700" : "text-amber-800 text-xs"}>{x.biroja_isi || (d.iestade ? "" : "Pamatojumu iestāde nav sniedzis.")}</div>
              </td>
              <td className="px-2 py-2 text-center">{mark(x.sakrit)}</td>
            </tr>))}
        </tbody>
      </table>
      {qs.length > 0 && (
        <details className="border-t px-3 py-2 text-sm">
          <summary className="cursor-pointer font-medium text-amber-900">Jautājumi {d.iestade ? d.iestade : "birojam"} ({qs.length})</summary>
          <ul className="mt-1 space-y-1">
            {qs.map((x, j) => <li key={j} className="bg-amber-50 border border-amber-200 rounded px-2 py-1">
              <span className="text-xs text-gray-500">{x.lauks}: </span>{x.q}</li>)}
          </ul>
        </details>)}
    </div>
  );
}
