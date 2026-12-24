// Icons and line drawings of the landing page. Decorative: the text beside each one carries the meaning.
const P = {
  text: "M6 3h8l5 5v13H6zM14 3v5h5M9 12h7M9 16h5",
  tag: "M4 4h8l8 8-8 8-8-8zM8.5 8.5h.01",
  summary: "M4 6h16M4 11h16M4 16h9M17 15l1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1z",
  mask: "M4 5h16M4 19h10M4 12h3M11 9.5h9v5h-9z",
  folder: "M3 6h6l2 2h10v11H3zM8 13h8",
  route: "M5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM19 21a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM7 5h7a3.5 3.5 0 0 1 0 7h-4a3.5 3.5 0 0 0 0 7h7",
  reply: "M9 7 4 12l5 5M4 12h10a6 6 0 0 1 6 6v1",
  inbox: "M4 13 6 4h12l2 9v7H4zM4 13h5l1.5 3h3L15 13h5",
  agent: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4M10.5 10.5h3v3h-3z",
  rules: "M12 3 21 8l-9 5-9-5zM3 12.5l9 5 9-5M3 17l9 5 9-5",
  person: "M12 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-5 3-7 8-7s8 2 8 7",
  approve: "M10 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM3 21c0-5 2.5-7 7-7 1.5 0 2.7.2 3.7.7M14.5 19l2.2 2.2L21 16.5",
  db: "M4 6c0-4 16-4 16 0s-16 4-16 0v12c0 4 16 4 16 0V6M4 12c0 4 16 4 16 0",
  plug: "M9 3v5M15 3v5M6 8h12v4a6 6 0 0 1-12 0zM12 18v3",
  shield: "M12 3 20 6v6c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V6zM8.5 12l2.5 2.5 4.5-5",
  process: "M3 4h7v5H3zM14 15h7v5h-7zM10 6.5h5.5a2 2 0 0 1 2 2V15",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16 16l5 5",
  cycle: "M20 11a8 8 0 0 0-14.5-4L3 9.5M3 4v5.5h5.5M4 13a8 8 0 0 0 14.5 4l2.5-2.5M21 20v-5.5h-5.5",
  archive: "M3 4h18v5H3zM5 9v11h14V9M10 13h4",
  mail: "M3 5h18v14H3zM3 6l9 7 9-7",
  at: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM16 8v5.5a2.5 2.5 0 0 0 5 0V12a9 9 0 1 0-3.5 7",
  task: "M4 4h16v16H4zM8 12l3 3 5-6",
  sign: "M3 20h18M5 16c5-1 9-12 11-12s0 6-4 9c3-2 4 2 7 1",
  registry: "M4 21V8l8-5 8 5v13M4 21h16M9 21v-6h6v6M8 11h.01M12 11h.01M16 11h.01",
  erp: "M4 20V10M10 20V4M16 20v-8M21 20H3",
  open: "M9 8l-5 4 5 4M15 8l5 4-5 4M13 5l-2 14",
  check: "M5 12.5 10 17.5 19.5 7",
  plus: "M12 5v14M5 12h14",
};
export function I({ n, className = "" }) {
  return <svg className={"i " + className} viewBox="0 0 24 24" aria-hidden="true"><path d={P[n]} /></svg>;
}

/* Large relief of the folded sheet from the OpenDMS mark, behind the hero scene. */
export function Emboss() {
  return (
    <svg className="emboss" viewBox="0 0 640 760" aria-hidden="true">
      <defs>
        <linearGradient id="em1" gradientUnits="userSpaceOnUse" x1="80" y1="60" x2="600" y2="720"><stop offset="0" stopColor="#fff" /><stop offset="1" stopColor="#dfe5fc" /></linearGradient>
        <linearGradient id="em2" gradientUnits="userSpaceOnUse" x1="400" y1="80" x2="560" y2="240"><stop offset="0" stopColor="#cfd8f8" /><stop offset="1" stopColor="#f4f6ff" /></linearGradient>
        <filter id="ems" x="-20%" y="-20%" width="150%" height="150%">
          <feDropShadow dx="-8" dy="-8" stdDeviation="8" floodColor="#fff" floodOpacity="1" />
          <feDropShadow dx="16" dy="26" stdDeviation="24" floodColor="#7688d4" floodOpacity=".34" />
        </filter>
      </defs>
      <path filter="url(#ems)" fill="url(#em1)" d="M110 60h290a30 30 0 0 1 21 9l150 150a30 30 0 0 1 9 21v430a44 44 0 0 1-44 44H110a44 44 0 0 1-44-44V104a44 44 0 0 1 44-44z" />
      <path filter="url(#ems)" fill="url(#em2)" d="M412 62v132a40 40 0 0 0 40 40h126c-1-6-3-11-7-15L421 69c-3-3-6-5-9-7z" />
    </svg>
  );
}

export function ProcessDrawing({ labels }) {
  const box = (x, y, t, c) => (
    <g key={t}><rect x={x} y={y} width="128" height="46" rx="8" fill="#fff" stroke={c} strokeWidth="1.8" />
      {(t.length > 16 ? t.split(" ") : [t]).map((w, i, a) => <text key={w} x={x + 64} y={y + (a.length > 1 ? 20 + i * 16 : 28)} textAnchor="middle" fontSize="13" fontWeight="650" fill="#0f2342">{w}</text>)}</g>);
  return (
    <svg viewBox="0 0 330 290" aria-hidden="true" fontFamily="inherit">
      <g fill="none" stroke="#7f93b3" strokeWidth="1.8"><path d="M99 27v18M99 91v24M99 161v20M119 201h47v-20h28M99 221v14h0" />
        <path d="M187 176l8 5-8 5M94 108l5 8 5-8M94 38l5 8 5-8M94 174l5 8 5-8M94 229l5 8 5-8" /></g>
      <circle cx="99" cy="16" r="11" fill="#fff" stroke="#0b8577" strokeWidth="2" />
      {box(35, 45, labels[0], "#2a5fe6")}{box(35, 115, labels[1], "#6a50d3")}
      <path d="m99 181 20 20-20 20-20-20z" fill="#fff" stroke="#b3640a" strokeWidth="2" />
      <path d="m93 195 12 12m0-12-12 12" stroke="#b3640a" strokeWidth="2" />
      {box(35, 238, labels[2], "#0b8577")}{box(196, 158, labels[3], "#0b8577")}
    </svg>
  );
}

export function Building({ kind, className = "" }) {
  const d = {
    hall: "M12 92h104M20 92V52h88v40M14 52 64 28l50 24zM64 28V8M64 8h16v9H64M34 60v32M50 60v32M78 60v32M94 60v32M58 92V72h12v20",
    ministry: "M8 92h112M16 92V44h96v48M8 44h112L64 14zM28 52v32M44 52v32M84 52v32M100 52v32M16 84h96M58 84V60h12v24",
    company: "M8 92h112M18 92V46h30M48 92V14h38v78M86 38h24v54M58 26h6M70 26h6M58 40h6M70 40h6M58 54h6M70 54h6M62 92V74h10v18M28 58h8M28 72h8M96 50h6M96 64h6M96 78h6",
  }[kind];
  return <svg className={"art " + className} viewBox="0 0 128 100" aria-hidden="true"><path d={d} /></svg>;
}

/* Four ways of using the system. */
export function OptionDrawing({ i }) {
  const doc = (x, y, c = "currentColor") => <path d={`M${x} ${y}h14l8 8v22H${x}zM${x + 14} ${y}v8h8`} stroke={c} fill="#fff" />;
  const B = "#2a5fe6", T = "#0b8577";
  return (
    <svg className="art" viewBox="0 0 170 110" aria-hidden="true">
      {i === 0 && <><path d="M85 42v20M30 78V62h110v16M85 62v16" />{doc(74, 8, B)}
        {[14, 69, 124].map((x) => <rect key={x} x={x} y="78" width="32" height="22" rx="4" fill="#fff" />)}</>}
      {i === 1 && <>{doc(10, 38, B)}<path d="M42 55h14M110 55h14M51 50l5 5-5 5M119 50l5 5-5 5" /><rect x="64" y="33" width="40" height="44" rx="9" stroke={B} fill="#e8effe" />
        <path d="m75 55 7 7 12-14" stroke={B} /><rect x="130" y="25" width="34" height="60" rx="4" fill="#fff" /><path d="M138 38h18M138 50h18M138 62h10" /></>}
      {i === 2 && <><path d="M36 28 70 46M134 28l-34 18M36 86l34-20M134 86l-34-20" />{[[12, 8], [126, 8], [12, 76], [126, 76]].map(([x, y]) => <rect key={x + "" + y} x={x} y={y} width="32" height="24" rx="4" fill="#fff" />)}
        <path d="M64 44c0-12 42-12 42 0v24c0 12-42 12-42 0z" stroke={T} fill="#e0f4f1" /><path d="M64 44c0 12 42 12 42 0M64 56c0 12 42 12 42 0" stroke={T} /></>}
      {i === 3 && <>{[14, 112].map((x) => <g key={x}><rect x={x} y="32" width="44" height="44" rx="9" stroke={B} fill="#e8effe" /><path d={`M${x + 14} 46h16v16H${x + 14}zM${x + 12} 32v-8M${x + 22} 32v-8M${x + 32} 32v-8M${x + 12} 76v8M${x + 22} 76v8M${x + 32} 76v8`} stroke={B} /></g>)}
        <path d="M66 46h36M96 40l6 6-6 6M104 64H68M74 58l-6 6 6 6" stroke={T} /></>}
    </svg>
  );
}
