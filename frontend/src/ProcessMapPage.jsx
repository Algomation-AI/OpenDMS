// Procesa karte — the institution's document flow drawn from its UAPF process package (BPMN in
// ProcessGit), with the live count of documents at each step and how they were classified and
// distributed. Structure diagram: boxes,
// pan/zoom viewport, side panel and legend; the layout is a layered graph instead of a tree.

import { useEffect, useRef } from "react";
import "./procesa-karte.css";

const TYPES = {
  start: ["Sākuma notikums", "Procesa sākums: dokuments ir saņemts DVS."],
  end: ["Beigu notikums", "Procesa beigas šajā zarā."],
  service: ["Automātisks solis", "Solis, ko DVS izpilda automātiski (servisa uzdevums procesa paketē)."],
  rule: ["Lēmumu tabula (DMN)", "Solis, kurā iznākumu nosaka procesa paketes lēmumu tabula (DMN)."],
  user: ["Cilvēka uzdevums", "Solis, kurā jārīkojas darbiniekam (lietvedim)."],
  gateway: ["Izvēle", "Vārteja: turpmāko ceļu nosaka līnijas nosacījums."],
  event: ["Starpnotikums", ""],
  call: ["Apakšprocess", ""],
  out: ["Iznākums", "Kā šīs DVS dokumenti sadalījušies pēc šī soļa rezultāta."],
};
const ST = [["notiek", "apstrādē", "go"], ["gaida", "gaida cilvēku", "dl"], ["rinda", "rindā", ""], ["kluda", "kļūda", "no"], ["pabeigts", "pabeigti", "ok"]];
const W = 230, H = 70;

function mount(root, api, navigate) {
  const $ = s => root.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const fmt = n => n == null ? "" : Number(n).toLocaleString("lv-LV");
  let D = null, N = {}, preds = {}, succs = {}, LAYER = {}, LANE = {}, POS = {}, maxLane = 0;
  let open = new Set(), sel = null, orient = "v", k = 1, tx = 20, ty = 20, pakete = null, alive = true, timer = null;
  const GAP_B = () => orient === "h" ? 34 : 44, GAP_D = () => orient === "h" ? 64 : 50;

  const store = (key, v) => { try { v == null ? localStorage.getItem(key) : localStorage.setItem(key, v); } catch (e) {} };
  const read = key => { try { return localStorage.getItem(key) || ""; } catch (e) { return ""; } };
  function boxState(el, btn, key, v) {
    el.classList.toggle("min", v === "min"); el.classList.toggle("max", v === "max");
    btn.textContent = v === "min" ? "+" : "–"; store(key, v);
  }
  [["#side", "#s-min", "#s-max", "pk-side"], ["#lgbox", "#l-min", "#l-max", "pk-lg"]].forEach(([b, mn, mx, key]) => {
    const el = $(b);
    $(mn).onclick = () => boxState(el, $(mn), key, el.classList.contains("min") ? "" : "min");
    $(mx).onclick = () => boxState(el, $(mn), key, el.classList.contains("max") ? "" : "max");
    boxState(el, $(mn), key, read(key));
  });

  // ---------- data ----------
  function build(d) {
    D = d; N = {}; preds = {}; succs = {};
    d.nodes.forEach(n => { N[n.id] = {...n, kind: "step"}; preds[n.id] = []; succs[n.id] = []; });
    d.flows.forEach(f => { if (N[f.s] && N[f.t]) { succs[f.s].push(f); preds[f.t].push(f); } });
    d.nodes.forEach(n => (n.iznakumi || []).forEach(o => {
      const id = `o:${n.id}:${o.kods}`;
      N[id] = {id, kind: "out", type: "out", parent: n.id, name: [o.kods, o.nosaukums].filter(Boolean).join(" "), ...o};
    }));
  }
  const outs = id => (N[id] && N[id].iznakumi || []).map(o => `o:${id}:${o.kods}`).filter(x => N[x]);

  // ---------- layered layout ----------
  function layers() {
    LAYER = {}; LANE = {};
    const ids = D.nodes.map(n => n.id), indeg = {}, order = [];
    ids.forEach(i => { indeg[i] = preds[i].length; });
    const q = ids.filter(i => !indeg[i]);
    const seen = new Set();
    while (q.length || order.length < ids.length) {
      if (!q.length) { const r = ids.find(i => !seen.has(i)); q.push(r); }   // a cycle: take the next unplaced step
      const x = q.shift(); if (seen.has(x)) continue; seen.add(x); order.push(x);
      succs[x].forEach(f => { indeg[f.t] -= 1; if (indeg[f.t] <= 0 && !seen.has(f.t)) q.push(f.t); });
    }
    order.forEach(x => {
      const ps = preds[x].map(f => f.s).filter(p => LAYER[p] != null);
      LAYER[x] = ps.length ? Math.max(...ps.map(p => LAYER[p] + 1)) : 0;
    });
    const used = new Set();
    order.forEach(x => {
      const ps = preds[x].map(f => f.s).filter(p => LANE[p] != null);
      let want = 0;
      if (ps.length === 1) want = LANE[ps[0]] + Math.max(0, succs[ps[0]].findIndex(f => f.t === x));
      else if (ps.length > 1) want = Math.min(...ps.map(p => LANE[p]));
      while (used.has(LAYER[x] + ":" + want)) want += 1;
      LANE[x] = want; used.add(LAYER[x] + ":" + want);
    });
    maxLane = Math.max(0, ...Object.values(LANE));
  }
  function layout() {
    POS = {};
    const bU = (orient === "h" ? H : W) + GAP_B(), dU = (orient === "h" ? W : H) + GAP_D();
    D.nodes.forEach(n => {
      const a = LAYER[n.id] * dU, b = LANE[n.id] * bU;
      POS[n.id] = orient === "h" ? {x: a, y: b} : {x: b, y: a};
    });
    // outcomes of the open steps: in a column beside the flow, each group level with its step
    const base = (maxLane + 1) * bU + 50;
    let cur = 0;
    D.nodes.filter(n => open.has(n.id) && outs(n.id).length).sort((a, b) => LAYER[a.id] - LAYER[b.id]).forEach(n => {
      const p = POS[n.id]; cur = Math.max(cur, orient === "h" ? p.x : p.y);
      outs(n.id).forEach(o => {
        POS[o] = orient === "h" ? {x: cur, y: base} : {x: base, y: cur};
        cur += (orient === "h" ? W : H) + 10;
      });
      cur += 18;
    });
  }
  const free = (lane, l1, l2) => !D.nodes.some(n => LANE[n.id] === lane && LAYER[n.id] > l1 && LAYER[n.id] < l2);
  function edge(f) {
    const a = POS[f.s], b = POS[f.t], la = LAYER[f.s], lb = LAYER[f.t], g = GAP_D() / 2, side = GAP_B() / 2;
    let d, lx, ly, anchor;
    if (orient === "v") {
      const x1 = a.x + W / 2, y1 = a.y + H, x2 = b.x + W / 2, y2 = b.y;
      if (lb <= la) { const xs = Math.max(a.x, b.x) + W + side; d = `M${a.x + W},${a.y + H / 2}H${xs}V${b.y + H / 2}H${b.x + W}`; }
      else if (LANE[f.s] === LANE[f.t] && !free(LANE[f.s], la, lb)) { const xs = a.x + W + side; d = `M${x1},${y1}V${y1 + g}H${xs}V${y2 - g}H${x2}V${y2}`; }
      else { const my = LANE[f.s] !== LANE[f.t] && lb - la > 1 && free(LANE[f.s], la, lb) ? y2 - g : y1 + g; d = `M${x1},${y1}V${my}H${x2}V${y2}`; }
      lx = x2 + 6; ly = y2 - 6; anchor = "start";
    } else {
      const x1 = a.x + W, y1 = a.y + H / 2, x2 = b.x, y2 = b.y + H / 2;
      if (lb <= la) { const ys = Math.max(a.y, b.y) + H + side; d = `M${a.x + W / 2},${a.y + H}V${ys}H${b.x + W / 2}V${b.y + H}`; }
      else if (LANE[f.s] === LANE[f.t] && !free(LANE[f.s], la, lb)) { const ys = a.y + H + side; d = `M${x1},${y1}H${x1 + g}V${ys}H${x2 - g}V${y2}H${x2}`; }
      else { const mx = LANE[f.s] !== LANE[f.t] && lb - la > 1 && free(LANE[f.s], la, lb) ? x2 - g : x1 + g; d = `M${x1},${y1}H${mx}V${y2}H${x2}`; }
      lx = x2 - 6; ly = y2 - 8; anchor = "end";
    }
    const hot = sel && (f.s === sel || f.t === sel);
    return `<path class="${hot ? "hot" : ""}" d="${d}"/>` + (f.name ? `<text class="fl" x="${lx}" y="${ly}" text-anchor="${anchor}">${esc(f.name)}</text>` : "");
  }
  function outEdge(o) {
    const a = POS[N[o].parent], b = POS[o];
    if (orient === "v") { const mx = b.x - 22; return `<path class="out" d="M${a.x + W},${a.y + H / 2}H${mx}V${b.y + H / 2}H${b.x}"/>`; }
    const my = b.y - 22; return `<path class="out" d="M${a.x + W / 2},${a.y + H}V${my}H${b.x + W / 2}V${b.y}"/>`;
  }
  function boxHtml(n) {
    const p = POS[n.id], badges = [];
    let ty = (TYPES[n.type] || TYPES.service)[0], cls = "";
    if (n.kind === "out") {
      ty += " · " + (N[n.parent].iznakumuVirsraksts || N[n.parent].name);
      badges.push(`<span class="b">${fmt(n.n)} dok.</span>`);
    } else {
      if (n.decision) ty += " · " + n.decision;
      ST.forEach(([key, lab, c]) => { const v = (n.live || {})[key]; if (v) badges.push(`<span class="b ${c}">${fmt(v)} ${lab}</span>`); });
      if (n.type === "start" || n.type === "end") cls = "k";
      if (n.type === "gateway") cls = "grp";
    }
    let tg = "";
    const o = n.kind === "step" ? outs(n.id) : [];
    if (o.length) {
      const isOpen = open.has(n.id);
      const x = orient === "v" ? p.x + W - 11 : p.x + W / 2 - (isOpen ? 11 : 16), y = orient === "v" ? p.y + H / 2 - 11 : p.y + H - 11;
      tg = `<div class="tg ${isOpen ? "" : "more"}" data-tg="${esc(n.id)}" style="left:${x}px;top:${y}px" title="${isOpen ? "Aizvērt iznākumus" : "Rādīt " + o.length + " iznākumus"}">${isOpen ? "–" : "+" + o.length}</div>`;
    }
    return `<div class="bx ${cls} ${sel === n.id ? "sel" : ""}" data-id="${esc(n.id)}" style="left:${p.x}px;top:${p.y}px;--tc:var(--t-${n.type})" title="${esc(n.name)}">
      <span class="ty">${esc(ty)}</span><span class="nm">${esc(n.name || n.id)}</span><span class="bd">${badges.join("")}</span></div>${tg}`;
  }
  function render() {
    layers(); layout();
    const ids = Object.keys(POS);
    let maxX = 0, maxY = 0;
    ids.forEach(i => { maxX = Math.max(maxX, POS[i].x + W); maxY = Math.max(maxY, POS[i].y + H); });
    const paths = D.flows.filter(f => POS[f.s] && POS[f.t]).map(edge).concat(ids.filter(i => N[i].kind === "out").map(outEdge));
    $("#stage").innerHTML = `<svg width="${maxX + 60}" height="${maxY + 60}">${paths.join("")}</svg>` + ids.map(i => boxHtml(N[i])).join("");
    $("#stage").style.width = (maxX + 60) + "px"; $("#stage").style.height = (maxY + 60) + "px";
    apply();
    const steps = D.nodes.length, shown = ids.length - steps;
    $("#hint").textContent = `${fmt(steps)} procesa soļi${shown ? ", " + fmt(shown) + " iznākumi" : ""} · ${fmt(D.dokumenti)} dokumenti šajā procesā`
      + (D.nezinams ? ` (${fmt(D.nezinams)} solī, kura paketē vairs nav)` : "") + ` · atjaunots ${new Date(D.laiks).toLocaleTimeString("lv-LV")}`;
  }
  const apply = () => { $("#stage").style.transform = `translate(${tx}px,${ty}px) scale(${k})`; };
  function center(id) {
    const p = POS[id], vp = $("#vp"); if (!p) return;
    tx = vp.clientWidth / 2 - (p.x + W / 2) * k; ty = vp.clientHeight / 2 - (p.y + H / 2) * k;
    if (orient === "v") ty = Math.min(ty, 30); else tx = Math.min(tx, 30);
    apply();
  }
  function fitAll() {
    const vp = $("#vp"), w = parseFloat($("#stage").style.width), h = parseFloat($("#stage").style.height);
    k = Math.max(0.15, Math.min(1, (vp.clientWidth - 30) / w, (vp.clientHeight - 30) / h));
    tx = (vp.clientWidth - w * k) / 2; ty = Math.max(10, (vp.clientHeight - h * k) / 2); apply();
  }
  function zoom(f, cx, cy) {
    const vp = $("#vp"); cx ??= vp.clientWidth / 2; cy ??= vp.clientHeight / 2;
    const nk = Math.max(0.15, Math.min(2, k * f));
    tx = cx - (cx - tx) * nk / k; ty = cy - (cy - ty) * nk / k; k = nk; apply();
  }
  function toggle(id) {
    const before = POS[id];
    open.has(id) ? open.delete(id) : open.add(id);
    render();
    const after = POS[id];
    if (before && after) { tx += (before.x - after.x) * k; ty += (before.y - after.y) * k; apply(); }
  }
  function select(id) {
    sel = id; render(); detail(N[id]);
  }
  function reveal(id) {
    if (N[id] && N[id].kind === "out") open.add(N[id].parent);
    render(); select(id); center(id);
  }
  const slug = d => d.uid || String(d.nr || d.id).replace(/\//g, "-");
  function docTable(docs, withState) {
    if (!docs || !docs.length) return "";
    const lab = Object.fromEntries(ST.map(([a, b]) => [a, b]));
    return `<table class="pt"><thead><tr><th>Nr.</th><th>Dokuments</th>${withState ? "<th>Stāvoklis</th>" : ""}</tr></thead><tbody>${docs.map(d => `<tr>
      <td style="white-space:nowrap"><a data-doc="${esc(slug(d))}">${esc(d.nr || "#" + d.id)}</a></td><td>${esc(d.title)}</td>${withState ? `<td>${esc(lab[d.stavoklis] || d.stavoklis || "")}</td>` : ""}</tr>`).join("")}</tbody></table>`;
  }
  const flowText = (f, other) => `<a data-go="${esc(other)}">${esc(N[other].name || other)}</a>` + (f.name ? ` — <b>${esc(f.name)}</b>` : "")
    + (f.cond ? `<div class="pth"><code>${esc(f.cond)}</code></div>` : "");
  function detail(n) {
    if (!n) { $("#detail").innerHTML = ""; return; }
    const [lab, law] = TYPES[n.type] || TYPES.service;
    if (n.kind === "out") {
      const par = N[n.parent];
      $("#detail").innerHTML = `<div class="pth">${esc(D.process.name)} › ${esc(par.name)}</div><h3>${esc(n.name)}</h3>
        <dl><dt>Veids</dt><dd>${esc(lab)} · ${esc(par.iznakumuVirsraksts || "")}</dd><dt>Solis</dt><dd><a data-go="${esc(par.id)}">${esc(par.name)}</a></dd>
        <dt>Kods</dt><dd><code>${esc(n.kods)}</code></dd><dt>Dokumenti</dt><dd>${fmt(n.n)}</dd></dl>
        <p class="law">${esc(law)}</p>${docTable(n.docs, false)}`;
      return;
    }
    const live = ST.filter(([key]) => (n.live || {})[key]).map(([key, l]) => `${fmt(n.live[key])} ${l}`).join(", ");
    const rows = [
      ["Veids", esc(lab)], ["BPMN ID", `<code>${esc(n.id)}</code>`],
      n.decision ? ["Lēmumu tabula", `<code>${esc(n.decision)}</code> · <a data-nav="/saturs">Klasifikācija un virzīšana</a>`] : null,
      n.capability ? ["Spēja", `<code>${esc(n.capability)}</code>`] : null,
      preds[n.id].length ? ["Iepriekšējais solis", preds[n.id].map(f => flowText(f, f.s)).join("<br>")] : null,
      succs[n.id].length ? ["Nākamais solis", succs[n.id].map(f => flowText(f, f.t)).join("<br>")] : null,
      ["Dokumenti šajā solī", live || "—"],
      outs(n.id).length ? ["Iznākumi", `${fmt(outs(n.id).length)} · <a data-tg2="${esc(n.id)}">${open.has(n.id) ? "aizvērt" : "rādīt kartē"}</a>`] : null,
    ].filter(Boolean);
    const o = outs(n.id).map(x => N[x]);
    $("#detail").innerHTML = `<div class="pth">${esc(D.process.name)}</div><h3>${esc(n.name || n.id)}</h3>
      <dl>${rows.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${b}</dd>`).join("")}</dl>
      ${n.doc || law ? `<p class="law">${esc(n.doc || law)}</p>` : ""}
      ${o.length ? `<p><b>${esc(n.iznakumuVirsraksts || "Iznākumi")}</b></p><table class="pt"><thead><tr><th>Kods</th><th>Nosaukums</th><th>Dok.</th></tr></thead><tbody>
        ${o.map(x => `<tr><td style="white-space:nowrap"><a data-go="${esc(x.id)}">${esc(x.kods)}</a></td><td>${esc(x.nosaukums)}</td><td>${fmt(x.n)}</td></tr>`).join("")}</tbody></table>` : ""}
      ${(n.docs || []).length ? `<p><b>Dokumenti, kas pašlaik ir šajā solī</b></p>${docTable(n.docs, true)}` : ""}`;
  }

  // ---------- interaction ----------
  const vp = $("#vp");
  let drag = null, moved = false;
  vp.addEventListener("pointerdown", e => { drag = {x: e.clientX, y: e.clientY, tx, ty}; moved = false; vp.setPointerCapture(e.pointerId); });
  vp.addEventListener("pointermove", e => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) { moved = true; vp.classList.add("drag"); }
    if (moved) { tx = drag.tx + dx; ty = drag.ty + dy; apply(); }
  });
  vp.addEventListener("pointerup", e => {
    vp.classList.remove("drag"); const wasDrag = moved; drag = null;
    if (wasDrag) return;
    const t = document.elementFromPoint(e.clientX, e.clientY);
    const g = t && t.closest("[data-tg]"); if (g) { toggle(g.dataset.tg); return; }
    const b = t && t.closest(".bx"); if (b) select(b.dataset.id);
  });
  vp.addEventListener("wheel", e => {
    e.preventDefault();
    if (e.ctrlKey || e.metaKey) { const r = vp.getBoundingClientRect(); zoom(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX - r.left, e.clientY - r.top); }
    else { tx -= e.shiftKey ? e.deltaY : e.deltaX; ty -= e.shiftKey ? 0 : e.deltaY; apply(); }
  }, {passive: false});
  const onClick = e => {
    const g = e.target.closest("[data-go]"); if (g) { reveal(g.dataset.go); return; }
    const t2 = e.target.closest("[data-tg2]"); if (t2) { toggle(t2.dataset.tg2); detail(N[sel]); return; }
    const d = e.target.closest("[data-doc]"); if (d) { navigate("/documents/" + d.dataset.doc); return; }
    const nv = e.target.closest("[data-nav]"); if (nv) { navigate(nv.dataset.nav); return; }
    const h = e.target.closest("[data-hit]"); if (h) { $("#hits").style.display = "none"; $("#q").value = ""; reveal(h.dataset.hit); return; }
    if (!e.target.closest(".tools")) $("#hits").style.display = "none";
  };
  root.addEventListener("click", onClick);
  $("#zi").onclick = () => zoom(1.2); $("#zo").onclick = () => zoom(1 / 1.2); $("#fit").onclick = fitAll;
  const setOrient = o => { orient = o; $("#o-h").classList.toggle("on", o === "h"); $("#o-v").classList.toggle("on", o === "v"); render(); center(sel || startId()); };
  $("#o-h").onclick = () => setOrient("h"); $("#o-v").onclick = () => setOrient("v");
  const startId = () => (D.nodes.find(n => n.type === "start") || D.nodes[0] || {}).id;
  const defaultOpen = () => { open = new Set(D.nodes.filter(n => n.id === "ClassifyAgainstScheme" && (n.iznakumi || []).length).map(n => n.id)); };
  $("#reset").onclick = () => { defaultOpen(); k = 1; render(); select(startId()); tx = 20; ty = 20; center(startId()); };
  $("#all").onclick = () => { D.nodes.forEach(n => { if ((n.iznakumi || []).length) open.add(n.id); }); render(); fitAll(); };
  const norm = s => String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  $("#q").addEventListener("input", () => {
    const v = norm($("#q").value.trim()), h = $("#hits");
    if (v.length < 2) { h.style.display = "none"; return; }
    const r = Object.values(N).filter(n => norm(n.name).includes(v) || norm(n.id).includes(v) || norm(n.decision).includes(v)).slice(0, 40);
    h.innerHTML = r.length ? r.map(n => `<div class="hit" data-hit="${esc(n.id)}">${esc(n.name || n.id)}<small>${esc(n.kind === "out" ? N[n.parent].name + " › " + (N[n.parent].iznakumuVirsraksts || "") : (TYPES[n.type] || TYPES.service)[0])}</small></div>`).join("")
      : `<div class="hit">Nav atrasts.</div>`;
    h.style.display = "block";
  });
  $("#pak").addEventListener("change", () => { pakete = $("#pak").value; sel = null; load(true); });

  $("#legend").innerHTML = ["start", "service", "rule", "user", "gateway", "end", "out"]
    .map(t => `<span><i class="sw" style="--tc:var(--t-${t})"></i>${esc(TYPES[t][0])}</span>`).join("")
    + `<span><i class="ln"></i>Secības plūsma (no procesa paketes BPMN); uzraksts — zara nosacījums</span>`
    + `<span><i class="ln o"></i>Dokumentu sadalījums pēc soļa rezultāta</span>`
    + ST.map(([, l, c]) => `<span><i class="sw" style="--tc:${{go: "#1e40af", dl: "#9a3412", no: "#991b1b", ok: "#166534", "": "#64748b"}[c]}"></i>Dokumenti: ${esc(l)}</span>`).join("");

  async function load(first) {
    try {
      const d = await api("/procesa-karte" + (pakete ? "?pakete=" + encodeURIComponent(pakete) : ""));
      if (!alive) return;
      pakete = d.pakete;
      const sp = $("#pak");
      sp.style.display = (d.paketes || []).length > 1 ? "" : "none";
      sp.innerHTML = (d.paketes || []).map(p => `<option value="${esc(p.id)}" ${p.id === d.pakete ? "selected" : ""}>${esc(p.id)} (${fmt(p.dokumenti)})</option>`).join("");
      build(d);
      $("#title").textContent = "Procesa karte — " + d.process.name;
      $("#src").innerHTML = `Avots: procesa pakete <code>${esc(d.pakete)}</code> — ProcessGit <code>${esc(d.repo)}</code>${d.commit ? " @ <code>" + esc(d.commit.slice(0, 7)) + "</code>" : ""}, <code>${esc(d.bpmn)}</code>. `
        + `Skaitļi — šīs DVS procesa izpildes (katram dokumentam pēdējā); iznākumi — dokumentā reģistrētais procesa rezultāts. Karte atjaunojas ik pēc 20 sekundēm.`;
      if (first) { defaultOpen(); render(); select(startId()); tx = 20; ty = 20; center(startId()); }
      else { if (sel && !N[sel]) sel = null; render(); if (sel) detail(N[sel]); }
    } catch (e) {
      if (first) $("#vp").innerHTML = `<p class="err">Neizdevās ielādēt procesa karti (${esc(e.message)}).</p>`;
    }
  }
  load(true);
  timer = setInterval(() => { if (!drag && document.visibilityState === "visible") load(false); }, 20000);
  return () => { alive = false; clearInterval(timer); root.removeEventListener("click", onClick); };
}

export default function ProcessMapPage({ api, navigate }) {
  const ref = useRef(null);
  useEffect(() => mount(ref.current, api, navigate), []);
  return (
    <div className="pkarte" ref={ref}>
      <h1 id="title">Procesa karte</h1>
      <p className="lead">Saņemto dokumentu plūsma, kā to nosaka iestādes procesa pakete (UAPF, ProcessGit). Katra kaste ir procesa solis,
        katra līnija — secības plūsma; skaitļi kastē rāda, cik šīs DVS dokumentu pašlaik ir attiecīgajā solī. Nospiediet <b>+</b>, lai redzētu,
        kā dokumenti sadalījušies pa lietām, struktūrvienībām, lomām un plūsmām; velciet, lai pārvietotu; ritiniet ar Ctrl vai izmantojiet pogas, lai tuvinātu.</p>
      <div className="tools">
        <input id="q" type="search" placeholder="Meklēt soli, lietu vai struktūrvienību…" autoComplete="off" aria-label="Meklēt" />
        <div className="hits" id="hits"></div>
        <select id="pak" aria-label="Procesa pakete" style={{display: "none"}}></select>
        <button className="tb" id="o-h" type="button" title="Plūsma no kreisās uz labo">→ Horizontāli</button>
        <button className="tb on" id="o-v" type="button" title="Plūsma no augšas uz leju">↓ Vertikāli</button>
        <button className="tb" id="zi" type="button" aria-label="Tuvināt">＋</button>
        <button className="tb" id="zo" type="button" aria-label="Tālināt">－</button>
        <button className="tb" id="fit" type="button">Ietilpināt</button>
        <button className="tb" id="all" type="button">Rādīt visus iznākumus</button>
        <button className="tb" id="reset" type="button">Sākums</button>
      </div>
      <div className="wrap">
        <div>
          <div className="vp" id="vp"><div className="stage" id="stage"></div></div>
          <p className="hint" id="hint"></p>
        </div>
        <aside className="side" id="side">
          <div className="shead"><b>Solis</b>
            <button type="button" id="s-max" title="Paplašināt / sašaurināt">⤢</button>
            <button type="button" id="s-min" title="Minimizēt / atvērt">–</button></div>
          <div className="sbody"><div className="panel" id="detail"></div></div>
        </aside>
        <aside className="side lgbox" id="lgbox">
          <div className="shead"><b>Apzīmējumi</b>
            <button type="button" id="l-max" title="Paplašināt / sašaurināt">⤢</button>
            <button type="button" id="l-min" title="Minimizēt / atvērt">–</button></div>
          <div className="sbody"><div className="lg" id="legend"></div></div>
        </aside>
      </div>
      <p className="src" id="src"></p>
    </div>
  );
}
