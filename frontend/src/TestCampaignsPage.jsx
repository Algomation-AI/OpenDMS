// Testu sērijas: testa iesniegumu kopas izpildes pret iestādes etalonu (ProcessGit).
// /testi                    — testu sērijas, progress laikā, izpilžu saraksts
// /testi/izpilde/<id>/<cilne> — vienas izpildes pārskats; katrai cilnei sava saite
import { useEffect, useState, useCallback } from "react";

const TABS = [
  ["kopsavilkums", "Kopsavilkums"],
  ["vienibas", "Struktūrvienība"],
  ["temas", "Tēmas"],
  ["prioritate", "Prioritāte"],
  ["iznakums", "Iznākums"],
  ["neatbilstibas", "Neatbilstības"],
  ["iesniegumi", "Visi iesniegumi"],
];
const METRICS = [
  ["vieniba", "Struktūrvienība", "#0d7c66"],
  ["temas", "Tēma (1. līmenis)", "#2563eb"],
  ["prioritate", "Prioritāte", "#b45309"],
  ["lieta", "Lieta (shēmas indekss)", "#7c3aed"],
  ["plusma", "Plūsma", "#0891b2"],
  ["atslegvardi", "Atslēgvārdi", "#be185d"],
];
const SCHEME_TABS = [
  ["kopsavilkums", "Kopsavilkums"],
  ["neatbilstibas", "Neatbilstības"],
  ["iesniegumi", "Visi dokumenti"],
];
const STATE_LV = { gaida: "gaida", ievada: "ievada datnes", apstrade: "apstrādā", pabeigts: "pabeigts", kluda: "kļūda" };
const OUTCOME_LV = {
  "uzsakt-parbaudi": "uzsākt pārbaudi", "virzit-izskatisanai": "virzīt izskatīšanai",
  "parsutit-citai-iestadei": "pārsūtīt citai iestādei", "atteikt": "atteikt", "manuala-izvertesana": "manuāla izvērtēšana",
};
const DEPT_LV = { ADM: "Administratīvā", BT: "Bērnu tiesību", DND: "Diskriminācijas novēršanas", PPT: "Pilsoniskās un politiskās tiesības", SEK: "Sociālās, ekonomiskās un kultūras tiesības" };
const short = (v) => String(v || "").replace(/^[0-9]{2}-[0-9]{4}\./, "");
const fmt = (d) => d ? new Date(d).toLocaleString("lv-LV", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
const docHref = (d) => "/documents/" + (d.uid || String(d.nr || d.id).replace(/\//g, "-"));
const isAdmin = (u) => ["superadmin", "admin"].includes(u?.role);

function Pct({ m, prev }) {
  if (!m || !m.n) return <span className="text-ink-300">—</span>;
  const d = prev && prev.n ? Math.round((m.proc - prev.proc) * 10) / 10 : null;
  return (<span className="tabular-nums">
    <span className="font-medium text-ink-900">{m.proc}%</span>
    <span className="text-ink-400 text-xs"> {m.ok}/{m.n}</span>
    {d !== null && d !== 0 && <span className={`ml-1 text-xs ${d > 0 ? "text-emerald-700" : "text-red-600"}`}>{d > 0 ? "▲" : "▼"}{Math.abs(d)}</span>}
  </span>);
}

function Mark({ v }) {
  if (v === true) return <span className="text-emerald-700" title="atbilst">✓</span>;
  if (v === false) return <span className="text-red-600 font-semibold" title="neatbilst">✗</span>;
  return <span className="text-ink-300" title="birojs nav norādījis">·</span>;
}

// Progress laikā: viena līnija katram rādītājam, x — izpildes pēc laika.
function ProgressChart({ runs }) {
  const pts = runs.filter((r) => r.stavoklis === "pabeigts" && r.kopsavilkums?.raditaji);
  if (pts.length < 2) return <p className="text-sm text-ink-400">Progresa līkne parādīsies pēc divām pabeigtām izpildēm.</p>;
  const W = 640, H = 200, L = 36, R = 12, T = 12, B = 28;
  const x = (i) => L + (i * (W - L - R)) / (pts.length - 1);
  const y = (p) => T + ((100 - p) * (H - T - B)) / 100;
  return (<figure>
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-3xl" role="img" aria-label="Atbilstības procents pa izpildēm">
      {[0, 25, 50, 75, 100].map((g) => (<g key={g}>
        <line x1={L} x2={W - R} y1={y(g)} y2={y(g)} stroke="#e5e7eb" />
        <text x={L - 6} y={y(g) + 4} fontSize="10" textAnchor="end" fill="#9ca3af">{g}%</text>
      </g>))}
      {pts.map((r, i) => <text key={r.id} x={x(i)} y={H - 8} fontSize="10" textAnchor="middle" fill="#6b7280">#{r.id}</text>)}
      {METRICS.map(([k, , c]) => {
        const vs = pts.map((r, i) => [i, r.kopsavilkums.raditaji[k]?.proc]).filter(([, v]) => v != null);
        return (<g key={k}>
          <polyline fill="none" stroke={c} strokeWidth="2" points={vs.map(([i, v]) => `${x(i)},${y(v)}`).join(" ")} />
          {vs.map(([i, v]) => <circle key={i} cx={x(i)} cy={y(v)} r="3" fill={c}><title>{`#${pts[i].id}: ${v}%`}</title></circle>)}
        </g>);
      })}
    </svg>
    <figcaption className="flex gap-4 text-xs text-ink-500 mt-1">
      {METRICS.map(([k, l, c]) => <span key={k} className="flex items-center gap-1"><span className="inline-block w-3 h-0.5" style={{ background: c }} />{l}</span>)}
    </figcaption>
  </figure>);
}

function NewCampaign({ api, notify, onDone }) {
  const [conns, setConns] = useState(null);
  const [f, setF] = useState({ nosaukums: "", apraksts: "", savienojums_id: "" });
  useEffect(() => { api("/testu-kampanas/savienojumi").then(setConns).catch((e) => notify(e.message, "error")); }, []);
  const save = async () => {
    try {
      await api("/testu-kampanas", { method: "POST", body: JSON.stringify({ ...f, savienojums_id: Number(f.savienojums_id) }) });
      notify("Testu sērija izveidota"); onDone();
    } catch (e) { notify(e.message, "error"); }
  };
  const field = "w-full text-sm px-3 py-1.5 border rounded-md";
  return (<div className="bg-white border rounded-lg p-4 mb-4 space-y-3">
    <h3 className="font-semibold">Jauna testu sērija</h3>
    <input className={field} placeholder="Nosaukums, piem. «Testa iesniegumi»" value={f.nosaukums} onChange={(e) => setF({ ...f, nosaukums: e.target.value })} />
    <textarea className={field} rows={2} placeholder="Apraksts — ko sērija pārbauda" value={f.apraksts} onChange={(e) => setF({ ...f, apraksts: e.target.value })} />
    <select className={field} value={f.savienojums_id} onChange={(e) => setF({ ...f, savienojums_id: e.target.value })}>
      <option value="">— testa datņu mape —</option>
      {(conns?.items || []).map((c) => <option key={c.id} value={c.id}>{c.name}{c.is_enabled ? "" : " (izslēgts)"}</option>)}
    </select>
    {conns && <p className="text-xs text-ink-500">Process: <code>{conns.pakete}</code>. Etalons: <code>tests/expected-results.json</code> šīs paketes ProcessGit repozitorijā.</p>}
    <div className="flex gap-2">
      <button disabled={!f.nosaukums.trim() || !f.savienojums_id} onClick={save} className="text-sm px-3 py-1.5 bg-emerald-600 text-white rounded-md disabled:opacity-40">Izveidot</button>
      <button onClick={onDone} className="text-sm px-3 py-1.5 border rounded-md">Atcelt</button>
    </div>
  </div>);
}

function Campaign({ k, api, notify, user, navigate, reload }) {
  const [note, setNote] = useState("");
  const [open, setOpen] = useState(false);
  const runs = k.skrejieni || [];
  const done = runs.filter((r) => r.stavoklis === "pabeigts");
  const historic = runs.length > 0 && runs.every((r) => r.vesturisks);
  const start = async () => {
    try {
      const r = await api(`/testu-kampanas/${k.id}/skrejieni`, { method: "POST", body: JSON.stringify({ piezime: note }) });
      notify(`Izpilde #${r.id} sākta`); setOpen(false); setNote(""); reload();
    } catch (e) { notify(e.message, "error"); }
  };
  const ordered = [...runs].reverse();
  return (<section className="bg-white border rounded-lg p-5 mb-5">
    <div className="flex items-start justify-between gap-4">
      <div>
        <h3 className="text-lg font-semibold text-ink-900">{k.nosaukums}</h3>
        {k.apraksts && <p className="text-sm text-ink-600 mt-0.5 max-w-3xl">{k.apraksts}</p>}
        <p className="text-xs text-ink-400 mt-1">Datnes: {k.savienojums || "—"} · Process: <code>{k.pakete}</code> · {runs.length} izpildes</p>
      </div>
      {isAdmin(user) && !historic && <button onClick={() => setOpen(!open)} className="shrink-0 text-sm px-3 py-1.5 bg-emerald-600 text-white rounded-md">▶ Jauna izpilde</button>}
    </div>
    {open && <div className="mt-3 p-3 bg-ink-50 rounded-md space-y-2">
      <p className="text-sm text-ink-600">Visas mapes datnes tiks ievadītas kā jauni testa iesniegumi; apstrāde ilgst ~30–40 min. Tiks pierakstīts MI modelis un paketes versija ProcessGit.</p>
      <input className="w-full text-sm px-3 py-1.5 border rounded-md" placeholder="Piezīme — kas mainīts kopš iepriekšējās izpildes" value={note} onChange={(e) => setNote(e.target.value)} />
      <button onClick={start} className="text-sm px-3 py-1.5 bg-emerald-600 text-white rounded-md">Sākt</button>
    </div>}
    <div className="mt-4"><ProgressChart runs={runs} /></div>
    <div className="mt-4 overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-ink-500 border-b">
          <th className="py-2 pr-3">Izpilde</th><th className="pr-3">Sākts</th><th className="pr-3">Piezīme</th>
          <th className="pr-3">Struktūrvienība</th><th className="pr-3">Tēma</th><th className="pr-3">Prioritāte</th>
          <th className="pr-3">Laiks (med.)</th><th className="pr-3">Modelis · versija</th><th>Stāvoklis</th>
        </tr></thead>
        <tbody>
          {ordered.map((r) => {
            const i = done.findIndex((x) => x.id === r.id);
            const prev = i > 0 ? done[i - 1].kopsavilkums?.raditaji : null;
            const ks = r.kopsavilkums || {}; const ra = ks.raditaji || {};
            const running = ["gaida", "ievada", "apstrade"].includes(r.stavoklis);
            return (<tr key={r.id} onClick={() => navigate(`/testi/izpilde/${r.id}`)} className="border-b last:border-0 hover:bg-ink-50 cursor-pointer align-top">
              <td className="py-2 pr-3 font-medium text-brand-700">#{r.id}{r.vesturisks && <span className="ml-1 text-2xs text-ink-400">vēsturisks</span>}</td>
              <td className="pr-3 whitespace-nowrap">{fmt(r.sakts || r.created_at)}</td>
              <td className="pr-3 text-ink-600 max-w-xs">{r.piezime || "—"}</td>
              <td className="pr-3"><Pct m={ra.vieniba} prev={prev?.vieniba} /></td>
              <td className="pr-3"><Pct m={ra.temas} prev={prev?.temas} /></td>
              <td className="pr-3"><Pct m={ra.prioritate} prev={prev?.prioritate} /></td>
              <td className="pr-3 tabular-nums">{ks.laiks ? `${ks.laiks.medianaMin} min` : "—"}</td>
              <td className="pr-3 text-xs text-ink-500">{r.modelis || "—"}<br /><code>{(r.pakete_commit || "").slice(0, 7) || "—"}</code></td>
              <td className="whitespace-nowrap">{running ? <span className="text-amber-700">{STATE_LV[r.stavoklis]} {ks.kopa ? `${ks.gatavi}/${ks.kopa}` : ""}</span>
                : r.stavoklis === "kluda" ? <span className="text-red-600" title={r.kluda}>kļūda</span> : <span className="text-ink-500">pabeigts</span>}</td>
            </tr>);
          })}
          {!runs.length && <tr><td colSpan={9} className="py-4 text-center text-ink-400">Vēl nav izpilžu</td></tr>}
        </tbody>
      </table>
    </div>
  </section>);
}

function CampaignList({ api, notify, user, navigate }) {
  const [data, setData] = useState(null);
  const [creating, setCreating] = useState(false);
  const load = useCallback(() => api("/testu-kampanas").then(setData).catch((e) => notify(e.message, "error")), []);
  useEffect(() => { load(); }, [load]);
  const running = (data?.items || []).some((k) => (k.skrejieni || []).some((r) => ["gaida", "ievada", "apstrade"].includes(r.stavoklis)));
  useEffect(() => { if (!running) return; const t = setInterval(load, 15000); return () => clearInterval(t); }, [running, load]);
  return (<div>
    <div className="flex items-center justify-between mb-1">
      <h2 className="text-xl font-bold">Testu sērijas</h2>
      {isAdmin(user) && !creating && <button onClick={() => setCreating(true)} className="text-sm px-3 py-1.5 border border-emerald-600 text-emerald-700 rounded-md">+ Jauna testu sērija</button>}
    </div>
    <p className="text-sm text-ink-500 mb-4 max-w-4xl">Katra izpilde ievada testa datņu kopu kā jaunus iesniegumus, gaida, līdz process tos izvirza izskatīšanai, un salīdzina rezultātu ar iestādes norādītajām vērtībām (etalons ProcessGit). Testa dokumenti dokumentu sarakstā un darba sarakstos pēc noklusējuma nerādās.</p>
    {creating && <NewCampaign api={api} notify={notify} onDone={() => { setCreating(false); load(); }} />}
    <button onClick={() => navigate("/testi/modeli")} className="mb-5 w-full max-w-4xl text-left bg-white border rounded-lg p-4 hover:border-emerald-500">
      <div className="font-semibold text-ink-900">Modeļu salīdzinājums: Tet un Claude →</div>
      <div className="text-sm text-ink-500">Tie paši pieprasījumi abiem modeļiem: precizitāte, ātrums, uzticamība un latviešu valodas kvalitāte.</div>
    </button>
    {!data ? <p className="text-sm text-ink-400">Ielādē…</p> : data.items.map((k) => <Campaign key={k.id} k={k} api={api} notify={notify} user={user} navigate={navigate} reload={load} />)}
    {data && !data.items.length && <p className="text-sm text-ink-400">Vēl nav testu sēriju.</p>}
  </div>);
}

// ── izpildes pārskats ──

function Stat({ label, m, prev, hint }) {
  return (<div className="bg-white border rounded-lg p-4">
    <div className="text-xs text-ink-500">{label}</div>
    <div className="text-2xl mt-1">{m?.n ? <Pct m={m} prev={prev} /> : <span className="text-ink-300">—</span>}</div>
    {hint && <div className="text-2xs text-ink-400 mt-1">{hint}</div>}
  </div>);
}

function Bars({ rows, prev }) {
  return (<table className="w-full text-sm max-w-3xl">
    <tbody>{Object.entries(rows || {}).map(([k, v]) => (<tr key={k} className="border-b last:border-0">
      <td className="py-2 pr-3 w-64">{DEPT_LV[k] ? <><b>{k}</b> <span className="text-ink-500">{DEPT_LV[k]}</span></> : k}</td>
      <td className="pr-3 w-64"><div className="h-2 bg-ink-100 rounded"><div className="h-2 rounded bg-emerald-600" style={{ width: `${v.proc || 0}%` }} /></div></td>
      <td className="whitespace-nowrap"><Pct m={v} prev={prev?.[k]} /></td>
    </tr>))}</tbody>
  </table>);
}

function LetterTable({ rows, cols, prevBad }) {
  return (<div className="overflow-x-auto"><table className="w-full text-sm">
    <thead><tr className="text-left text-xs text-ink-500 border-b">
      <th className="py-2 pr-3">Gadījums</th><th className="pr-3">Dokuments</th>
      {cols.includes("vieniba") && <><th className="pr-3">Iestāde</th><th className="pr-3">MI</th><th className="pr-2"></th></>}
      {cols.includes("temas") && <><th className="pr-3">Iestādes tēmas</th><th className="pr-3">MI kodi</th><th className="pr-2"></th></>}
      {cols.includes("prioritate") && <><th className="pr-3">Prior. iestāde</th><th className="pr-3">MI</th><th className="pr-2"></th></>}
      {cols.includes("iznakums") && <><th className="pr-3">Iestādes iznākums / gadījums</th><th className="pr-3">Virzības iznākums</th><th className="pr-3">Analīzes iznākums</th></>}
      {cols.includes("atzime") && <th className="pr-3">Iestādes atzīme</th>}
      <th className="pr-2">Izmaiņa</th>
    </tr></thead>
    <tbody>{rows.map((r) => {
      const b = r.birojs || {}, m = r.mi || {}, a = r.atbilst || {};
      const pb = prevBad ? prevBad[r.gadijums] : undefined;
      const now = (r.neatbilst || []).length;
      const ch = pb === undefined || !r.gadijums ? null : (pb?.length || 0) > now ? "uzlabojās" : (pb?.length || 0) < now ? "pasliktinājās" : null;
      return (<tr key={r.dokuments.id} className="border-b last:border-0 align-top">
        <td className="py-1.5 pr-3 whitespace-nowrap">{r.gadijums || <span className="text-ink-400">bez etalona</span>}<div className="text-2xs text-ink-400">{b.nr}</div></td>
        <td className="pr-3 whitespace-nowrap"><a href={docHref(r.dokuments)} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{r.dokuments.nr || r.dokuments.id}</a>
          {!r.gatavs && <div className="text-2xs text-amber-700">nav gatavs</div>}</td>
        {cols.includes("vieniba") && <><td className="pr-3">{short(b.vieniba)}</td><td className="pr-3">{short(m.vieniba)}</td><td className="pr-2"><Mark v={a.vieniba} /></td></>}
        {cols.includes("temas") && <><td className="pr-3 text-xs">{(b.temas || []).join(", ") || "—"}{b.temuKodi && <div className="text-2xs text-ink-400">{b.temuKodi}</div>}</td>
          <td className="pr-3 text-xs">{(m.kodi || []).join(", ") || "—"}</td><td className="pr-2"><Mark v={a.temas} /></td></>}
        {cols.includes("prioritate") && <><td className="pr-3">{b.prioritate || "—"}</td><td className="pr-3">{m.prioritate || "—"}</td><td className="pr-2"><Mark v={a.prioritate} /></td></>}
        {cols.includes("iznakums") && <><td className="pr-3 text-xs">{b.iznakums || "—"}{b.gadijums && <div className="text-2xs text-ink-400">{b.gadijums}</div>}</td>
          <td className="pr-3 text-xs">{OUTCOME_LV[m.iznakums] || m.iznakums || "—"}</td>
          <td className="pr-3 text-xs">{r.analize ? (r.analize.stavoklis === "gatavs"
            ? <><a href={docHref(r.dokuments) + "#analize"} target="_blank" rel="noreferrer" className={`hover:underline ${r.analize.iznakums === m.iznakums ? "text-ink-800" : "text-amber-700"}`}>{OUTCOME_LV[r.analize.iznakums] || r.analize.iznakums || "—"}</a>
                <div className="text-2xs text-ink-400">{r.analize.atsauces} atsauces{r.analize.noraiditas ? ` · ${r.analize.noraiditas} noraidītas` : ""}</div></>
            : <span className={r.analize.stavoklis === "kluda" ? "text-red-600" : "text-ink-400"} title={r.analize.kluda || ""}>{r.analize.stavoklis === "kluda" ? "kļūda" : "notiek"}</span>) : "—"}</td></>}
        {cols.includes("atzime") && <td className="pr-3 text-xs text-ink-600 max-w-md">{b.atzime || "—"}</td>}
        <td className="pr-2 text-xs whitespace-nowrap">{ch === "uzlabojās" ? <span className="text-emerald-700">▲ uzlabojās</span> : ch === "pasliktinājās" ? <span className="text-red-600">▼ pasliktinājās</span> : ""}</td>
      </tr>);
    })}</tbody>
  </table></div>);
}

// DVS format: expected result (Nb document) next to the system's result for every field.
function SchemeTable({ rows, prevBad }) {
  const cell = (exp, got, ok, title) => (<td className="pr-3 py-1.5 align-top">
    <div className="text-xs text-ink-500">{exp || "—"}</div>
    <div className="text-xs"><span className="text-ink-900">{got || "—"}</span> <Mark v={ok} /></div>
    {title && <div className="text-2xs text-ink-400">{title}</div>}</td>);
  return (<div className="overflow-x-auto"><table className="w-full text-sm">
    <thead><tr className="text-left text-xs text-ink-500 border-b">
      <th className="py-2 pr-3">Gadījums</th><th className="pr-3">Dokuments</th>
      <th className="pr-3">Lieta<div className="font-normal">sagaidāmā / sistēma</div></th>
      <th className="pr-3">Struktūrvienība</th><th className="pr-3">Plūsma · loma</th>
      <th className="pr-3">Atslēgvārdi</th><th className="pr-3">Dokumenta veids</th><th className="pr-3">Statusu pāreja (sagaidāmā)</th>
      <th className="pr-2">Izmaiņa</th>
    </tr></thead>
    <tbody>{rows.map((r) => {
      const b = r.birojs || {}, m = r.mi || {}, a = r.atbilst || {};
      const pb = prevBad ? prevBad[r.gadijums] : undefined;
      const now = (r.neatbilst || []).length;
      const ch = pb === undefined || !r.gadijums ? null : (pb?.length || 0) > now ? "uzlabojās" : (pb?.length || 0) < now ? "pasliktinājās" : null;
      const kw = b.atslegvardi || [], kf = b.atslegvardiAtrasti || [];
      return (<tr key={r.dokuments.id} className="border-b last:border-0 align-top">
        <td className="py-1.5 pr-3 whitespace-nowrap">{r.gadijums || <span className="text-ink-400">bez etalona</span>}
          <div className="text-2xs text-ink-400">{b.nr}{b.avots ? ` · ${b.avots}` : ""}</div></td>
        <td className="py-1.5 pr-3 whitespace-nowrap"><a href={docHref(r.dokuments)} target="_blank" rel="noreferrer" className="text-brand-700 hover:underline">{r.dokuments.nr || r.dokuments.id}</a>
          {!r.gatavs && <div className="text-2xs text-amber-700">nav gatavs</div>}</td>
        {cell(b.lieta, m.lieta, a.lieta, a.lieta === false && a.sadala ? "sadaļa sakrīt" : null)}
        {cell(b.vieniba, m.nodala || m.vieniba, a.vieniba, b.vienibasKods ? null : "nav vienību sarakstā — nevērtē")}
        {cell([b.iznakums, b.loma].filter(Boolean).join(" · "), [m.plusma, m.loma].filter(Boolean).join(" · "),
              a.loma === false || a.plusma === false ? false : (a.plusma ?? a.loma), b.plusma ? null : "nevērtē")}
        <td className="pr-3 py-1.5 align-top text-xs max-w-xs">{kw.length ? <>
          <div><span className="tabular-nums">{kf.length}/{kw.length}</span> <Mark v={a.atslegvardi} /></div>
          <div className="text-2xs">{kw.map((k) => <span key={k} className={kf.includes(k) ? "text-emerald-700" : "text-ink-400 line-through"}>{k}; </span>)}</div></> : "—"}</td>
        <td className="pr-3 py-1.5 align-top text-xs max-w-xs"><div className="text-ink-500">{b.veids || "—"}</div><div>{m.veids || "—"}</div></td>
        <td className="pr-3 py-1.5 align-top text-xs">{b.statusuPareja || "—"}</td>
        <td className="pr-2 text-xs whitespace-nowrap">{ch === "uzlabojās" ? <span className="text-emerald-700">▲ uzlabojās</span> : ch === "pasliktinājās" ? <span className="text-red-600">▼ pasliktinājās</span> : ""}</td>
      </tr>);
    })}</tbody>
  </table></div>);
}

function Rules({ v }) {
  if (!v) return null;
  if (typeof v === "string") return <div className="text-xs text-ink-500">{v}</div>;
  return (<ul className="text-xs text-ink-500 list-disc ml-4">{Object.entries(v).map(([k, t]) => <li key={k}><b>{k}</b>: {t}</li>)}</ul>);
}

function RunReport({ id, tab, api, notify, user, navigate }) {
  const [r, setR] = useState(null);
  const load = useCallback(() => api(`/testu-kampanas/skrejieni/${id}`).then(setR).catch((e) => notify(e.message, "error")), [id]);
  useEffect(() => { load(); }, [load]);
  const running = r && ["gaida", "ievada", "apstrade"].includes(r.stavoklis);
  useEffect(() => { if (!running) return; const t = setInterval(load, 15000); return () => clearInterval(t); }, [running, load]);
  if (!r) return <p className="text-sm text-ink-400">Ielādē…</p>;
  const ks = r.kopsavilkums || {}, ra = ks.raditaji || {};
  const pk = r.ieprieks?.kopsavilkums || {}, pra = pk.raditaji || {};
  const rows = r.rezultati || [];
  const scheme = !!ra.lieta || rows.some((x) => x.birojs && "lieta" in x.birojs);
  const tabs = scheme ? SCHEME_TABS : TABS;
  const cur = tabs.some(([k]) => k === tab) ? tab : "kopsavilkums";
  const link = `${window.location.origin}/testi/izpilde/${r.id}/${cur}`;
  const copy = () => { navigator.clipboard?.writeText(link).then(() => notify("Saite nokopēta")).catch(() => notify(link)); };
  const rescore = async () => { try { await api(`/testu-kampanas/skrejieni/${r.id}/parvertet`, { method: "POST" }); notify("Pārvērtēts"); load(); } catch (e) { notify(e.message, "error"); } };
  const bad = rows.filter((x) => (x.neatbilst || []).length);
  return (<div>
    <div className="mb-3"><button onClick={() => navigate("/testi")} className="text-sm text-emerald-700 hover:underline">← Testu sērijas</button></div>
    <div className="flex items-start justify-between gap-4 mb-1">
      <div>
        <h2 className="text-xl font-bold">Izpilde #{r.id} <span className="font-normal text-ink-500">· {r.kampana.nosaukums}</span></h2>
        <p className="text-sm text-ink-500 mt-0.5">{fmt(r.sakts || r.created_at)}{r.pabeigts ? ` – ${fmt(r.pabeigts)}` : ""} · {r.dokumenti} iesniegumi · {STATE_LV[r.stavoklis] || r.stavoklis}{r.vesturisks ? " · vēsturisks" : ""}</p>
      </div>
      <div className="flex gap-2 shrink-0">
        <button onClick={copy} className="text-sm px-3 py-1.5 border rounded-md">🔗 Kopēt saiti</button>
        {isAdmin(user) && !running && <button onClick={rescore} className="text-sm px-3 py-1.5 border rounded-md" title="Salīdzina vēlreiz ar saglabāto etalonu un dokumentu pašreizējo rezultātu">Pārvērtēt</button>}
      </div>
    </div>
    <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-0.5 text-sm my-3">
      <dt className="text-ink-500">Piezīme</dt><dd>{r.piezime || "—"}</dd>
      <dt className="text-ink-500">MI modelis</dt><dd>{r.modelis || "—"}</dd>
      <dt className="text-ink-500">Process</dt><dd><code>{r.pakete}</code>{r.pakete_commit && <> · ProcessGit <code>{r.pakete_commit.slice(0, 10)}</code></>}</dd>
      <dt className="text-ink-500">Etalons</dt><dd>{r.etalons?._avots || "—"}<Rules v={r.etalons?._salidzinasana} />
        {(r.etalons?._pretrunas || []).length > 0 && <div className="mt-1 text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2">
          <b>Pretrunas etalonā (jāprecizē ar iestādi):</b><ul className="list-disc ml-4">{r.etalons._pretrunas.map((p, i) => <li key={i}>{p}</li>)}</ul></div>}</dd>
      {r.ieprieks && <><dt className="text-ink-500">Salīdzināts ar</dt><dd><button onClick={() => navigate(`/testi/izpilde/${r.ieprieks.id}`)} className="text-brand-700 hover:underline">izpildi #{r.ieprieks.id}</button></dd></>}
      {r.kluda && <><dt className="text-red-600">Kļūda</dt><dd className="text-red-600">{r.kluda}</dd></>}
    </dl>
    {running && <div className="my-4 p-3 bg-amber-50 border border-amber-200 rounded-md text-sm">
      Notiek apstrāde: {ks.gatavi ?? 0} no {ks.kopa ?? r.dokumenti} iesniegumiem gatavi. Pārskats atjaunojas ik pēc 15 s.
      <div className="h-2 mt-2 bg-amber-100 rounded"><div className="h-2 bg-amber-500 rounded" style={{ width: `${ks.kopa ? (100 * ks.gatavi) / ks.kopa : 0}%` }} /></div>
    </div>}
    {!running && <>
      <nav className="flex gap-1 border-b mb-4 mt-2 overflow-x-auto">
        {tabs.map(([k, l]) => (<button key={k} onClick={() => navigate(`/testi/izpilde/${r.id}/${k}`)}
          className={`px-3 py-2 text-sm whitespace-nowrap border-b-2 -mb-px ${cur === k ? "border-emerald-600 text-emerald-700 font-medium" : "border-transparent text-ink-500 hover:text-ink-800"}`}>
          {l}{k === "neatbilstibas" && ks.neatbilstibas ? ` (${ks.neatbilstibas})` : ""}</button>))}
      </nav>
      {cur === "kopsavilkums" && <div>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 mb-4">
          {ra.lieta ? <>
            <Stat label="Lieta sakrīt" m={ra.lieta} prev={pra.lieta} hint="precīzs klasifikācijas shēmas indekss" />
            <Stat label="Shēmas sadaļa sakrīt" m={ra.sadala} prev={pra.sadala} hint="pirmais shēmas līmenis (piem. I1, P-1)" />
            <Stat label="Struktūrvienība sakrīt" m={ra.vieniba} prev={pra.vieniba} hint="tikai kur gaidāmā vienība ir shēmas vienību sarakstā" />
            <Stat label="Plūsma sakrīt" m={ra.plusma} prev={pra.plusma} hint="kur iestāde norādījusi izpildi" />
            <Stat label="Loma sakrīt" m={ra.loma} prev={pra.loma} hint="'Nodot sektora atbildīgajam' → struktūrvienības atbildīgais" />
            <Stat label="Atslēgvārdi atrasti" m={ra.atslegvardi} prev={pra.atslegvardi} hint="vismaz puse iestādes atslēgvārdu ir sistēmas semantikā" />
          </> : <>
          <Stat label="Struktūrvienība sakrīt" m={ra.vieniba} prev={pra.vieniba} hint="precīza sakritība ar iestādes vienību" />
          <Stat label="Tēma sakrīt" m={ra.temas} prev={pra.temas} hint="vismaz viens 1. līmeņa kods, kur iestāde norādījis tēmas" />
          <Stat label="Prioritāte sakrīt" m={ra.prioritate} prev={pra.prioritate} hint="tikai kur iestāde norādījis" />
          </>}
          <div className="bg-white border rounded-lg p-4"><div className="text-xs text-ink-500">Laiks līdz izskatīšanai</div>
            <div className="text-2xl mt-1 tabular-nums">{ks.laiks ? `${ks.laiks.medianaMin} min` : "—"}</div>
            <div className="text-2xs text-ink-400 mt-1">mediāna; ilgākais {ks.laiks?.maxMin ?? "—"} min · gatavi {ks.gatavi}/{ks.kopa}</div></div>
        </div>
        {ks.analize && <div className="mb-5">
          <h4 className="font-semibold text-sm mb-2">Juridiskā analīze (CorpusX)</h4>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <div className="bg-white border rounded-lg p-4"><div className="text-xs text-ink-500">Sagatavotas</div>
              <div className="text-2xl mt-1 tabular-nums">{ks.analize.gatavas}<span className="text-sm text-ink-400"> / {ks.kopa}</span></div>
              <div className="text-2xs text-ink-400 mt-1">{ks.analize.kludas ? `${ks.analize.kludas} kļūdas · ` : ""}{ks.analize.nav ? `${ks.analize.nav} nav sāktas` : ""}</div></div>
            <div className="bg-white border rounded-lg p-4"><div className="text-xs text-ink-500">Pārbaudītas atsauces</div>
              <div className="text-2xl mt-1 tabular-nums">{ks.analize.atsauces}</div>
              <div className="text-2xs text-ink-400 mt-1">vidēji {ks.analize.gatavas ? Math.round(10 * ks.analize.atsauces / ks.analize.gatavas) / 10 : "—"} uz iesniegumu · noraidītas {ks.analize.noraiditas}</div></div>
            <Stat label="Iznākums sakrīt ar virzību" m={ks.analize.sakritVirzibai} prev={pk.analize?.sakritVirzibai} hint="analīzes ieteiktais iznākums = virzības priekšlikums" />
            <div className="bg-white border rounded-lg p-4"><div className="text-xs text-ink-500">Analīzes laiks</div>
              <div className="text-2xl mt-1 tabular-nums">{ks.analize.laiksMin ? `${ks.analize.laiksMin.mediana} min` : "—"}</div>
              <div className="text-2xs text-ink-400 mt-1">mediāna; ilgākā {ks.analize.laiksMin?.max ?? "—"} min</div></div>
          </div>
        </div>}
        <h4 className="font-semibold text-sm mb-2">{scheme ? "Lieta sakrīt — pēc iestādes norādītās struktūrvienības" : "Pēc iestādes struktūrvienības"}</h4>
        <Bars rows={ks.pecNodalas} prev={pk.pecNodalas} />
        {ks.pecGadijuma && Object.keys(ks.pecGadijuma).length > 1 && <><h4 className="font-semibold text-sm mt-5 mb-2">Pēc gadījuma veida (iestādes atzīme)</h4><Bars rows={ks.pecGadijuma} prev={pk.pecGadijuma} /></>}
        {ks.bezEtalona > 0 && <p className="text-xs text-ink-500 mt-4">{ks.bezEtalona} iesniegumiem etalonā nav atbilstoša gadījuma (datnes kontrolsumma nav zināma).</p>}
      </div>}
      {cur === "vienibas" && <div>
        <h4 className="font-semibold text-sm mb-2">Sajaukšanas tabula: rinda — iestādes vienība, kolonna — MI izvēle</h4>
        {(() => { const cols = [...new Set(Object.values(ks.matrica || {}).flatMap((o) => Object.keys(o)))].sort();
          return (<table className="text-sm mb-5"><thead><tr><th></th>{cols.map((c) => <th key={c} className="px-3 py-1 text-xs text-ink-500">{c}</th>)}</tr></thead>
            <tbody>{Object.entries(ks.matrica || {}).map(([k, o]) => (<tr key={k} className="border-t">
              <th className="pr-3 py-1 text-left">{k}</th>
              {cols.map((c) => <td key={c} className={`px-3 py-1 text-center tabular-nums ${o[c] ? (c === k ? "bg-emerald-50 text-emerald-800 font-medium" : "bg-red-50 text-red-700") : "text-ink-300"}`}>{o[c] || "·"}</td>)}
            </tr>))}</tbody></table>); })()}
        <LetterTable rows={rows} cols={["vieniba"]} prevBad={r.ieprieks?.neatbilst} />
      </div>}
      {cur === "temas" && <LetterTable rows={rows.filter((x) => x.birojs?.temas?.length)} cols={["temas"]} prevBad={r.ieprieks?.neatbilst} />}
      {cur === "prioritate" && <LetterTable rows={rows.filter((x) => x.birojs?.prioritate)} cols={["prioritate"]} prevBad={r.ieprieks?.neatbilst} />}
      {cur === "iznakums" && <div>
        <h4 className="font-semibold text-sm mb-2">Virzības ieteiktie iznākumi</h4>
        <table className="text-sm mb-5"><tbody>{Object.entries(ks.iznakumi || {}).map(([k, v]) => <tr key={k}><td className="pr-4 py-0.5">{OUTCOME_LV[k] || k}</td><td className="tabular-nums">{v}</td></tr>)}</tbody></table>
        {ks.analize?.iznakumi && <><h4 className="font-semibold text-sm mb-2">Juridiskās analīzes ieteiktie iznākumi</h4>
          <table className="text-sm mb-5"><tbody>{Object.entries(ks.analize.iznakumi).map(([k, v]) => <tr key={k}><td className="pr-4 py-0.5">{OUTCOME_LV[k] || k}</td><td className="tabular-nums">{v}</td></tr>)}</tbody></table></>}
        <p className="text-xs text-ink-500 mb-2">Iestāde iznākumu norādījis tikai dažiem iesniegumiem brīvā tekstā, tāpēc tas netiek skaitīts procentos — salīdziniet blakus. Pilnais saraksts — cilnē «Visi iesniegumi».</p>
        <LetterTable rows={rows.filter((x) => x.birojs?.iznakums || x.birojs?.gadijums)} cols={["iznakums", "atzime"]} prevBad={r.ieprieks?.neatbilst} />
      </div>}
      {scheme && cur === "neatbilstibas" && (bad.length ? <SchemeTable rows={bad} prevBad={r.ieprieks?.neatbilst} /> : <p className="text-sm text-ink-500">Neatbilstību nav.</p>)}
      {scheme && cur === "iesniegumi" && <SchemeTable rows={rows} prevBad={r.ieprieks?.neatbilst} />}
      {!scheme && cur === "neatbilstibas" && (bad.length ? <LetterTable rows={bad} cols={["vieniba", "temas", "prioritate"]} prevBad={r.ieprieks?.neatbilst} />
        : <p className="text-sm text-ink-500">Neatbilstību nav.</p>)}
      {!scheme && cur === "iesniegumi" && <LetterTable rows={rows} cols={["vieniba", "temas", "prioritate", "iznakums"]} prevBad={r.ieprieks?.neatbilst} />}
    </>}
  </div>);
}

const MODEL_LV = { "lab-sovereign": "Tet · Gemma 4 31B", "lab-claude": "Claude Sonnet 5.5" };
const MODEL_ORDER = ["lab-sovereign", "lab-claude"];

function ModelComparison({ api, navigate }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);
  useEffect(() => { api("/testu-kampanas/modelu-salidzinajums").then(setD).catch((e) => setErr(e.message)); }, []);
  const back = <button onClick={() => navigate("/testi")} className="text-sm text-emerald-700 mb-3">← Testu sērijas</button>;
  if (err) return <div>{back}<p className="text-sm text-red-600">{err}</p></div>;
  if (!d) return <div>{back}<p className="text-sm text-ink-400">Ielādē…</p></div>;
  if (!d.dati) return <div>{back}<p className="text-sm text-ink-500">Salīdzinājums vēl nav veikts.</p></div>;
  const x = d.dati, M = x.modeli || {};
  const ms = MODEL_ORDER.filter((m) => M[m]);
  const pct = (a, n) => n ? `${a} no ${n} (${Math.round(100 * a / n)} %)` : "—";
  const rows = [
    ["Pieprasījumi", (m) => M[m].zvani],
    ["Kļūdas un noildzes", (m) => M[m].kludas],
    ["Derīga JSON atbilde", (m) => pct(M[m].derigsJSON, M[m].zvani)],
    ["Atbilde nogriezta (tokenu limits)", (m) => M[m].nogriezts],
    ["Atbildes laiks, mediāna", (m) => M[m].laiksMedS != null ? `${String(M[m].laiksMedS).replace(".", ",")} s` : "—"],
    ["Atbildes laiks, 90 % pieprasījumu līdz", (m) => M[m].laiksP90S != null ? `${String(M[m].laiksP90S).replace(".", ",")} s` : "—"],
    ["Ģenerēšanas ātrums (tokeni/s, mediāna)", (m) => M[m].tokeniSek != null ? String(M[m].tokeniSek).replace(".", ",") : "—"],
    ["Galvenā tēma sakrīt ar iestādes (1. līmenis)", (m) => pct(M[m].temaSakrit, M[m].temaN)],
    ["Atsauces ārpus dotā CorpusX saraksta", (m) => `${M[m].atsaucesArpusIevades} no ${M[m].atsauces}`],
    ["Valodas kļūdas uz 100 vārdiem", (m) => M[m].valoda ? `${String(M[m].valoda.uz100vardiem).replace(".", ",")} (${M[m].valoda.kludas} kļūdas, ${M[m].valoda.vardi} vārdi)` : "—"],
  ];
  return (<div className="max-w-5xl">
    {back}
    <h2 className="text-xl font-bold">{d.nosaukums || "Modeļu salīdzinājums"}</h2>
    <p className="text-sm text-ink-500 mt-1 mb-4">{x.apraksts}</p>
    <div className="bg-white border rounded-lg p-4 mb-5 overflow-x-auto">
      <table className="w-full text-sm"><thead><tr className="text-left text-ink-500 border-b">
        <th className="py-2 pr-4">Rādītājs</th>{ms.map((m) => <th key={m} className="py-2 pr-4">{MODEL_LV[m] || m}</th>)}</tr></thead>
        <tbody>{rows.map(([t, f]) => <tr key={t} className="border-b last:border-0"><td className="py-1.5 pr-4 text-ink-700">{t}</td>
          {ms.map((m) => <td key={m} className="py-1.5 pr-4 tabular-nums">{f(m)}</td>)}</tr>)}</tbody></table>
      <p className="text-xs text-ink-500 mt-3">Abi modeļi vienādi ieteica galveno tēmu {x.klasSakrit} no {(x.klasifikacija || []).length} iesniegumiem un iznākumu {x.iznSakrit} no {x.iznN}.</p>
    </div>
    {(x.secinajumi || []).length > 0 && <div className="bg-white border rounded-lg p-4 mb-5">
      <h3 className="font-semibold mb-2">Secinājumi</h3>
      <ul className="list-disc pl-5 text-sm space-y-1">{x.secinajumi.map((t, i) => <li key={i}>{t}</li>)}</ul></div>}
    {x.aizklasana && <div className="bg-white border rounded-lg p-4 mb-5 overflow-x-auto">
      <h3 className="font-semibold mb-1">Personas datu aizklāšana (Tet)</h3>
      <p className="text-sm text-ink-600 mb-3">{x.aizklasana.apraksts}</p>
      <table className="w-full text-sm mb-4"><thead><tr className="text-left text-ink-500 border-b">
        <th className="py-2 pr-4">Ko pārbaudīja</th><th className="py-2 pr-4">Oriģinālā</th><th className="py-2 pr-4">Palika pēc aizklāšanas</th></tr></thead>
        <tbody>{(x.aizklasana.rindas || []).map((r, i) => <tr key={i} className="border-b last:border-0">
          <td className="py-1.5 pr-4 text-ink-700">{r[0]}</td><td className="py-1.5 pr-4 tabular-nums">{r[1]}</td><td className="py-1.5 pr-4 tabular-nums">{r[2]}</td></tr>)}</tbody></table>
      {(x.aizklasana.iesniegumi || []).length > 0 && <table className="w-full text-sm mb-4"><thead><tr className="text-left text-ink-500 border-b">
        <th className="py-2 pr-3">Dokuments</th><th className="pr-3">Rakstzīmes</th><th className="pr-3">Daļas</th><th className="pr-3">Aizklāts</th><th className="pr-3">Birkas</th><th className="pr-3">Teksts saglabāts</th><th className="pr-3">Laiks</th></tr></thead>
        <tbody>{x.aizklasana.iesniegumi.map((r) => <tr key={r.doc} className="border-b last:border-0">
          <td className="py-1.5 pr-3"><button className="text-emerald-700 underline" onClick={() => navigate(`/documents/${r.doc}`)}>{(x.numuri || {})[r.doc] || r.doc}</button></td>
          <td className="pr-3 tabular-nums">{r.zimes}</td><td className="pr-3 tabular-nums">{r.dalas}</td>
          <td className={"pr-3 " + (r.maskets ? "text-emerald-700" : "text-red-600")}>{r.maskets ? "jā" : "nē"}</td>
          <td className="pr-3 tabular-nums">{r.birkas}</td><td className="pr-3 tabular-nums">{r.saglabats}</td><td className="pr-3 tabular-nums">{r.sek} s</td></tr>)}</tbody></table>}
      {(x.aizklasana.labojumi || []).length > 0 && <><h4 className="font-semibold text-sm mb-1">Atrastās problēmas un labojumi</h4>
        <ul className="list-disc pl-5 text-sm space-y-1 mb-3">{x.aizklasana.labojumi.map((t, i) => <li key={i}>{t}</li>)}</ul></>}
      {(x.aizklasana.ierobezojumi || []).length > 0 && <><h4 className="font-semibold text-sm mb-1">Ierobežojumi</h4>
        <ul className="list-disc pl-5 text-sm space-y-1 text-ink-600">{x.aizklasana.ierobezojumi.map((t, i) => <li key={i}>{t}</li>)}</ul></>}
    </div>}
    <div className="bg-white border rounded-lg p-4 mb-5 overflow-x-auto">
      <h3 className="font-semibold mb-2">Pa iesniegumiem</h3>
      <table className="w-full text-sm"><thead><tr className="text-left text-ink-500 border-b">
        <th className="py-2 pr-3">Dokuments</th><th className="pr-3">Iestādes tēmas</th>
        {ms.map((m) => <th key={m} className="pr-3">{MODEL_LV[m]}: tēma</th>)}
        {ms.map((m) => <th key={m + "i"} className="pr-3">{MODEL_LV[m]}: iznākums</th>)}</tr></thead>
        <tbody>{(x.klasifikacija || []).map((r) => <tr key={r.doc} className="border-b last:border-0">
          <td className="py-1.5 pr-3"><button className="text-emerald-700 underline" onClick={() => navigate(`/documents/${r.doc}`)}>{(x.numuri || {})[r.doc] || r.doc}</button></td>
          <td className="pr-3">{r.etalons ? r.etalons.join(", ") : "—"}</td>
          {ms.map((m) => <td key={m} className={"pr-3 " + (r[m + "_ok"] === true ? "text-emerald-700" : r[m + "_ok"] === false ? "text-red-600" : "")}>{r[m] || "—"}</td>)}
          {ms.map((m) => <td key={m + "i"} className="pr-3">{OUTCOME_LV[((x.iznakumi || {})[r.doc] || {})[m]] || ((x.iznakumi || {})[r.doc] || {})[m] || "—"}</td>)}
        </tr>)}</tbody></table>
    </div>
    <div className="bg-white border rounded-lg p-4 mb-5">
      <h3 className="font-semibold mb-2">Valodas kļūdu piemēri</h3>
      {ms.map((m) => <div key={m} className="mb-3"><div className="text-sm font-medium">{MODEL_LV[m]}</div>
        {((M[m].valoda || {}).piemeri || []).length ? <ul className="text-sm list-disc pl-5">{M[m].valoda.piemeri.map((e, i) =>
          <li key={i}><span className="text-red-700">„{e.citats}”</span> → „{e.labojums}”</li>)}</ul>
          : <p className="text-sm text-ink-500">Kļūdas nav atrastas.</p>}</div>)}
    </div>
    <p className="text-xs text-ink-400">{x.metode}</p>
  </div>);
}

export default function TestCampaignsPage({ api, notify, user, route, navigate }) {
  if (route[1] === "modeli") return <ModelComparison api={api} navigate={navigate} />;
  if ((route[1] === "izpilde" || route[1] === "skrejiens") && route[2]) return <RunReport id={route[2]} tab={route[3]} api={api} notify={notify} user={user} navigate={navigate} />;
  return <CampaignList api={api} notify={notify} user={user} navigate={navigate} />;
}
