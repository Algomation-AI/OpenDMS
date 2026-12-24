// Cilne "Aprite": dokumenta aprites stāvoklis no paketes aprite.xml
// (Dokumentu metadatu standarts, shēma urn:lv:dvs:dokumentu-aprite:2.2,
//  ProcessGit dvs/dokumentu-metadatu-standarts → shemas/dokumenta-aprite-v2.xsd).
// Augšā — kur dokuments ir tagad un atbildes termiņš; vidū — darbības (children);
// apakšā — aprites ceļš un visi notikumi hronoloģiski; neapstrādātais XML — izvērsumā.
import { useEffect, useState } from "react";
import { Event, Status, fmtDate, val, text, child, kids } from "./StandardXmlView.jsx";

const CORPUSX = "https://corpusx.lv/parluks/#";
const OUT = ["DokumentsNosutits", "DokumentsParsutits", "DokumentsAtgriezts", "DokumentsNodotsArhivam"];
const VIENIBA = { DarbaDienas: "darba dienas", KalendaraDienas: "kalendāra dienas", Menesi: "mēneši", Gadi: "gadi" };

const orgName = (o) => text(o, "OrgNosaukums") || text(o, "OrgKods");
const person = (p) => [text(p, "VardsUzvards"), text(p, "Amats"), text(p, "Strukturvieniba")].filter(Boolean).join(", ");

// Pašreizējais stāvoklis, izsecināts tikai no aprite.xml notikumiem.
function stateOf(h) {
  const ev = kids(h).filter((c) => c.localName === "Notikums");
  const last = ev[ev.length - 1];
  const lastWith = (name) => [...ev].reverse().find((e) => child(e, name));
  const st = lastWith("StatusaMaina");
  const izp = lastWith("Izpilde");
  const out = [...ev].reverse().find((e) => OUT.includes(text(e, "NotikumaTips")) && child(e, "Aprite"));
  // Ceļš: iestādes un struktūrvienības, caur kurām dokuments gājis (secīgi, bez atkārtojumiem pēc kārtas).
  const route = [];
  const push = (label, sub) => { const p = route[route.length - 1]; if (label && !(p && p.label === label && (p.sub || "") === (sub || ""))) route.push({ label, sub }); };
  for (const e of ev) {
    const a = child(e, "Aprite");
    if (a) { push(orgName(child(a, "Sutitajs"))); kids(a).filter((c) => c.localName === "Sanemejs").forEach((s) => push(orgName(s))); }
    else push(orgName(child(e, "Izdevejs")));
    const z = child(e, "Izpilde");
    if (z) push(orgName(child(e, "Izdevejs")), text(child(z, "Izpilditajs"), "Strukturvieniba") || text(child(z, "Izpilditajs"), "VardsUzvards"));
  }
  return { ev, last, status: st && text(child(st, "StatusaMaina"), "UzStatusu"), izp, out, route };
}

const Fact = ({ k, children }) => (
  <div className="min-w-0">
    <div className="text-2xs uppercase tracking-wide text-ink-400">{k}</div>
    <div className="text-sm text-ink-900 break-words">{children}</div>
  </div>
);

function Deadline({ t }) {
  if (!t) return <span className="text-ink-400">nav noteikts</span>;
  const p = child(t, "TerminaPamats");
  const left = text(t, "DarbaDienasAtlikusas");
  const late = text(t, "Kavets") === "true" || (left !== "" && +left < 0);
  const esc = +(text(t, "EskalacijasLimenis") || 0);
  const ext = kids(t).filter((c) => c.localName === "Pagarinajums");
  return (
    <div className="space-y-0.5">
      <div>
        <b>{fmtDate(text(t, "AtbildesTermins"))}</b>
        {late && <span className="ml-2 text-[11px] px-1.5 py-0.5 rounded bg-red-100 text-red-700">kavēts</span>}
        {esc > 0 && <span className="ml-1 text-[11px] px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">eskalācija, {esc}. līmenis</span>}
      </div>
      {p && <div className="text-xs text-ink-500">
        {text(p, "Ilgums")} {VIENIBA[text(p, "Vieniba")] || text(p, "Vieniba")} no saņemšanas ({fmtDate(text(t, "SanemtsUz"))}) ·{" "}
        {text(p, "VRI") ? <a className="text-sky-700 hover:underline" href={CORPUSX + text(p, "VRI")} target="_blank" rel="noreferrer">{text(p, "Apraksts")}</a> : text(p, "Apraksts")}
      </div>}
      {ext.map((x, i) => <div key={i} className="text-xs text-ink-500">Pagarināts {fmtDate(text(x, "Datums"))} līdz {fmtDate(text(x, "Lidz"))}: {text(x, "Iemesls")}{text(x, "PazinotsIesniedzejam") === "true" ? " (iesniedzējam paziņots)" : ""}</div>)}
    </div>
  );
}

function CurrentState({ h }) {
  const { ev, last, status, izp, out, route } = stateOf(h);
  const where = out && ev.indexOf(out) >= ev.indexOf(izp || out)
    ? <>Nosūtīts: {kids(child(out, "Aprite")).filter((c) => c.localName === "Sanemejs").map(orgName).join(", ")}
        <span className="text-ink-400"> ({val(text(out, "NotikumaTips")).toLowerCase()} {fmtDate(text(out, "NotikumaLaiks"))})</span></>
    : <>{orgName(child(last, "Izdevejs"))}
        {izp && <span className="text-ink-500"> · {person(child(child(izp, "Izpilde"), "Izpilditajs"))}</span>}</>;
  return (
    <div className="border rounded-lg p-3 space-y-3 bg-white">
      <div className="text-xs font-semibold text-ink-700">Kur dokuments ir tagad</div>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Fact k="Statuss">{status ? <Status s={status} /> : "—"}</Fact>
        <Fact k="Atrodas">{where}</Fact>
        <Fact k="Izpildītājs">{izp ? person(child(child(izp, "Izpilde"), "Izpilditajs"))
          + (text(child(izp, "Izpilde"), "IzpildesTermins") ? ` · līdz ${fmtDate(text(child(izp, "Izpilde"), "IzpildesTermins"))}` : "")
          : <span className="text-ink-400">nav nodots izpildei</span>}</Fact>
        <Fact k="Pēdējā darbība">{val(text(last, "NotikumaTips"))}
          <div className="text-xs text-ink-500">{fmtDate(text(last, "NotikumaLaiks"))} · {text(child(last, "Darbinieks"), "VardsUzvards") || orgName(child(last, "Izdevejs"))}</div></Fact>
      </div>
      <Fact k="Atbildes termiņš"><Deadline t={child(h, "Termins")} /></Fact>
      {route.length > 0 && (
        <div>
          <div className="text-2xs uppercase tracking-wide text-ink-400 mb-1">Aprites ceļš</div>
          <div className="flex flex-wrap items-center gap-1 text-xs">
            {route.map((r, i) => (
              <span key={i} className="flex items-center gap-1">
                {i > 0 && <span className="text-ink-300">→</span>}
                <span className={`px-2 py-0.5 rounded ${i === route.length - 1 ? "bg-sky-100 text-sky-800 font-medium" : "bg-gray-100 text-ink-700"}`}>
                  {r.label}{r.sub && <span className="text-ink-500"> / {r.sub}</span>}</span>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function ApriteTab({ docId, docUid, loadXml, reloadKey, children }) {
  const [xml, setXml] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    setXml(null); setErr(null);
    loadXml().then(setXml).catch((e) => setErr(e.message || String(e)));
  }, [docId, reloadKey]);

  let root = null;
  if (xml) {
    const d = new DOMParser().parseFromString(xml, "application/xml");
    if (!d.getElementsByTagName("parsererror").length) root = d.documentElement;
  }
  const hist = root ? kids(root).filter((c) => c.localName === "DokumentaVesture") : [];
  const h = hist.find((x) => text(child(x, "DokumentaAtsauce"), "DokumentaID") === docUid) || hist[0];
  const events = h ? kids(h).filter((c) => c.localName === "Notikums") : [];

  return (
    <div className="space-y-3">
      {err && <div className="text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded px-3 py-2">
        aprite.xml nav pieejams: {err}. Dokumenta pakotne vēl nav izveidota vai nav nolasāma.</div>}
      {!xml && !err && <div className="text-xs text-ink-400">Nolasa aprite.xml…</div>}
      {xml && !root && <div className="text-xs text-red-600">aprite.xml neizdevās nolasīt.</div>}
      {h && <CurrentState h={h} />}

      {children}

      {h && (
        <div className="border rounded-lg p-3 bg-white">
          <div className="text-xs font-semibold text-ink-700 mb-3">Aprites vēsture <span className="font-normal text-ink-400">· {events.length} notikumi</span></div>
          <ol className="relative border-l-2 border-ink-100 ml-2 space-y-4">
            {events.map((e, j) => <Event key={j} e={e} />)}
          </ol>
        </div>
      )}
      {root && (
        <details className="text-xs">
          <summary className="cursor-pointer text-ink-400 hover:text-ink-700">
            aprite.xml · shēma {root.getAttribute("shemasVersija")} · izveidots {fmtDate(root.getAttribute("izveidotsUz") || "")}
          </summary>
          <pre className="mt-2 p-2 bg-gray-50 rounded overflow-auto max-h-96 text-[11px]">{xml}</pre>
        </details>
      )}
    </div>
  );
}
