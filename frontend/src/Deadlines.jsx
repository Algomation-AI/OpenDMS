// Atbildes termiņš, eskalācijas kāpnes un plānotie uzdevumi.
// Termiņu aprēķina process example/terminu-uzraudziba (ProcessGit); šeit tikai attēlo un ļauj
// iepazīties ar eskalāciju, pagarināt termiņu un konfigurēt plānoto pārbaudi.
import { useState, useEffect, useCallback } from "react";

const CORPUSX = "https://corpusx.lv/parluks/#";
export const LEVELS = {
  0: { label: "Termiņā", cls: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  1: { label: "1. līmenis · ≤3 d.d.", cls: "bg-amber-50 text-amber-800 border-amber-200" },
  2: { label: "2. līmenis · ≤1 d.d.", cls: "bg-orange-100 text-orange-800 border-orange-300" },
  3: { label: "Kavēts", cls: "bg-red-100 text-red-800 border-red-300" },
};
const ROLE_LV = { "nodalas-jurists": "nodaļas jurists", "nodalas-vaditajs": "nodaļas vadītājs",
  "biroja-vaditajs": "biroja vadītājs", "iestades-vaditajs": "iestādes vadītājs" };
const BASIS_LV = { iesniegums: "Iesniegums", "iesniegums-papildu": "Iesniegums (papildu informācija)", "parbaudes-lieta": "Pārbaudes lieta" };
const UNIT_LV = { DarbaDienas: "darba dienas", KalendaraDienas: "kalendāra dienas", Menesi: "mēneši", Gadi: "gadi" };

export const fmtD = (v) => v ? new Date(String(v).slice(0, 10) + "T12:00:00").toLocaleDateString("lv-LV", { day: "2-digit", month: "2-digit", year: "numeric" }) : "—";

export function deadlineInfo(doc) {
  const t = doc?.metadata?.termins;
  if (!t || !t.atbildesTermins) return null;
  const open = !["decided", "archived", "sent"].includes(doc.status);
  const esk = t.eskalacijas || [];
  const last = esk[esk.length - 1];
  return { t, due: t.atbildesTermins, left: t.darbaDienasAtlikusas, level: Number(t.eskalacijasLimenis || 0),
           kavets: !!t.kavets, open, unacked: open && last && !last.iepazinies && Number(last.limenis) === Number(t.eskalacijasLimenis || 0) && last.limenis > 0 };
}

function leftText(left) {
  if (left == null) return "";
  if (left < 0) return `kavēts ${-left} d.d.`;
  if (left === 0) return "termiņš šodien";
  return `${left} d.d.`;
}

export function DeadlinePill({ doc, compact = false }) {
  const i = deadlineInfo(doc);
  if (!i) return <span className="text-gray-300">—</span>;
  if (!i.open) return <span className="text-[11px] text-gray-500">{fmtD(i.due)}</span>;
  const L = LEVELS[Math.min(i.level, 3)] || LEVELS[0];
  return (
    <span className="inline-flex flex-col leading-tight">
      <span className="text-xs text-gray-700">{fmtD(i.due)}</span>
      <span className={`mt-0.5 text-[11px] px-1.5 py-0.5 rounded border font-medium w-fit ${L.cls}`} title={L.label}>
        {leftText(i.left)}{i.unacked ? " · !" : ""}
      </span>
      {!compact && i.level > 0 && <span className="text-[10px] text-gray-500">{L.label}</span>}
    </span>
  );
}

export function SummaryDeadlineChips({ doc }) {
  const i = deadlineInfo(doc);
  if (!i) return null;
  const L = LEVELS[Math.min(i.level, 3)] || LEVELS[0];
  return (<>
    <span><span className="text-gray-400">Saņemts:</span> {fmtD(i.t.sanemtsUz)}</span>
    <span><span className="text-gray-400">Atbildes termiņš:</span> <strong>{fmtD(i.due)}</strong></span>
    {i.open && <span className={`text-xs px-2 py-0.5 rounded border font-medium ${L.cls}`}>{leftText(i.left)}{i.level > 0 ? ` · ${L.label}` : ""}</span>}
  </>);
}

export function DocumentDeadlineCard({ doc, api, notify, onChange }) {
  const i = deadlineInfo(doc);
  const [ext, setExt] = useState(false);
  const [f, setF] = useState({ lidz: "", iemesls: "", pazinots: false });
  const [busy, setBusy] = useState(false);
  const call = async (path, opts) => {
    setBusy(true);
    try { await api(path, opts); notify("Saglabāts"); onChange && onChange(); }
    catch (e) { notify(e.message, "error"); }
    finally { setBusy(false); }
  };
  if (!i) return (
    <div className="bg-white rounded-lg border px-4 py-3 text-sm text-gray-500">
      Atbildes termiņš vēl nav aprēķināts — to nosaka dokumenta process, kad tas ir reģistrēts.
    </div>);
  const t = i.t; const p = t.pamats || {};
  const L = LEVELS[Math.min(i.level, 3)] || LEVELS[0];
  const left = t.darbaDienasAtlikusas;
  // latviešu skaitļa saskaņa: 1, 21, 31 … darba diena; 0 darba dienu; citādi darba dienas
  const dd = (n) => n === 0 ? "darba dienu" : (n % 10 === 1 && n % 100 !== 11) ? "darba diena" : "darba dienas";
  const head = !i.open ? "Dokuments izskatīts" : left < 0 ? "Termiņš nokavēts par" : left === 0 ? "Termiņš ir šodien" : "Līdz termiņam";
  const big = !i.open ? ["✓", "izskatīts"] : left < 0 ? [String(-left), dd(-left)] : [String(left), dd(left)];
  return (
    <div className={`bg-white rounded-lg border ${i.open && i.level >= 2 ? "border-red-300" : ""}`}>
      <div className="px-4 py-2 border-b flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-800">Atbildes termiņš</span>
        <span className="text-[11px] text-gray-400">kalendārs {t.kalendars?.versija || "—"}{t.kalendars?.ref ? ` · ${t.kalendars.ref.replace(/\/kalendars\.yaml$/, "")}` : ""}</span>
      </div>
      {t.bridinajums && <div className="px-4 py-2 text-xs bg-amber-50 text-amber-800 border-b">{t.bridinajums}</div>}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3">
        <div className="rounded-lg border p-4 bg-white">
          <div className="text-xs text-gray-500">Atbildes termiņš</div>
          <div className="text-3xl font-bold text-gray-900 mt-1">{fmtD(t.atbildesTermins)}</div>
          <div className="text-xs text-gray-500 mt-1">Saņemts {fmtD(t.sanemtsUz)} · {p.ilgums} {UNIT_LV[p.vieniba] || p.vieniba}</div>
        </div>
        <div className={`rounded-lg border p-4 ${i.open ? L.cls : "bg-gray-50 text-gray-600 border-gray-200"}`}>
          <div className="text-xs">{head}</div>
          <div className="mt-1 flex items-baseline gap-2"><span className="text-3xl font-bold">{big[0]}</span><span className="text-sm">{big[1]}</span></div>
          <div className="text-xs mt-1 opacity-80">{i.open && i.level > 0 ? `Vadībai nosūtīts brīdinājums (${Math.min(i.level, 3)}. līmenis)` : "Brīdinājumu vadībai nav"}</div>
        </div>
      </div>
      <div className="px-4 pb-2 text-xs text-gray-500 flex flex-wrap gap-x-4 gap-y-1">
        <span>Pamats: {BASIS_LV[p.veids] || p.veids || "—"}{p.vri && <> · <a className="text-sky-700 underline" href={CORPUSX + p.vri} target="_blank" rel="noreferrer">{p.apraksts || p.vri}</a></>}</span>
        <span>Pārbaudīts: {t.parbaudits ? new Date(t.parbaudits).toLocaleString("lv-LV") : "—"}</span>
      </div>
      {(t.pagarinajumi || []).length > 0 && <div className="px-4 py-2 border-b text-sm">
        <div className="text-gray-500 mb-1">Pagarinājumi</div>
        {t.pagarinajumi.map((e, k) => <div key={k} className="text-xs text-gray-700">{fmtD(e.datums)} → līdz {fmtD(e.lidz)} · {e.iemesls}
          {e.pazinotsIesniedzejam ? " · iesniedzējam paziņots" : " · iesniedzējam NAV paziņots"}{e.kas ? ` · ${e.kas}` : ""}</div>)}
      </div>}
      {(t.eskalacijas || []).length > 0 && <div className="px-4 py-2 border-b text-sm">
        <div className="text-gray-500 mb-1">Eskalācijas</div>
        {t.eskalacijas.map((e, k) => (
          <div key={k} className="flex flex-wrap items-center gap-2 text-xs py-0.5">
            <span className={`px-1.5 py-0.5 rounded border ${LEVELS[Math.min(e.limenis, 3)]?.cls}`}>{e.limenis}. līmenis</span>
            <span className="text-gray-600">{new Date(e.laiks).toLocaleString("lv-LV")}</span>
            <span className="text-gray-800">{(e.adresati || []).map(r => ROLE_LV[r] || r).join(", ")}</span>
            <span className="text-gray-500">{e.zinojums}</span>
            {e.iepazinies ? <span className="text-emerald-700">✓ iepazinies {e.iepazinies.kas}</span>
              : k === t.eskalacijas.length - 1 && i.open &&
                <button disabled={busy} onClick={() => call(`/documents/${doc.id}/eskalacija/iepazinos`, { method: "POST" })}
                  className="px-2 py-0.5 rounded bg-emerald-600 text-white">Iepazinos</button>}
          </div>))}
      </div>}
      {i.open && <div className="px-4 py-2 flex flex-wrap gap-2 text-xs">
        <button onClick={() => setExt(!ext)} className="px-2 py-1 border rounded">Pagarināt termiņu</button>
        <button disabled={busy} onClick={() => call(`/documents/${doc.id}/termins`, { method: "PATCH", body: JSON.stringify({ papildu: !t.papildu }) })}
          className="px-2 py-1 border rounded" title="Iesniegumu likuma 5. panta 3.¹ daļa">
          {t.papildu ? "Atcelt: vajadzīga papildu informācija (1 mēn.)" : "Vajadzīga papildu informācija (1 mēn.)"}</button>
      </div>}
      {ext && <div className="px-4 pb-3 flex flex-wrap items-end gap-2 text-xs">
        <label className="flex flex-col">Līdz<input type="date" value={f.lidz} onChange={e => setF({ ...f, lidz: e.target.value })} className="border rounded px-2 py-1" /></label>
        <label className="flex flex-col flex-1 min-w-[200px]">Iemesls<input value={f.iemesls} onChange={e => setF({ ...f, iemesls: e.target.value })} className="border rounded px-2 py-1" /></label>
        <label className="flex items-center gap-1"><input type="checkbox" checked={f.pazinots} onChange={e => setF({ ...f, pazinots: e.target.checked })} />iesniedzējam paziņots</label>
        <button disabled={busy || !f.lidz || !f.iemesls.trim()} onClick={async () => {
          await call(`/documents/${doc.id}/termins`, { method: "PATCH", body: JSON.stringify({ pagarinatLidz: f.lidz, iemesls: f.iemesls, pazinotsIesniedzejam: f.pazinots }) });
          setExt(false);
        }} className="px-3 py-1 rounded bg-emerald-600 text-white disabled:opacity-50">Saglabāt</button>
      </div>}
    </div>
  );
}

export function DeadlineDashboard({ api }) {
  const [items, setItems] = useState(null);
  useEffect(() => { api("/termini").then(r => setItems(r.items || [])).catch(() => setItems([])); }, []);
  if (!items) return null;
  const by = [0, 1, 2, 3].map(l => items.filter(x => Math.min(x.eskalacijasLimenis || 0, 3) === l).length);
  const depts = {};
  items.forEach(x => { const d = x.nodala || "Bez nodaļas"; depts[d] = depts[d] || [0, 0, 0, 0]; depts[d][Math.min(x.eskalacijasLimenis || 0, 3)]++; });
  const urgent = items.filter(x => (x.eskalacijasLimenis || 0) > 0).slice(0, 12);
  return (
    <div className="mb-6">
      <h3 className="text-sm font-semibold text-gray-800 mb-2">Atbildes termiņi · {items.length} atvērti dokumenti</h3>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-3">
        {[0, 1, 2, 3].map(l => (
          <a key={l} href={`/documents?termins=${l}`} className={`rounded-lg border p-3 ${LEVELS[l].cls}`}>
            <div className="text-xs">{LEVELS[l].label}</div><div className="text-2xl font-bold">{by[l]}</div>
          </a>))}
      </div>
      <div className="grid xl:grid-cols-2 gap-3">
        <div className="bg-white border rounded-lg">
          <div className="px-3 py-2 border-b text-xs font-semibold text-gray-700">Pa nodaļām</div>
          <table className="w-full text-xs table-fixed"><colgroup><col /><col className="w-14" /><col className="w-14" /><col className="w-14" /><col className="w-14" /></colgroup>
            <thead className="text-gray-500"><tr><th className="text-left px-3 py-1">Nodaļa</th>
            {[0, 1, 2, 3].map(l => <th key={l} className="px-2 py-1 text-right">{l === 0 ? "laikā" : l === 3 ? "kavēts" : `${l}. līm.`}</th>)}</tr></thead>
            <tbody>{Object.entries(depts).sort().map(([d, c]) => <tr key={d} className="border-t"><td className="px-3 py-1 truncate" title={d}>{d}</td>
              {c.map((n, l) => <td key={l} className={`px-2 py-1 text-right ${n && l ? "font-semibold text-red-700" : ""}`}>{n || "·"}</td>)}</tr>)}</tbody></table>
        </div>
        <div className="bg-white border rounded-lg">
          <div className="px-3 py-2 border-b text-xs font-semibold text-gray-700">Steidzamākie</div>
          {urgent.length ? urgent.map(x => (
            <a key={x.id} href={`/documents/${encodeURIComponent(x.doc_uid || x.id)}`} className="flex items-center gap-2 px-3 py-1.5 border-t text-xs hover:bg-gray-50">
              <span className={`shrink-0 whitespace-nowrap px-1.5 py-0.5 rounded border ${LEVELS[Math.min(x.eskalacijasLimenis, 3)].cls}`}>{leftText(x.darbaDienasAtlikusas)}</span>
              <span className="shrink-0 whitespace-nowrap text-gray-500">{x.registration_number}</span><span className="truncate">{x.title}</span>
              {x.neiepazita && <span className="text-red-700" title="Eskalācija nav apstiprināta">!</span>}
            </a>)) : <div className="px-3 py-3 text-xs text-gray-400">Nav dokumentu ar eskalāciju.</div>}
        </div>
      </div>
    </div>
  );
}

export function SchedulerPage({ api, notify, user }) {
  const [jobs, setJobs] = useState([]);
  const [busy, setBusy] = useState(null);
  const isAdmin = ["superadmin", "admin"].includes(user?.role);
  const load = useCallback(() => api("/planotaji").then(r => setJobs(r.items || [])).catch(e => notify(e.message, "error")), []);
  useEffect(() => { load(); }, [load]);
  const patch = async (j, body) => { try { await api(`/planotaji/${j.id}`, { method: "PATCH", body: JSON.stringify(body) }); load(); } catch (e) { notify(e.message, "error"); } };
  const run = async (j) => {
    setBusy(j.id);
    try { const r = await api(`/planotaji/${j.id}/palaist`, { method: "POST" }); notify(`Pabeigts: ${r.dokumenti} dokumenti, ${r.ilgums_s} s`); load(); }
    catch (e) { notify(e.message, "error"); } finally { setBusy(null); }
  };
  const res = (r) => r ? <span>{r.dokumenti} dok. · {Object.entries(r.sesijas || {}).map(([k, v]) => `${k} ${v}`).join(", ")}
    {r.eskalacijasLimeni && <> · līmeņi {Object.entries(r.eskalacijasLimeni).map(([k, v]) => `${k}: ${v}`).join(", ")}</>} · {r.ilgums_s} s</span> : "—";
  return (<div>
    <h2 className="text-xl font-bold mb-1">Plānotie uzdevumi</h2>
    <p className="text-sm text-gray-500 mb-4">Pārbaudes, ko DVS palaiž pēc grafika. Katra palaiž UAPF procesu no ProcessGit visiem dokumentiem, kas gaida atbildi.</p>
    {jobs.map(j => (
      <div key={j.id} className="bg-white border rounded-lg mb-4">
        <div className="px-4 py-3 border-b flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[260px]">
            <div className="font-semibold text-gray-900">{j.nosaukums}</div>
            <div className="text-xs text-gray-500 font-mono">{j.package_id} · {j.process_id}</div>
          </div>
          <span className={`text-xs px-2 py-0.5 rounded ${j.ieslegts ? "bg-emerald-100 text-emerald-800" : "bg-gray-200 text-gray-600"}`}>{j.ieslegts ? "Ieslēgts" : "Izslēgts"}</span>
          {isAdmin && <>
            <button onClick={() => patch(j, { ieslegts: !j.ieslegts })} className="text-xs px-2 py-1 border rounded">{j.ieslegts ? "Izslēgt" : "Ieslēgt"}</button>
            <button disabled={busy === j.id} onClick={() => run(j)} className="text-xs px-3 py-1 rounded bg-emerald-600 text-white disabled:opacity-50">{busy === j.id ? "Darbojas…" : "Palaist tagad"}</button>
          </>}
        </div>
        <div className="px-4 py-2 text-sm text-gray-700">{j.apraksts}</div>
        <div className="px-4 py-2 grid md:grid-cols-4 gap-3 text-sm border-t">
          <label className="flex flex-col text-xs text-gray-500">Laiks (Rīga)
            <input type="time" disabled={!isAdmin} defaultValue={j.laiks} onBlur={e => e.target.value !== j.laiks && patch(j, { laiks: e.target.value })} className="border rounded px-2 py-1 text-sm text-gray-900" /></label>
          <label className="flex flex-col text-xs text-gray-500">Dienas
            <select disabled={!isAdmin} value={j.dienas} onChange={e => patch(j, { dienas: e.target.value })} className="border rounded px-2 py-1 text-sm text-gray-900">
              <option value="darba-dienas">Darba dienās (pēc darba dienu kalendāra)</option><option value="katru-dienu">Katru dienu</option></select></label>
          <div className="text-xs text-gray-500">Nākamā palaišana<div className="text-sm text-gray-900">{j.nakama ? new Date(j.nakama).toLocaleString("lv-LV") : "—"}</div></div>
          <div className="text-xs text-gray-500">Pēdējā palaišana<div className="text-sm text-gray-900">{j.pedeja ? new Date(j.pedeja).toLocaleString("lv-LV") : "—"}</div></div>
        </div>
        <div className="px-4 py-2 border-t text-xs">
          <div className="text-gray-500 mb-1">Pēdējais rezultāts: <span className="text-gray-800">{res(j.pedejais_rezultats)}</span></div>
          {(j.vesture || []).length > 0 && <details><summary className="cursor-pointer text-gray-500">Vēsture ({j.vesture.length})</summary>
            {j.vesture.map(v => <div key={v.id} className="py-0.5 text-gray-700">{new Date(v.sakts).toLocaleString("lv-LV")} · {v.kas_palaida} · {res(v.rezultats)}</div>)}
          </details>}
        </div>
      </div>))}
    {!jobs.length && <div className="text-sm text-gray-400">Nav plānoto uzdevumu.</div>}
  </div>);
}
