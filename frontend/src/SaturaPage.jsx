// Klasifikācija un virzīšana — the content administrator's screen.
// Topics, departments, submission types, routing and priority rules, the instructions
// for the language model and learning from corrections. Everything is stored in the
// organisation's ProcessGit packages: edits go to a draft, the test bench runs a letter
// against the draft, "Publicēt" makes the draft live.

import { useEffect, useState } from "react";

async function api(path, opts = {}) {
  const token = localStorage.getItem("opendms_token") || "";
  const r = await fetch("/api/saturs" + path, {
    ...opts,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });
  if (!r.ok) {
    let msg = `HTTP ${r.status}`;
    try { const j = await r.json(); msg = j.detail || msg; } catch { /* keep status */ }
    throw new Error(msg);
  }
  return r.json();
}

const TABS = [
  ["temas", "Tēmas"], ["strukturvienibas", "Struktūrvienības"], ["veidi", "Iesnieguma veidi"],
  ["virzisana", "Virzīšanas noteikumi"], ["prioritate", "Prioritāte"], ["uzvedne", "Norādes modelim"],
  ["macisanas", "Mācīšanās no labojumiem"], ["testet", "Pārbaude"], ["izmainas", "Izmaiņas un publicēšana"],
];
const TABLE_FILE = { virzisana: "route-to-department", prioritate: "determine-priority" };
const FIELD = { Skaidrojums: "Skaidrojums", Ieklauj: "Ietver", Neieklauj: "Neietver / papildus", Piemers: "Piemērs" };
const HELP = {
  Skaidrojums: "Ko šis ieraksts nozīmē — īsi, saprotami darbiniekam un valodas modelim.",
  Ieklauj: "Kas noteikti pieder šeit.",
  Neieklauj: "Kas te nepieder (un kur tas jāliek), vai kāds papildu kods jāpiešķir.",
  Piemers: "Tipiska situācija vienā teikumā. Bez personas datiem.",
};
const MAX = { Skaidrojums: 800, Ieklauj: 300, Neieklauj: 300, Piemers: 300 };
const LEVEL = { Joma: "Joma", Kategorija: "Kategorija", Apakskategorija: "Apakškategorija", Tema: "Tēma" };

function Badge({ children, cls = "bg-gray-100 text-gray-700" }) {
  return <span className={`text-[11px] px-1.5 py-0.5 rounded font-medium whitespace-nowrap ${cls}`}>{children}</span>;
}
function VersionBadge({ v }) {
  return v === "melnraksts" ? <Badge cls="bg-amber-100 text-amber-800">Melnraksts</Badge> : <Badge cls="bg-green-100 text-green-800">Publicētā versija</Badge>;
}
function Btn({ children, onClick, kind = "primary", disabled, title }) {
  const cls = kind === "primary" ? "bg-emerald-600 text-white hover:bg-emerald-700" : kind === "danger" ? "bg-white text-red-700 border border-red-300 hover:bg-red-50" : "bg-white text-gray-700 border hover:bg-gray-50";
  return <button title={title} disabled={disabled} onClick={onClick} className={`text-sm px-3 py-1.5 rounded ${cls} disabled:opacity-40`}>{children}</button>;
}
const hasExpl = (e) => Object.values(e.skaidrojums || {}).some((l) => l.length);

// ───────────── lists: topics, departments, submission types ─────────────

function ListEditor({ name, canWrite, notify, onSaved }) {
  const [data, setData] = useState(null);
  const [sel, setSel] = useState(null);
  const [q, setQ] = useState("");
  const [joma, setJoma] = useState("");
  const [only, setOnly] = useState(false);
  const load = () => api(`/saraksti/${name}`).then(setData).catch((e) => notify(e.message, "error"));
  useEffect(() => { setData(null); setSel(null); load(); }, [name]);
  if (!data) return <div className="text-sm text-gray-500">Ielādē…</div>;
  const items = data.ieraksti.filter((e) => e.statuss !== "atsaukts");
  const jomas = [...new Set(items.map((e) => e.joma))];
  const needle = q.trim().toLowerCase();
  const rows = items.filter((e) => (!joma || e.joma === joma) && (!only || hasExpl(e))
    && (!needle || e.kods.toLowerCase().startsWith(needle) || e.nosaukums.toLowerCase().includes(needle)));
  const cur = sel && items.find((e) => e.kods === sel);
  return (
    <div className="grid grid-cols-5 gap-4">
      <div className="col-span-2 bg-white border rounded-lg p-3">
        <div className="flex flex-wrap gap-2 mb-2 text-sm">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Meklēt kodu vai nosaukumu…" className="px-2 py-1 border rounded flex-1 min-w-[140px]" />
          {name === "temas" && <select value={joma} onChange={(e) => setJoma(e.target.value)} className="px-2 py-1 border rounded">
            <option value="">Visas jomas</option>{jomas.map((j) => <option key={j} value={j}>{j}</option>)}</select>}
          <label className="flex items-center gap-1 text-xs text-gray-600"><input type="checkbox" checked={only} onChange={(e) => setOnly(e.target.checked)} />tikai ar skaidrojumu</label>
        </div>
        <div className="text-xs text-gray-500 mb-1 flex justify-between"><span>{rows.length} ieraksti</span><VersionBadge v={data.versija} /></div>
        <div className="max-h-[62vh] overflow-y-auto divide-y">
          {rows.map((e) => (
            <button key={e.kods} onClick={() => setSel(e.kods)}
              className={`w-full text-left px-2 py-1.5 text-sm hover:bg-gray-50 ${sel === e.kods ? "bg-emerald-50" : ""}`}
              style={{ paddingLeft: name === "temas" ? 8 + ((e.kods.match(/\./g) || []).length + (e.limenis === "Joma" ? 0 : 1)) * 10 : 8 }}>
              <span className="font-mono text-xs text-gray-500 mr-1">{e.kods}</span>{e.nosaukums}
              {e.strukturvieniba && <span className="ml-1 text-[11px] text-gray-500">· {e.strukturvieniba}</span>}
              {hasExpl(e) && <span className="ml-1 text-emerald-600" title="Ir skaidrojums">●</span>}
              {!e.izvelams && name === "temas" && <span className="ml-1 text-[10px] text-gray-400">({LEVEL[e.limenis] || "grupa"})</span>}
            </button>
          ))}
        </div>
      </div>
      <div className="col-span-3">
        {cur && data.tikaiLasit ? <div className="bg-white border rounded-lg p-4 text-sm space-y-2">
            <div className="font-mono text-xs text-gray-500">{cur.kods}</div>
            <div className="font-medium">{cur.nosaukums}</div>
            {cur.cels && <div className="text-xs text-gray-600">{cur.cels}</div>}
            {cur.strukturvieniba && <div><span className="text-xs text-gray-500">Atbildīgā struktūrvienība: </span>{cur.strukturvieniba}</div>}
            {cur.glabasana && <div><span className="text-xs text-gray-500">Glabāšanas termiņš: </span>{cur.glabasana}</div>}
            <div className="text-xs text-gray-500 pt-2">Shēmu uztur tās repozitorijā: <span className="font-mono">{data.repo}/{data.datne}</span></div>
          </div> :
         cur ? <EntryForm key={cur.kods + data.versija} name={name} e={cur} canWrite={canWrite} notify={notify}
          onSaved={() => { load(); onSaved(); }} /> :
          <div className="bg-white border rounded-lg p-6 text-sm text-gray-500">Izvēlieties ierakstu kreisajā pusē.
            <div className="mt-2 text-xs">Ieraksti ar <span className="text-emerald-600">●</span> jau ir aprakstīti. Datne: <span className="font-mono">{data.repo}/{data.datne}</span></div></div>}
      </div>
    </div>
  );
}

function EntryForm({ name, e, canWrite, notify, onSaved }) {
  const [f, setF] = useState(() => JSON.parse(JSON.stringify(e.skaidrojums)));
  const [busy, setBusy] = useState(false);
  const upd = (k, i, patch) => setF({ ...f, [k]: f[k].map((it, j) => (j === i ? { ...it, ...patch } : it)) });
  const add = (k) => setF({ ...f, [k]: [...f[k], { teksts: "", avots: "pienemums", statuss: "melnraksts" }] });
  const del = (k, i) => setF({ ...f, [k]: f[k].filter((_, j) => j !== i) });
  const save = async () => {
    setBusy(true);
    try { await api(`/saraksti/${name}/${encodeURIComponent(e.kods)}`, { method: "PUT", body: JSON.stringify(f) }); notify("Saglabāts melnrakstā"); onSaved(); }
    catch (x) { notify(x.message, "error"); }
    setBusy(false);
  };
  return (
    <div className="bg-white border rounded-lg p-4 space-y-4">
      <div>
        <div className="text-xs text-gray-500 font-mono">{e.kods} · {LEVEL[e.limenis] || e.limenis}{e.joma && e.joma !== e.kods ? ` · ${e.joma}` : ""}</div>
        <h3 className="text-lg font-semibold">{e.nosaukums}</h3>
      </div>
      {Object.keys(FIELD).map((k) => (
        <div key={k}>
          <div className="flex items-center justify-between">
            <label className="text-sm font-medium">{FIELD[k]}</label>
            {(k !== "Skaidrojums" || f[k].length === 0) && <button onClick={() => add(k)} className="text-xs text-emerald-700 hover:underline">+ pievienot</button>}
          </div>
          <div className="text-xs text-gray-500 mb-1">{HELP[k]}</div>
          {f[k].length === 0 && <div className="text-xs text-gray-400 italic">nav</div>}
          {f[k].map((it, i) => (
            <div key={i} className="border rounded p-2 mb-2 bg-gray-50">
              <textarea value={it.teksts} onChange={(ev) => upd(k, i, { teksts: ev.target.value })} rows={k === "Skaidrojums" ? 4 : 2}
                className="w-full text-sm border rounded p-1.5 bg-white" />
              <div className="flex flex-wrap items-center gap-2 mt-1 text-xs">
                <span className={it.teksts.length > MAX[k] ? "text-red-600" : "text-gray-400"}>{it.teksts.length}/{MAX[k]}</span>
                <label className="text-gray-500">Avots</label>
                <input value={it.avots} onChange={(ev) => upd(k, i, { avots: ev.target.value })} className="border rounded px-1.5 py-0.5 bg-white w-56" title="Tiesību akta vienība, Biroja dokuments vai pienemums" />
                <select value={it.statuss} onChange={(ev) => upd(k, i, { statuss: ev.target.value })} className="border rounded px-1 py-0.5 bg-white">
                  <option value="melnraksts">melnraksts</option><option value="apstiprinats">apstiprināts</option>
                </select>
                <button onClick={() => del(k, i)} className="ml-auto text-red-600 hover:underline">dzēst</button>
              </div>
            </div>
          ))}
        </div>
      ))}
      <div className="flex gap-2 pt-2 border-t">
        <Btn onClick={save} disabled={!canWrite || busy}>{busy ? "Saglabā…" : "Saglabāt melnrakstā"}</Btn>
        <Btn kind="plain" onClick={() => setF(JSON.parse(JSON.stringify(e.skaidrojums)))}>Atjaunot</Btn>
      </div>
    </div>
  );
}

// ───────────── decision tables ─────────────

function TableEditor({ file, canWrite, notify, onSaved }) {
  const [d, setD] = useState(null);
  const [rules, setRules] = useState([]);
  const [busy, setBusy] = useState(false);
  const load = () => api(`/tabulas/${file}`).then((x) => { setD(x); setRules(x.tabula.rules); }).catch((e) => notify(e.message, "error"));
  useEffect(() => { setD(null); load(); }, [file]);
  if (!d) return <div className="text-sm text-gray-500">Ielādē…</div>;
  const t = d.tabula;
  const vi = t.outputs.findIndex((o) => o.name === "vieniba");
  const unitOut = (i) => vi >= 0 && ["vieniba", "department", "role"].includes(t.outputs[i].name);
  const setCell = (ri, kind, ci, val) => setRules(rules.map((r, j) => (j === ri ? { ...r, [kind]: r[kind].map((c, k) => (k === ci ? val : c)) } : r)));
  const setUnit = (ri, kods) => {
    const u = d.strukturvienibas.find((x) => x.kods === kods);
    setRules(rules.map((r, j) => {
      if (j !== ri) return r;
      const out = [...r.izvade];
      t.outputs.forEach((o, k) => {
        if (o.name === "vieniba") out[k] = `"${kods}"`;
        if (o.name === "department") out[k] = `"${u ? u.nosaukums : kods}"`;
        if (o.name === "role") out[k] = kods.endsWith(".ADM") ? '"lietvedis"' : '"nodalas-jurists"';
      });
      return { ...r, izvade: out };
    }));
  };
  const move = (i, dlt) => { const n = [...rules]; const [x] = n.splice(i, 1); n.splice(i + dlt, 0, x); setRules(n); };
  const addRule = (i) => {
    const used = new Set(rules.map((r) => r.id)); let n = rules.length; while (used.has(`R${n}`)) n++;
    const nr = { id: `R${n}`, apraksts: "", ievade: t.inputs.map(() => "-"), izvade: t.outputs.map(() => '""') };
    const c = [...rules]; c.splice(i + 1, 0, nr); setRules(c);
  };
  const save = async () => {
    setBusy(true);
    try { await api(`/tabulas/${file}`, { method: "PUT", body: JSON.stringify({ rules }) }); notify("Saglabāts melnrakstā"); load(); onSaved(); }
    catch (x) { notify(x.message, "error"); }
    setBusy(false);
  };
  const strip = (v) => (v || "").replace(/^"(.*)"$/, "$1");
  return (
    <div className="space-y-3">
      <div className="bg-white border rounded-lg p-4">
        <div className="flex items-center justify-between"><h3 className="font-semibold">{t.nosaukums}</h3><VersionBadge v={d.versija} /></div>
        <p className="text-sm text-gray-600 mt-1">{t.apraksts}</p>
        <details className="mt-2 text-xs text-gray-600">
          <summary className="cursor-pointer text-emerald-700">Kā rakstīt nosacījumus</summary>
          <ul className="list-disc ml-5 mt-1 space-y-0.5">
            <li>Noteikumus pārbauda <b>no augšas uz leju</b>; piemēro pirmo, kuram izpildās visi nosacījumi rindā.</li>
            <li><code>-</code> — jebkura vērtība (nosacījums netiek pārbaudīts).</li>
            <li><code>"V1","V4"</code> — viena no uzskaitītajām vērtībām (teksts pēdiņās, atdalīts ar komatu).</li>
            <li><code>true</code> / <code>false</code> — jā / nē pazīmes; <code>1</code>, <code>&gt;= 2</code> — skaitļi.</li>
            <li><code>not("BT")</code> — jebkas, izņemot uzskaitīto.</li>
          </ul>
        </details>
      </div>
      <div className="bg-white border rounded-lg overflow-x-auto">
        <table className="text-xs min-w-full">
          <thead className="bg-gray-50">
            <tr>
              <th className="p-2 text-left">Nr.</th><th className="p-2 text-left">ID / apraksts</th>
              {t.inputs.map((i) => <th key={i.id} className="p-2 text-left align-bottom"><div>{i.label}</div><div className="font-mono text-gray-400 font-normal">{i.expr}</div></th>)}
              {vi >= 0 && <th className="p-2 text-left bg-emerald-50">Struktūrvienība</th>}
              {t.outputs.map((o, k) => !unitOut(k) && <th key={o.id} className="p-2 text-left bg-emerald-50">{o.label || o.name}</th>)}
              <th />
            </tr>
          </thead>
          <tbody>
            {rules.map((r, ri) => (
              <tr key={ri} className="border-t align-top">
                <td className="p-1 whitespace-nowrap">
                  <div className="text-gray-400">{ri + 1}</div>
                  <button disabled={ri === 0} onClick={() => move(ri, -1)} className="px-1 disabled:opacity-20" title="Augstāk">▲</button>
                  <button disabled={ri === rules.length - 1} onClick={() => move(ri, 1)} className="px-1 disabled:opacity-20" title="Zemāk">▼</button>
                </td>
                <td className="p-1 min-w-[180px]">
                  <input value={r.id} onChange={(e) => setRules(rules.map((x, j) => (j === ri ? { ...x, id: e.target.value } : x)))} className="w-16 border rounded px-1 font-mono" />
                  <textarea value={r.apraksts} onChange={(e) => setRules(rules.map((x, j) => (j === ri ? { ...x, apraksts: e.target.value } : x)))} rows={2} className="w-full border rounded px-1 mt-1" />
                </td>
                {r.ievade.map((c, ci) => (
                  <td key={ci} className="p-1"><input value={c} onChange={(e) => setCell(ri, "ievade", ci, e.target.value)} className={`w-28 border rounded px-1 font-mono ${c.trim() === "-" ? "text-gray-300" : ""}`} /></td>
                ))}
                {vi >= 0 && <td className="p-1 bg-emerald-50/40">
                  <select value={strip(r.izvade[vi])} onChange={(e) => setUnit(ri, e.target.value)} className="border rounded px-1 py-0.5 w-48">
                    <option value="">—</option>{d.strukturvienibas.map((u) => <option key={u.kods} value={u.kods}>{u.nosaukums}</option>)}
                  </select>
                </td>}
                {r.izvade.map((c, ci) => !unitOut(ci) && (
                  <td key={ci} className="p-1 bg-emerald-50/40"><textarea value={c} onChange={(e) => setCell(ri, "izvade", ci, e.target.value)} rows={2} className="w-64 border rounded px-1 font-mono" /></td>
                ))}
                <td className="p-1 whitespace-nowrap">
                  <button onClick={() => addRule(ri)} className="text-emerald-700 px-1" title="Pievienot noteikumu zem šī">+</button>
                  <button onClick={() => setRules(rules.filter((_, j) => j !== ri))} className="text-red-600 px-1" title="Dzēst">✕</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex gap-2">
        <Btn onClick={save} disabled={!canWrite || busy}>{busy ? "Saglabā…" : "Saglabāt melnrakstā"}</Btn>
        <Btn kind="plain" onClick={() => setRules(t.rules)}>Atjaunot</Btn>
        <span className="text-xs text-gray-500 self-center font-mono">{d.repo}/{d.datne}</span>
      </div>
    </div>
  );
}

// ───────────── instructions for the model ─────────────

function PromptEditor({ canWrite, notify, onSaved }) {
  const [d, setD] = useState(null);
  const [t, setT] = useState("");
  const load = () => api("/uzvedne").then((x) => { setD(x); setT(x.teksts); }).catch((e) => notify(e.message, "error"));
  useEffect(() => { load(); }, []);
  if (!d) return <div className="text-sm text-gray-500">Ielādē…</div>;
  const save = async () => {
    try { await api("/uzvedne", { method: "PUT", body: JSON.stringify({ teksts: t }) }); notify("Saglabāts melnrakstā"); load(); onSaved(); }
    catch (x) { notify(x.message, "error"); }
  };
  return (
    <div className="bg-white border rounded-lg p-4 space-y-2">
      <div className="flex justify-between items-center"><h3 className="font-semibold">Norādes valodas modelim (tēmas klasifikācija)</h3><VersionBadge v={d.versija} /></div>
      <p className="text-xs text-gray-600">Virs svītras <code>---</code> ir paskaidrojums cilvēkam; zem tās — teksts, ko saņem modelis. Atbildes lauku nosaukumus (<code>kandidati</code>, <code>papildkodi</code>, <code>iesniegumaVeids</code>) nemainiet — tos lasa sistēma. Tēmu un nodaļu skaidrojumi modelim tiek pievienoti automātiski no cilnēm «Tēmas» un «Iesnieguma veidi».</p>
      <textarea value={t} onChange={(e) => setT(e.target.value)} rows={28} className="w-full font-mono text-xs border rounded p-2" />
      <div className="flex gap-2"><Btn onClick={save} disabled={!canWrite}>Saglabāt melnrakstā</Btn><Btn kind="plain" onClick={() => setT(d.teksts)}>Atjaunot</Btn></div>
    </div>
  );
}

// ───────────── learning from corrections ─────────────

function Learning({ canWrite, notify, onSaved }) {
  const [s, setS] = useState(null);
  const [m, setM] = useState(null);
  const [n, setN] = useState(3);
  const load = () => {
    api("/iestatijumi").then((x) => { setS(x); setN(x.slieksnis); }).catch((e) => notify(e.message, "error"));
    api("/macitie").then(setM).catch((e) => notify(e.message, "error"));
  };
  useEffect(() => { load(); }, []);
  const saveN = async () => {
    try { await api("/iestatijumi", { method: "PUT", body: JSON.stringify({ slieksnis: Number(n) }) }); notify("Saglabāts melnrakstā"); load(); onSaved(); }
    catch (x) { notify(x.message, "error"); }
  };
  const toggle = async (id, aktivs) => {
    try { await api(`/macitie/${id}`, { method: "PATCH", body: JSON.stringify({ aktivs }) }); load(); }
    catch (x) { notify(x.message, "error"); }
  };
  return (
    <div className="space-y-4">
      <div className="bg-white border rounded-lg p-4">
        <div className="flex justify-between"><h3 className="font-semibold">Kad sistēma mācās no labojumiem</h3>{s && <VersionBadge v={s.versija} />}</div>
        <p className="text-sm text-gray-600 mt-1">Ja darbinieki pēc kārtas tik reizes vienas galvenās tēmas dokumentu pārvirza uz vienu un to pašu citu struktūrvienību, nākamie šīs tēmas dokumenti uzreiz tiek virzīti uz to (noteikumi M_*).</p>
        <div className="flex items-center gap-2 mt-2 text-sm">
          <span>Pēc</span><input type="number" min={1} max={50} value={n} onChange={(e) => setN(e.target.value)} className="w-16 border rounded px-2 py-1" />
          <span>vienādiem labojumiem pēc kārtas</span><Btn onClick={saveN} disabled={!canWrite}>Saglabāt</Btn>
        </div>
      </div>
      <div className="bg-white border rounded-lg p-4">
        <h3 className="font-semibold mb-2">Iemācītā virzīšana</h3>
        {!m ? "Ielādē…" : m.iemacitie.length === 0 ? <div className="text-sm text-gray-500">Pagaidām nekas nav iemācīts.</div> :
          <table className="text-sm w-full"><thead><tr className="text-left text-xs text-gray-500"><th>Tēma</th><th>Struktūrvienība</th><th>No labojumiem</th></tr></thead>
            <tbody>{m.iemacitie.map((x) => <tr key={x.kods} className="border-t"><td className="py-1 font-mono">{x.kods}</td><td>{x.vieniba}</td><td>{x.labojumi.join(", ")} (slieksnis {x.slieksnis})</td></tr>)}</tbody></table>}
      </div>
      <div className="bg-white border rounded-lg p-4">
        <h3 className="font-semibold mb-2">Darbinieku labojumi (precedenti)</h3>
        <p className="text-xs text-gray-500 mb-2">Izslēgts labojums vairs netiek ņemts vērā ne klasifikācijā, ne iemācītajā virzīšanā.</p>
        {!m ? "Ielādē…" : m.labojumi.length === 0 ? <div className="text-sm text-gray-500">Labojumu vēl nav.</div> :
          <table className="text-xs w-full"><thead><tr className="text-left text-gray-500"><th>Nr.</th><th>Dokuments</th><th>Veids</th><th>Bija</th><th>Labots uz</th><th>Iemesls</th><th>Darbinieks</th><th>Ņemt vērā</th></tr></thead>
            <tbody>{m.labojumi.map((x) => (
              <tr key={x.id} className={`border-t ${x.aktivs ? "" : "text-gray-400"}`}>
                <td className="py-1">{x.id}</td><td>{x.dokuments || "—"}</td><td>{x.veids === "marsrutesana" ? "struktūrvienība" : "tēma"}</td>
                <td className="font-mono">{x.bija.kods} → {x.bija.vieniba}</td><td className="font-mono">{x.labots.kods} → {x.labots.vieniba || "pēc tēmas"}</td>
                <td>{x.iemesls || "—"}</td><td>{x.labotajs || "—"}</td>
                <td><input type="checkbox" checked={x.aktivs} onChange={(e) => toggle(x.id, e.target.checked)} /></td>
              </tr>))}</tbody></table>}
      </div>
    </div>
  );
}

// ───────────── test bench ─────────────

function TestBench({ notify }) {
  const [txt, setTxt] = useState("");
  const [doc, setDoc] = useState("");
  const [ver, setVer] = useState("melnraksts");
  const [r, setR] = useState(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true); setR(null);
    try { setR(await api("/testet", { method: "POST", body: JSON.stringify({ teksts: doc ? null : txt, dokuments: doc || null, versija: ver }) })); }
    catch (x) { notify(x.message, "error"); }
    setBusy(false);
  };
  return (
    <div className="space-y-4">
      <div className="bg-white border rounded-lg p-4 space-y-2">
        <h3 className="font-semibold">Pārbaudīt vienu iesniegumu</h3>
        <p className="text-xs text-gray-600">Iesniegums iziet tos pašus soļus kā procesā (personas datu aizklāšana, fakti, tēma, piekritība, prioritāte, virzīšana), izmantojot melnrakstu vai publicēto versiju. Dokumentā nekas netiek saglabāts. Aizņem apmēram minūti.</p>
        <div className="flex gap-2 items-center text-sm">
          <label>Dokumenta reģistrācijas Nr.</label>
          <input value={doc} onChange={(e) => setDoc(e.target.value)} placeholder="piem., 2026/0099" className="border rounded px-2 py-1 w-36" />
          <span className="text-gray-400">vai ielīmējiet tekstu zemāk</span>
          <select value={ver} onChange={(e) => setVer(e.target.value)} className="border rounded px-2 py-1 ml-auto">
            <option value="melnraksts">ar melnrakstu</option><option value="main">ar publicēto versiju</option>
          </select>
        </div>
        {!doc && <textarea value={txt} onChange={(e) => setTxt(e.target.value)} rows={8} className="w-full border rounded p-2 text-sm" placeholder="Iesnieguma teksts…" />}
        <Btn onClick={run} disabled={busy || (!doc && txt.trim().length < 20)}>{busy ? "Pārbauda… (līdz 2 min)" : "Pārbaudīt"}</Btn>
      </div>
      {r && (
        <div className="bg-white border rounded-lg p-4 space-y-3">
          <div className="text-lg"><b>{r.nodalasNosaukums || r.nodala || "—"}</b> · prioritāte {r.prioritate || "—"} ({r.termins ?? "—"} d.)</div>
          {r.pamats && <div className="text-sm text-gray-700">Noteikums: {r.pamats}</div>}
          <ol className="space-y-2 text-sm">
            {r.soli.map((s, i) => (
              <li key={i} className="border rounded p-2">
                <div className="font-medium">{i + 1}. {s.solis} {s.noteikums && s.noteikums.length > 0 && <Badge>{s.noteikums.join(", ")}</Badge>}</div>
                <pre className="text-xs whitespace-pre-wrap text-gray-700">{JSON.stringify(s.rezultats, null, 1)}</pre>
                {s.kandidati && <div className="text-xs mt-1">Kandidāti: {s.kandidati.map((c) => `${c.kods} (${c.kodaNosaukums})`).join("; ")}</div>}
                {s.papildkodi && s.papildkodi.length > 0 && <div className="text-xs">Papildu tēmas: {s.papildkodi.map((c) => `${c.kods} — ${c.pamatojums}`).join("; ")}</div>}
              </li>))}
          </ol>
        </div>
      )}
    </div>
  );
}

// ───────────── changes and publishing ─────────────

function Changes({ canWrite, notify, onSaved }) {
  const [c, setC] = useState(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const load = () => api("/izmainas").then(setC).catch((e) => notify(e.message, "error"));
  useEffect(() => { load(); }, []);
  const publish = async () => {
    setBusy(true);
    try { const r = await api("/publicet", { method: "POST", body: JSON.stringify({ piezime: note }) }); notify(`Publicēts${r.dzinejs ? `; process ${r.dzinejs}` : ""}`); setNote(""); load(); onSaved(); }
    catch (x) { notify(x.message, "error"); }
    setBusy(false);
  };
  const discard = async () => {
    if (!window.confirm("Atmest visas nepublicētās izmaiņas?")) return;
    try { await api("/atmest", { method: "POST" }); notify("Melnraksts atmests"); load(); onSaved(); } catch (x) { notify(x.message, "error"); }
  };
  if (!c) return <div className="text-sm text-gray-500">Ielādē…</div>;
  return (
    <div className="space-y-4">
      <div className="bg-white border rounded-lg p-4">
        <h3 className="font-semibold mb-2">Nepublicētās izmaiņas</h3>
        {c.izmainas.length === 0 ? <div className="text-sm text-gray-500">Melnrakstā izmaiņu nav — darbojas publicētā versija.</div> :
          <ul className="space-y-2 text-sm">{c.izmainas.map((x) => (
            <li key={x.repo + x.datne} className="border rounded p-2">
              <div className="font-mono text-xs text-gray-500">{x.repo}/{x.datne}</div>
              {x.ieraksti && x.ieraksti.length > 0 && <div>Mainīti skaidrojumi: {x.ieraksti.map((e) => `${e.kods} ${e.nosaukums}`).join("; ")}</div>}
              {x.noteikumi && <div>Noteikumi — pievienoti: {x.noteikumi.pievienoti.join(", ") || "—"}; dzēsti: {x.noteikumi.dzesti.join(", ") || "—"}; mainīti: {x.noteikumi.mainiti.join(", ") || "—"}{x.noteikumi.seciba ? "; mainīta secība" : ""}</div>}
            </li>))}</ul>}
      </div>
      {c.izmainas.length > 0 && (
        <div className="bg-white border rounded-lg p-4 space-y-2">
          <h3 className="font-semibold">Publicēt</h3>
          <p className="text-xs text-gray-600">Pirms publicēšanas pārbaudiet dažus iesniegumus cilnē «Pārbaude». Pēc publicēšanas jaunie iesniegumi tiek apstrādāti ar šīm izmaiņām; iepriekšējā versija paliek vēsturē.</p>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} placeholder="Ko un kāpēc maināt…" className="w-full border rounded p-2 text-sm" />
          <div className="flex gap-2"><Btn onClick={publish} disabled={!canWrite || busy || note.trim().length < 5}>{busy ? "Publicē…" : "Publicēt"}</Btn>
            <Btn kind="danger" onClick={discard} disabled={!canWrite}>Atmest melnrakstu</Btn></div>
        </div>)}
    </div>
  );
}

// ───────────── page ─────────────

export default function SaturaPage({ notify }) {
  const [tab, setTab] = useState("temas");
  // An institution that files by its classification scheme gets its own tabs from the server.
  const [st, setSt] = useState(null);
  const loadSt = () => api("/stavoklis").then(setSt).catch((e) => notify(e.message, "error"));
  useEffect(() => { loadSt(); }, []);
  const canWrite = !!st?.rakstisana;
  const common = { canWrite, notify, onSaved: loadSt };
  return (
    <div>
      <h2 className="text-xl font-bold">Klasifikācija un virzīšana</h2>
      <p className="text-sm text-gray-600 mb-3">{st?.rezims === "shema"
        ? "Klasifikācijas shēma ar atbildīgajām struktūrvienībām, plūsmas, lomas un termiņa noteikumi un norādes valodas modelim. Struktūrvienību nosaka shēmas lieta; lietvedis to apstiprina vai labo. Noteikumu izmaiņas vispirms tiek saglabātas melnrakstā; pēc pārbaudes tās publicē."
        : "Tēmas, struktūrvienības, virzīšanas un prioritātes noteikumi un norādes valodas modelim. Izmaiņas vispirms tiek saglabātas melnrakstā; pēc pārbaudes tās publicē."}</p>
      {st && !st.rakstisana && <div className="mb-3 text-sm bg-gray-100 border rounded p-2">Skatīšanās režīms: saglabāšana vēl nav ieslēgta (sistēmai nav rakstīšanas piekļuves ProcessGit).</div>}
      {st?.irMelnraksts && <div className="mb-3 text-sm bg-amber-50 border border-amber-200 rounded p-2 flex items-center justify-between">
        <span>Ir nepublicētas izmaiņas. Jaunie iesniegumi vēl tiek apstrādāti ar publicēto versiju.</span>
        <button onClick={() => setTab("izmainas")} className="text-amber-800 underline">Skatīt un publicēt</button></div>}
      <div className="flex flex-wrap gap-1 border-b mb-4">
        {(st?.cilnes || TABS).map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)}
            className={`px-3 py-2 text-sm -mb-px border-b-2 ${tab === id ? "border-emerald-600 text-emerald-700 font-medium" : "border-transparent text-gray-600 hover:text-gray-900"}`}>{label}</button>
        ))}
      </div>
      {["temas", "strukturvienibas", "veidi"].includes(tab) && <ListEditor name={tab} {...common} />}
      {(st?.tabulasCilnem || TABLE_FILE)[tab] && <TableEditor file={(st?.tabulasCilnem || TABLE_FILE)[tab]} {...common} />}
      {tab === "uzvedne" && <PromptEditor {...common} />}
      {tab === "macisanas" && <Learning {...common} />}
      {tab === "testet" && <TestBench notify={notify} />}
      {tab === "izmainas" && <Changes {...common} />}
    </div>
  );
}
