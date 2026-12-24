// Cilne "Audits": dokumenta kriptogrāfiskā ķēde DID/VC pasaulē.
//  1. Iestādes identitāte (did:web, atslēgas, statuss centrālajā reģistrā)
//  2. Dokumenta identifikatori (LV-DOK, iestādes dokumenta DID, reģistra DID)
//  3. Parakstu ķēde: katrs būtisks DVS solis — parakstīts vai nē; pārbaude pēc pieprasījuma
//  4. Centrālā reģistra skats: tā pašas pārbaudītie notikumi
import { Fragment, useEffect, useState } from "react";
import EvidencePanel from "./EvidencePanel.jsx";

const LABEL = {
  DocumentCreated: "Dokuments izveidots", DocumentReceived: "Dokuments saņemts", DokumentsSanemts: "Dokuments saņemts",
  DokumentsRegistrets: "Reģistrēts ar numuru", DocumentMetadataSubmitted: "Metadati nodoti reģistram",
  TerminsNoteikts: "Noteikts atbildes termiņš", TerminsPagarinats: "Termiņš pagarināts", EskalacijaUzsakta: "Uzsākta eskalācija",
  TerminsKavets: "Termiņš kavēts", "uapf.review.requested": "Nodots izskatīšanai struktūrvienībai", DokumentsIzskatisana: "Nodots izskatīšanai",
  "uapf.review.decided": "Darbinieka lēmums", DokumentsLemums: "Lēmums", DocumentAssigned: "Nodots izpildei",
  DocumentDecided: "Izlemts", Vizets: "Vīza", DokumentsVizets: "Vīza", Rezolucija: "Rezolūcija",
  ParakstitsDVS: "Parakstīts DVS", DokumentsParakstits: "Parakstīts", ForwardingRequested: "Pārsūtīts citai iestādei",
  DokumentsParsutits: "Pārsūtīts", DocumentSent: "Nosūtīts", DocumentArchived: "Arhivēts",
};
const lbl = (t) => LABEL[t] || t;
const dt = (s) => s ? new Date(s).toLocaleString("lv-LV", { dateStyle: "medium", timeStyle: "short" }) : "—";
const Mono = ({ children }) => <code className="font-mono text-[11px] break-all text-ink-700">{children}</code>;
const Row = ({ k, children }) => (<><dt className="text-ink-400">{k}</dt><dd className="text-ink-800 min-w-0 break-words">{children}</dd></>);
const Card = ({ title, hint, children }) => (
  <div className="border rounded-lg p-4 bg-white space-y-2">
    <div className="flex flex-wrap items-baseline gap-2"><h4 className="font-semibold text-ink-900">{title}</h4>{hint && <span className="text-[11px] text-ink-400">{hint}</span>}</div>
    {children}
  </div>
);

export default function AuditsTab({ docId, api }) {
  const [a, setA] = useState(null);
  const [err, setErr] = useState(null);
  const [open, setOpen] = useState(null);      // "d<id>" (DVS solis) vai "r<id>" (reģistra ieraksts)
  useEffect(() => {
    setA(null); setErr(null);
    api(`/documents/${docId}/audits`).then(setA).catch((e) => setErr(e.message));
  }, [docId]);

  if (err) return <div className="text-xs text-red-600">Audita datus neizdevās nolasīt: {err}</div>;
  if (!a) return <div className="text-xs text-ink-400">Nolasa parakstu ķēdi…</div>;
  const o = a.organizacija, d = a.dokuments, ev = a.notikumi;
  const signed = ev.filter((e) => e.parakstits).length;

  return (
    <div className="space-y-3">
      <div className={`rounded-lg px-4 py-3 text-sm ${signed === ev.length ? "bg-emerald-50 text-emerald-900" : "bg-amber-50 text-amber-900"}`}>
        <b>{signed} no {ev.length}</b> būtiskajiem dokumenta soļiem ir parakstīti ar iestādes DID un iesniegti centrālajā reģistrā.
        {signed < ev.length && " Neparakstītos iestādes SDK paraksta fonā (ik minūti)."}
      </div>

      <Card title="Iestādes identitāte" hint="kas paraksta">
        <dl className="grid grid-cols-[minmax(9rem,13rem)_1fr] gap-x-3 gap-y-1 text-xs">
          <Row k="Iestāde">{o.nosaukums || "—"}</Row>
          <Row k="DID"><Mono>{o.did}</Mono>{o.didDokuments && <> · <a className="text-sky-700 hover:underline" href={o.didDokuments} target="_blank" rel="noreferrer">publiskais DID dokuments ↗</a></>}</Row>
          {o.atslegas.map((k) => <Row key={k.id} k="Atslēga"><Mono>{k.id}</Mono> <span className="text-ink-400">· {k.type}{k.crv ? ` (${k.crv})` : ""}{k.id.endsWith("#key-1") ? " · paraksta dokumentu notikumus" : " · aģentu apmaiņas mezgls"}</span></Row>)}
          <Row k="Parakstīšana">{o.parakstisana === "local" ? "atslēga glabājas tikai iestādes SDK (lokāla)" : o.parakstisana}</Row>
          <Row k="Centrālais reģistrs">{o.registrs} · {o.registraSavienojums ? "savienots, autentificēts" : "nav savienojuma"} · iestāde: <b>{o.statussRegistra || "—"}</b></Row>
          {o.registracijasApliecinajums && <Row k="Reģistrācijas apliecinājums">{(o.registracijasApliecinajums.tips || []).slice(-1)[0]} · izdevis <Mono>{o.registracijasApliecinajums.izdevejs}</Mono> · {dt(o.registracijasApliecinajums.izdots)}</Row>}
        </dl>
      </Card>

      <Card title="Dokumenta identifikatori">
        <dl className="grid grid-cols-[minmax(9rem,13rem)_1fr] gap-x-3 gap-y-1 text-xs">
          <Row k="Vienotais ID"><Mono>{d.id}</Mono></Row>
          {d.dvsDid && <Row k="Iestādes dokumenta DID"><Mono>{d.dvsDid}</Mono></Row>}
          <Row k="Reģistra dokumenta DID">{d.registraDid ? <Mono>{d.registraDid}</Mono> : <span className="text-ink-400">nav reģistrēts</span>}</Row>
        </dl>
      </Card>

      <Card title="Parakstu ķēde" hint="katrs būtisks solis DVS — vai to apliecina iestādes paraksts">
        <table className="w-full text-xs">
          <thead><tr className="text-left text-ink-400 border-b">
            <th className="py-1 pr-2 font-normal">Laiks</th><th className="py-1 pr-2 font-normal">Solis</th>
            <th className="py-1 pr-2 font-normal">Paraksts</th><th className="py-1 font-normal">Pierādījums</th></tr></thead>
          <tbody>
            {ev.map((e) => (
              <Fragment key={e.id}>
                <tr className={`border-b border-ink-100 align-top ${e.vc ? "cursor-pointer hover:bg-gray-50" : ""}`}
                    onClick={() => e.vc && setOpen(open === "d" + e.id ? null : "d" + e.id)}>
                  <td className="py-1.5 pr-2 whitespace-nowrap text-ink-500">{dt(e.laiks)}</td>
                  <td className="py-1.5 pr-2">
                    <div className="text-ink-900">{lbl(e.tips)}</div>
                    {e.registraTips !== e.tips && <div className="text-[10px] text-ink-400">reģistrā: {e.registraTips}</div>}
                  </td>
                  <td className="py-1.5 pr-2">
                    {e.parakstits
                      ? <span className="px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800">✓ parakstīts{e.vc?.proof?.type ? ` · ${e.vc.proof.type}` : ""}</span>
                      : <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-800">nav parakstīts</span>}
                  </td>
                  <td className="py-1.5 whitespace-nowrap">
                    {e.vc ? <span className="text-sky-700">{open === "d" + e.id ? "aizvērt ▴" : "pierādījums ▾"}</span>
                      : e.parakstits ? <span className="text-ink-400">VC nav atrasts</span> : <span className="text-ink-300">—</span>}
                  </td>
                </tr>
                {open === "d" + e.id && (
                  <tr><td colSpan={4} className="p-0"><EvidencePanel vc={e.vc} source={e.vcAvots} orgDid={o.did} regDid={d.registraDid} registryUrl={o.registrs} /></td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </Card>

      <Card title="Centrālā reģistra skats" hint="ko par šo dokumentu zina dokregistrs; katram notikumam reģistrs pats pārbaudīja parakstu">
        {a.registrs.notikumi.length ? (
          <>
            <div className="text-xs text-ink-500">Statuss reģistrā: <b>{a.registrs.statuss}</b> · turētājs: {a.registrs.turetajs || "—"}</div>
            <ol className="text-xs divide-y divide-ink-100 border rounded">
              {a.registrs.notikumi.map((t) => (
                <li key={t.id}>
                  <div className="flex flex-wrap gap-2 px-2 py-1 cursor-pointer hover:bg-gray-50" onClick={() => setOpen(open === "r" + t.id ? null : "r" + t.id)}>
                    <span className="text-ink-400 w-36 shrink-0">{dt(t.laiks)}</span>
                    <span className="text-ink-900">{lbl(t.tips)}</span>
                    <span className={t.parbaudits ? "text-emerald-700" : "text-red-700"}>{t.parbaudits ? "✓ reģistrs pārbaudīja parakstu" : "✗ nav pārbaudīts"}</span>
                    <span className="ml-auto text-sky-700">{open === "r" + t.id ? "aizvērt ▴" : "pierādījums ▾"}</span>
                  </div>
                  {open === "r" + t.id && <EvidencePanel vc={t.vc} source="registrs" orgDid={o.did} regDid={d.registraDid} registryUrl={o.registrs} />}
                </li>
              ))}
            </ol>
          </>
        ) : <div className="text-xs text-ink-400">Reģistrā šim dokumentam ierakstu nav.</div>}
      </Card>

      <div className="text-[11px] text-ink-400">
        Paraksta iestāde kopumā (iestādes DID). Atsevišķu darbinieku un aģenta identitātes (VeriTrust Enterprise IdP) šai iestādei vēl nav izsniegtas.
      </div>
    </div>
  );
}
