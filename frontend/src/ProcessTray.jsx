// Procesu gaita — one row per document: is it still being processed, which step it is on, and
// the result. When the document you started is done (routing proposal ready, LV-DOK assigned),
// it opens by itself. Opens on the window event "procesi:atvert" and from the pill in the corner.

import { useEffect, useRef, useState } from "react";

async function api(path) {
  const token = localStorage.getItem("opendms_token") || "";
  const r = await fetch("/api" + path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}

export function openProcesses() { window.dispatchEvent(new Event("procesi:atvert")); }

const ST = {
  notiek: { label: "Apstrādā", cls: "bg-sky-100 text-sky-800", icon: "⟳" },
  gatavs: { label: "Gatavs pārskatīšanai", cls: "bg-amber-100 text-amber-800", icon: "✋" },
  pabeigts: { label: "Pabeigts", cls: "bg-green-100 text-green-800", icon: "✓" },
  kluda: { label: "Kļūda", cls: "bg-red-100 text-red-700", icon: "!" },
};
const PRI = { steidzams: "steidzama", augsts: "augsta", parasts: "parasta" };
const ACTIVE = (s) => s === "gaida" || s === "notiek";
const KEEP_MIN = 10;   // finished documents stay in the list this long

function since(iso) {
  if (!iso) return "";
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  return s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h`;
}

// All runs of one document -> one row.
function byDocument(runs) {
  const m = new Map();
  for (const r of runs) {
    if (!r.document_id) continue;
    const d = m.get(r.document_id) || { id: r.document_id, registration_number: r.registration_number,
                                        doc_uid: r.doc_uid, title: r.title, runs: [] };
    // only the latest run of each process counts (an earlier failed run was retried)
    const prev = d.runs.find(x => x.package_id === r.package_id);
    if (!prev) d.runs.push(r);
    else if ((r.created_at || "") > (prev.created_at || "")) d.runs[d.runs.indexOf(prev)] = r;
    m.set(r.document_id, d);
  }
  const out = [];
  for (const d of m.values()) {
    const main = d.runs.find(r => r.galvenais) || d.runs[0];
    const mainDone = main && !ACTIVE(main.state);
    const busy = d.runs.some(r => ACTIVE(r.state)) || (mainDone && !d.doc_uid && main.state !== "kluda");
    const failed = d.runs.find(r => r.state === "kluda");
    d.main = main;
    d.state = failed && !busy ? "kluda" : busy ? "notiek" : main.state === "gaida-cilveku" ? "gatavs" : "pabeigts";
    d.error = failed?.error;
    d.started = d.runs.reduce((a, r) => (!a || r.created_at < a ? r.created_at : a), null);
    d.finished = d.runs.reduce((a, r) => (!a || r.updated_at > a ? r.updated_at : a), null);
    const cur = d.runs.find(r => ACTIVE(r.state) && r.galvenais) || d.runs.find(r => ACTIVE(r.state));
    d.step = cur ? (cur.step ? `${cur.steps}. solis: ${cur.step}` : "rindā") : (busy ? "piešķir identifikatoru" : "");
    out.push(d);
  }
  return out.sort((a, b) => (a.state === "notiek") === (b.state === "notiek")
    ? (b.started || "").localeCompare(a.started || "") : a.state === "notiek" ? -1 : 1);
}

function Result({ r }) {
  if (!r) return null;
  const parts = [];
  if (r.department) parts.push(<b key="d">{r.department}</b>);
  if (r.visiKodi || r.kods) parts.push(<span key="k">tēmas {r.visiKodi || r.kods}</span>);
  if (r.priority) parts.push(<span key="p">prioritāte {PRI[r.priority] || r.priority}{r.responseDays ? `, ${r.responseDays} d.` : ""}</span>);
  if (!parts.length) return null;
  return <div className="text-xs text-gray-700 mt-0.5">→ {parts.reduce((a, b, i) => (i ? [...a, " · ", b] : [b]), [])}</div>;
}

function loadHidden() { try { return JSON.parse(localStorage.getItem("procesi_slepti") || "[]"); } catch { return []; } }
function saveHidden(ids) { try { localStorage.setItem("procesi_slepti", JSON.stringify(ids.slice(-300))); } catch { /* ignore */ } }

export default function ProcessTray({ onOpenDocument }) {
  const [open, setOpen] = useState(false);
  const [docs, setDocs] = useState([]);
  const [hidden, setHidden] = useState(loadHidden);
  const [, tick] = useState(0);
  const watching = useRef(new Set());   // documents seen in progress in this browser
  const first = useRef(true);

  const load = () => api(`/procesi/gaita?minuti=${KEEP_MIN}`).then((d) => {
    const list = byDocument(d.gaita || []);
    const active = list.filter(x => x.state === "notiek");
    if (!first.current && active.some(x => !watching.current.has(x.id))) setOpen(true);   // something new started
    if (!first.current) active.forEach(x => watching.current.add(x.id));
    first.current = false;
    // documents that were in progress here and are now done
    const done = list.filter(x => x.state !== "notiek" && watching.current.has(x.id));
    done.forEach(x => watching.current.delete(x.id));
    if (done.length === 1 && watching.current.size === 0 && onOpenDocument) {
      onOpenDocument(done[0]);       // one document: open it
      setOpen(true);
    }
    setDocs(list);
  }).catch(() => {});

  useEffect(() => {
    load();
    const onOpen = () => { setOpen(true); setTimeout(load, 800); setTimeout(load, 2500); };
    window.addEventListener("procesi:atvert", onOpen);
    return () => window.removeEventListener("procesi:atvert", onOpen);
  }, []);
  const activeCount = docs.filter(x => x.state === "notiek").length;
  useEffect(() => {
    const ms = activeCount ? 3000 : open ? 8000 : 30000;
    const t = setInterval(() => { load(); tick((x) => x + 1); }, ms);
    return () => clearInterval(t);
  }, [activeCount, open]);

  const shown = docs.filter(x => x.state === "notiek" || !hidden.includes(x.id));
  const clear = () => { const ids = [...hidden, ...docs.filter(x => x.state !== "notiek").map(x => x.id)]; setHidden(ids); saveHidden(ids); };

  return (
    <div className="fixed bottom-4 right-4 z-40 text-sm">
      {open ? (
        <div className="w-[420px] max-h-[60vh] bg-white border rounded-lg shadow-xl flex flex-col">
          <div className="flex items-center justify-between px-3 py-2 border-b">
            <div className="font-semibold">Procesu gaita {activeCount > 0 && <span className="text-sky-700 font-normal">· apstrādā {activeCount}</span>}</div>
            <div className="flex items-center gap-3">
              {shown.some(x => x.state !== "notiek") && <button onClick={clear} className="text-xs text-gray-500 hover:text-gray-800">Notīrīt</button>}
              <button onClick={() => setOpen(false)} className="text-gray-500 hover:text-gray-800" aria-label="Aizvērt">✕</button>
            </div>
          </div>
          <div className="overflow-y-auto divide-y">
            {shown.length === 0 && <div className="p-4 text-gray-500">Šobrīd nekas netiek apstrādāts.</div>}
            {shown.map((d) => {
              const s = ST[d.state];
              return (
                <div key={d.id} className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    <span className={`text-[11px] px-1.5 py-0.5 rounded font-medium whitespace-nowrap ${s.cls}`}>
                      <span className={d.state === "notiek" ? "inline-block animate-spin mr-1" : "mr-1"}>{s.icon}</span>{s.label}
                    </span>
                    <button onClick={() => onOpenDocument && onOpenDocument(d)} className="font-mono text-xs text-emerald-700 hover:underline">{d.registration_number || `#${d.id}`}</button>
                    <span className="truncate text-gray-700" title={d.title}>{d.title}</span>
                  </div>
                  {d.state === "notiek"
                    ? <div className="text-xs text-gray-500 mt-0.5">{d.step} · {since(d.started)}</div>
                    : <div className="text-xs text-gray-500 mt-0.5">pirms {since(d.finished)}</div>}
                  {d.state === "kluda" && d.error && <div className="text-xs text-red-700 mt-0.5">{d.error}</div>}
                  {d.state !== "notiek" && <Result r={d.main?.result} />}
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <button onClick={() => { setOpen(true); load(); }}
          className={`px-3 py-2 rounded-full shadow-lg border ${activeCount ? "bg-sky-600 text-white border-sky-700" : "bg-white text-gray-700"}`}>
          {activeCount ? <><span className="inline-block animate-spin mr-1">⟳</span>apstrādā {activeCount}</> : "Procesu gaita"}
        </button>
      )}
    </div>
  );
}
