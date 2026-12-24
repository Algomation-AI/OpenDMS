// Cilne "Saturs": paketes metadati.xml lasāmā veidā.
//  A. Semantiskais apraksts (13. bloks, urn:lv:dvs:dokumentu-semantika:1.0 —
//     ProcessGit dvs/dokumentu-semantikas-formats; nosaukumi no modelis/vardnica.yaml
//     un profili/iesniegums/profils.yaml)
//  B. Dokumenta metadati pa standarta blokiem 1–14 (urn:lv:dvs:dokumentu-metadati:2.0,
//     dvs/dokumentu-metadatu-standarts → shemas/dokumenta-metadati-v2.xsd)
//  C. Neapstrādātais XML izvērsumā.
import { useEffect, useState } from "react";
import { Block, Row, fmtDate, val, text, child, kids, leafValue } from "./StandardXmlView.jsx";

const PG = "https://processgit.org/";

// ── vārdnīca (vardnica.yaml + profils iesniegums) ──
const PRED = {
  "dokumenta-merkis": ["Dokumenta mērķis", "Ko dokuments vēlas panākt (informēt, lūgt, sūdzēties, uzdot, atbildēt)."],
  lugums: ["Lūgums", "Darbība, ko autors lūdz adresātam veikt."],
  termins: ["Termiņš", "Dokumentā noteikts vai lūgts izpildes termiņš."],
  "normativa-atsauce": ["Normatīvā atsauce", "Dokumentā minēts tiesību akts vai tā vienība."],
  "ieprieksejas-versanas": ["Iepriekšējās vēršanās", "Iestādes, pie kurām autors jau vērsies šajā jautājumā, un ar kādu rezultātu."],
  pielikums: ["Pielikums", "Dokumentam pievienots materiāls (veids, ne saturs)."],
  "iesnieguma-prieksmets": ["Iesnieguma priekšmets", "Par ko ir iesniegums — situācijas būtība vienā teikumā."],
  "iespejamais-parkapums": ["Iespējamais pārkāpums", "Rīcība vai bezdarbība, ko iesniedzējs uzskata par nepareizu vai prettiesisku."],
  "notikuma-laiks": ["Notikuma laiks", "Kad notika aprakstītā situācija vai kopš kura laika tā turpinās."],
  tiesvediba: ["Tiesvedība", "Vai tas pats jautājums tiek vai ir ticis izskatīts tiesā."],
  "kaitejums-turpinas": ["Kaitējums turpinās", "Vai aprakstītā situācija turpinās iesniegšanas brīdī."],
};
const STAT = {
  apgalvots: ["apgalvo", "bg-amber-50 text-amber-800", "Dokumenta autors to apgalvo. Nav pārbaudīts."],
  pieprasits: ["lūdz", "bg-sky-50 text-sky-800", "Autors to lūdz vai prasa."],
  apliecinats: ["apliecina", "bg-emerald-50 text-emerald-800", "Izdevējs to apliecina savā kompetencē."],
  noliegts: ["noliedz", "bg-gray-100 text-gray-700", "Autors to noliedz."],
  secinats: ["secināts", "bg-violet-50 text-violet-800", "Ģenerators to secinājis; dokumentā tieši nav teikts."],
};
const LOMA = { iesniedzejs: "Iesniedzējs", adresats: "Adresāts", atbildetajs: "Atbildētājs", "skarta-persona": "Skartā persona",
  parstavis: "Pārstāvis", "tresa-persona": "Trešā persona" };
const GRUPA = { berns: "Bērns", "persona-ar-invaliditati": "Persona ar invaliditāti", seniors: "Seniors",
  ieslodzitais: "Ieslodzītais vai aizturētais", darbinieks: "Darbinieks", pacients: "Pacients",
  skolens: "Skolēns vai students", arzemnieks: "Ārzemnieks", cits: "Cita grupa" };
const TIPS = { iestade: "iestāde", "juridiska-persona": "juridiska persona", "fiziska-persona": "fiziska persona" };
const PAZ = {
  "atbildetaja-veids": ["Atbildētāja veids", { iestade: "Valsts vai pašvaldības iestāde", privatpersona: "Privātpersona vai uzņēmums", tiesa: "Tiesa vai tiesas nolēmums", "nav-zinams": "Nav zināms" }],
  "iesnieguma-veids": ["Iesnieguma veids", { sudziba: "Sūdzība", lugums: "Lūgums rīkoties", jautajums: "Jautājums vai informācijas pieprasījums", priekslikums: "Priekšlikums" }],
  "skarta-grupa": ["Skartā grupa", GRUPA],
  steidzamiba: ["Steidzamība", { steidzams: "Steidzams (kaitējums turpinās vai draud)", parasts: "Parasts" }],
  atkartots: ["Atkārtota vēršanās", { true: "Iesniedzējs jau vērsies citur šajā jautājumā", false: "Nav norādīts" }],
};
const PARSK = { neparskatits: ["nav pārskatīts", "bg-amber-100 text-amber-800"], apstiprinats: ["pārskatīts, apstiprināts", "bg-emerald-100 text-emerald-700"],
  labots: ["pārskatīts, labots", "bg-emerald-100 text-emerald-700"] };
const IEVADE = { "aizklats-teksts": "aizklāts teksts (personas dati aizstāti pirms modeļa)", "pilns-teksts": "pilns teksts" };
const PIEKL = { "lokals-ierobezots": "tikai iestādē (ierobežota pieejamība)", centrals: "nododams centrālajam reģistram" };

const list = (el, name) => kids(child(el, name) || { children: [] });
const Pill = ({ cls, children, title }) => <span title={title} className={`text-[11px] px-1.5 py-0.5 rounded ${cls}`}>{children}</span>;
const H = ({ n, children, hint }) => (
  <div className="flex items-baseline gap-2 mb-1.5">
    {n && <span className="text-[10px] font-mono text-ink-400 w-5 text-right">{n}.</span>}
    <span className="text-xs font-semibold text-ink-700">{children}</span>
    {hint && <span className="text-[11px] text-ink-400">{hint}</span>}
  </div>
);

// ── A. Semantiskais apraksts ──
function Semantika({ sk }) {
  const a = kids(sk).find((c) => c.localName === "SemantiskaisApraksts");
  if (!a) return <div className="text-xs text-ink-400">Semantiskais apraksts nav pakotnē.</div>;
  const iz = child(a, "Izcelsme");
  const rev = child(iz, "Parskatisana")?.getAttribute("statuss");
  const people = Object.fromEntries(list(a, "Dalibnieki").map((p) => [p.getAttribute("id"), p]));
  const pName = (id) => { const p = people[id]; return p ? (text(p, "Nosaukums") || LOMA[text(p, "Loma")] || id) : id; };
  const claims = list(a, "Apgalvojumi");
  const claimIdx = Object.fromEntries(claims.map((c, i) => [c.getAttribute("id"), i + 1]));
  const temas = list(a, "Temas");
  const own = temas.filter((t) => !(t.getAttribute("shema") || "").includes("eurovoc"));
  const euro = temas.filter((t) => (t.getAttribute("shema") || "").includes("eurovoc"));
  const unc = list(a, "Nenoteiktibas");
  const ks = child(a, "Kopsavilkums");
  const noteik = text(iz, "NoteikumuVersija");
  const [repo, ver] = noteik.split("@");

  return (
    <div className="border-2 border-indigo-200 rounded-lg p-4 bg-white space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <h4 className="font-semibold text-indigo-900">Semantiskais apraksts</h4>
        <Pill cls="bg-indigo-50 text-indigo-800">MI ģenerēts</Pill>
        {rev && <Pill cls={(PARSK[rev] || [])[1] || "bg-gray-100"}>{(PARSK[rev] || [rev])[0]}</Pill>}
        <span className="text-[11px] text-ink-400">profils {a.getAttribute("profils")} · {a.getAttribute("slanis")} slānis · formāts {a.getAttribute("formataVersija")}</span>
      </div>

      {/* Kopsavilkums */}
      <div>
        <H>Kopsavilkums</H>
        <p className="text-sm text-ink-900 leading-relaxed">{text(ks, "Teksts")}</p>
        {list(ks, "BalstitsUz").length > 0 && <div className="text-[11px] text-ink-400 mt-1">
          Balstīts uz apgalvojumiem: {list(ks, "BalstitsUz").map((v) => "#" + (claimIdx[v.textContent.trim()] || v.textContent.trim())).join(", ")}</div>}
      </div>

      {/* Tēmas */}
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <H hint="iestādes tēmu klasifikators">Tēmas</H>
          {own.length ? own.map((t, i) => (
            <div key={i} className="text-xs"><span className="font-mono text-emerald-800">{t.getAttribute("kods")}</span> {text(t, "Nosaukums")}
              <span className="text-ink-400"> · {t.getAttribute("loma") === "galvena" ? "galvenā" : "papildu"}</span></div>
          )) : <div className="text-xs text-ink-400">nav</div>}
        </div>
        <div>
          <H hint="ES daudzvalodu tēzaurs">EuroVoc</H>
          {euro.length ? euro.map((t, i) => (
            <div key={i} className="text-xs"><a className="font-mono text-indigo-700 hover:underline" target="_blank" rel="noreferrer"
              href={`https://op.europa.eu/s/zNJb?uri=http://eurovoc.europa.eu/${t.getAttribute("kods")}`}>{t.getAttribute("kods")}</a> {text(t, "Nosaukums")}
              <span className="text-ink-400"> · {t.getAttribute("loma") === "galvena" ? "galvenā" : "papildu"}</span></div>
          )) : <div className="text-xs text-ink-400">nav</div>}
        </div>
      </div>

      {/* Dalībnieki */}
      <div>
        <H>Dalībnieki</H>
        <div className="grid gap-1 sm:grid-cols-2">
          {list(a, "Dalibnieki").map((p, i) => (
            <div key={i} className="text-xs flex gap-2">
              <span className="text-ink-400 w-24 shrink-0">{LOMA[text(p, "Loma")] || text(p, "Loma")}</span>
              <span className="text-ink-900">{text(p, "Nosaukums") || <i className="text-ink-500">{GRUPA[text(p, "Grupa")] || "persona"} (vārds nav saglabāts)</i>}
                {text(p, "Tips") && <span className="text-ink-400"> · {TIPS[text(p, "Tips")] || text(p, "Tips")}</span>}</span>
            </div>
          ))}
        </div>
      </div>

      {/* Apgalvojumi */}
      <div>
        <H hint="ko dokuments saka — katram ar citātu no dokumenta">Apgalvojumi</H>
        <div className="space-y-2">
          {claims.map((c, i) => {
            const [pl, pd] = PRED[text(c, "Predikats")] || [text(c, "Predikats"), ""];
            const [sl, sc, sd] = STAT[text(c, "Statuss")] || [text(c, "Statuss"), "bg-gray-100", ""];
            const nv = child(c, "Novertejums");
            const conf = nv?.getAttribute("parlieciba");
            const time = child(child(c, "Laiks"), "Datums");
            return (
              <div key={i} className="rounded border border-ink-100 p-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-mono text-ink-400">#{i + 1}</span>
                  <span className="font-medium text-ink-800" title={pd}>{pl}</span>
                  <Pill cls={sc} title={sd}>{text(c, "Statuss") === "secinats" ? "MI secinājums" : `${pName(text(c, "Apgalvo"))} ${sl}`}</Pill>
                  {time && <span className="text-ink-400">{time.textContent.trim()}</span>}
                  <span className="ml-auto text-[11px] text-ink-400">
                    {conf && `pārliecība ${Math.round(+conf * 100)}%`}{nv?.getAttribute("parbaudits") === "true" ? " · pārbaudīts" : " · nav pārbaudīts"}</span>
                </div>
                <div className="text-sm text-ink-900 mt-1">{text(c, "Vertiba")}</div>
                {list(c, "Pieradijumi").map((e, j) => (
                  <blockquote key={j} className="mt-1 border-l-2 border-ink-200 pl-2 text-xs text-ink-600 italic">
                    „{text(e, "Fragments")}”
                    <span className="not-italic text-ink-400"> — {e.getAttribute("lapa") ? `${e.getAttribute("lapa")}. lpp.` : ""}
                      {e.getAttribute("metode") === "precizs" ? " precīzs citāts" : e.getAttribute("metode") === "aptuvens" ? " aptuvens citāts" : ""}</span>
                  </blockquote>
                ))}
              </div>
            );
          })}
        </div>
      </div>

      {/* Pazīmes */}
      <div>
        <H hint="salīdzināmas vērtības visā valsts pārvaldē">Pazīmes</H>
        <dl className="grid grid-cols-[minmax(8rem,12rem)_1fr] gap-x-3 gap-y-1 text-xs">
          {list(a, "Pazimes").map((p, i) => {
            const [pl, vals] = PAZ[p.getAttribute("kods")] || [p.getAttribute("kods"), {}];
            return <Row key={i} k={pl} v={kids(p).filter((v) => v.localName === "Vertiba").map((v) => vals[v.textContent.trim()] || v.textContent.trim()).join(", ")} />;
          })}
        </dl>
      </div>

      {/* Nenoteiktības */}
      <div>
        <H hint="ko modelis nevarēja noteikt">Nenoteiktības</H>
        {unc.length ? unc.map((u, i) => <div key={i} className="text-xs text-amber-800">{text(u, "Lauks")}: {text(u, "Iemesls")}</div>)
          : <div className="text-xs text-ink-400">nav</div>}
      </div>

      {/* Izcelsme */}
      <div>
        <H hint="kā apraksts radīts">Izcelsme</H>
        <dl className="grid grid-cols-[minmax(8rem,12rem)_1fr] gap-x-3 gap-y-1 text-xs">
          <Row k="Ģenerēts" v={fmtDate(text(iz, "GeneretsUz"))} />
          <Row k="Ģenerators" v={text(iz, "Generators")} />
          <Row k="Process" v={text(iz, "ProcesaVersija")} />
          <Row k="Noteikumi" v={repo ? <a className="text-sky-700 hover:underline" target="_blank" rel="noreferrer" href={PG + repo}>{repo}</a> : "—"} />
          {ver && <Row k="Noteikumu versija" v={<span className="font-mono">{ver}</span>} />}
          <Row k="Modelis" v={text(iz, "Modelis")} />
          <Row k="Modelim nodots" v={IEVADE[text(iz, "Ievade")] || text(iz, "Ievade")} />
          <Row k="Pieejamība" v={PIEKL[child(a, "Piekluve")?.getAttribute("klase")] || child(a, "Piekluve")?.getAttribute("klase") || "—"} />
        </dl>
      </div>
    </div>
  );
}

// ── B. Metadati pa standarta blokiem ──
const LEAVES_1 = ["DokumentaID", "DokumentaDID"];
const LEAVES_2 = ["Virsraksts", "Apraksts", "DokumentaDatums", "RegistretsUz", "Valoda"];
const BLOKI = [
  [4, "Klasifikacija", "Klasifikācija (lietu nomenklatūra)"], [5, "Glabasana", "Glabāšana"], [6, "Arhivs", "Arhivēšana (LNA)"],
  [7, "Drosiba", "Drošība un piekļuve"], [8, "Saistibas", "Saistītie dokumenti"], [9, "Adresati", "Adresāti"],
  [10, "Datnes", "Datnes"], [11, "Izcelsme", "Izcelsme"], [12, "Paraksti", "Paraksti"], [14, "Paplasinajumi", "Paplašinājumi"],
];
function Leaves({ el, names }) {
  const items = names.map((n) => child(el, n)).filter(Boolean);
  return (
    <dl className="grid grid-cols-[minmax(8rem,12rem)_1fr] gap-x-3 gap-y-1 text-xs">
      {items.map((c, i) => <Row key={i} k={{ DokumentaID: "Dokumenta ID", DokumentaDID: "Dokumenta DID", Virsraksts: "Virsraksts", Apraksts: "Apraksts",
        DokumentaDatums: "Dokumenta datums", RegistretsUz: "Reģistrēts", Valoda: "Valoda" }[c.localName]} v={leafValue(c)} />)}
    </dl>
  );
}
const Empty = () => <div className="text-xs text-ink-400">nav aizpildīts</div>;

function Metadati({ root, d }) {
  const sys = child(root, "SistemasKonteksts");
  const org = child(root, "IpasniekaOrganizacija");
  const sec = (n, title, body) => <div className="border-t border-ink-100 pt-2"><H n={n}>{title}</H>{body}</div>;
  return (
    <div className="border rounded-lg p-4 bg-white space-y-2">
      <div className="flex flex-wrap items-baseline gap-2">
        <h4 className="font-semibold text-ink-900">Dokumenta metadati</h4>
        <span className="text-[11px] text-ink-400">metadati.xml · Dokumentu metadatu standarts {root.getAttribute("shemasVersija")} · izveidots {fmtDate(root.getAttribute("izveidotsUz") || "")}</span>
      </div>
      <div className="text-xs text-ink-500">
        Īpašnieks <b className="text-ink-700">{text(org, "OrgNosaukums")}</b> ({text(org, "OrgKods")}) · sistēma {[text(sys, "SistemasNosaukums"), text(sys, "SistemasInstance"), text(sys, "Vide")].filter(Boolean).join(" · ")}
      </div>
      {sec(1, "Identifikācija", <div className="space-y-2"><Leaves el={d} names={LEAVES_1} />
        {child(d, "ArejieIdentifikatori") && <Block el={child(d, "ArejieIdentifikatori")} depth={1} />}
        {child(d, "Versija") && <Block el={child(d, "Versija")} depth={1} />}</div>)}
      {sec(2, "Apraksts", <Leaves el={d} names={LEAVES_2} />)}
      {sec(3, "Dokumenta veids", child(d, "DokumentaVeids") ? <Block el={child(d, "DokumentaVeids")} /> : <Empty />)}
      {BLOKI.slice(0, 8).map(([n, name, title]) => <div key={n}>{sec(n, title, child(d, name) ? <Block el={child(d, name)} /> : <Empty />)}</div>)}
      {sec(12, "Paraksti", child(d, "Paraksti") ? <Block el={child(d, "Paraksti")} /> : <Empty />)}
      {sec(13, "Semantiskais kopsavilkums", <div className="text-xs text-ink-500">{child(d, "SemantiskaisKopsavilkums") ? "Parādīts augstāk — „Semantiskais apraksts”." : "nav"}</div>)}
      {sec(14, "Paplašinājumi", child(d, "Paplasinajumi") ? <Block el={child(d, "Paplasinajumi")} /> : <Empty />)}
    </div>
  );
}

export default function SatursTab({ docId, docUid, loadXml, reloadKey, children }) {
  const [xml, setXml] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => {
    setXml(null); setErr(null);
    loadXml().then(setXml).catch((e) => setErr(e.message || String(e)));
  }, [docId, reloadKey]);

  let root = null;
  if (xml) {
    const x = new DOMParser().parseFromString(xml, "application/xml");
    if (!x.getElementsByTagName("parsererror").length) root = x.documentElement;
  }
  const docs = root ? kids(root).filter((c) => c.localName === "Dokuments") : [];
  const d = docs.find((x) => text(x, "DokumentaID") === docUid) || docs[0];

  return (
    <div className="space-y-3">
      {err && <div className="text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded px-3 py-2">
        metadati.xml nav pieejams: {err}. Dokumenta pakotne vēl nav izveidota.</div>}
      {!xml && !err && <div className="text-xs text-ink-400">Nolasa metadati.xml…</div>}
      {d && child(d, "SemantiskaisKopsavilkums") && <Semantika sk={child(d, "SemantiskaisKopsavilkums")} />}
      {children}
      {d && <Metadati root={root} d={d} />}
      {root && (
        <details className="text-xs">
          <summary className="cursor-pointer text-ink-400 hover:text-ink-700">metadati.xml (neapstrādāts XML)</summary>
          <pre className="mt-2 p-2 bg-gray-50 rounded overflow-auto max-h-96 text-[11px]">{xml}</pre>
        </details>
      )}
    </div>
  );
}
