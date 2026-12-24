// DOCX satura skatītājs: Word datni attēlo pārlūkā (izkārtojums, tabulas, formatējums),
// neko nesūtot ārpus DVS. Bibliotēka (docx-preview) ielādējas tikai tad, kad atver .docx.
import { useEffect, useRef, useState } from "react";

export const isDocx = (name, mediaType = "") =>
  /\.docx$/i.test(name || "") || mediaType.includes("wordprocessingml");

export default function DocxView({ blob }) {
  const ref = useRef(null);
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(true);
  useEffect(() => {
    let alive = true;
    setErr(null); setBusy(true);
    if (ref.current) ref.current.innerHTML = "";
    import("docx-preview")
      .then(({ renderAsync }) => renderAsync(blob, ref.current, null, {
        inWrapper: true, breakPages: true, ignoreLastRenderedPageBreak: true,
        renderHeaders: true, renderFooters: true, renderFootnotes: true, experimental: false,
      }))
      .then(() => {
        // Iesniegtā datne nav uzticama: nekādu javascript: saišu, saites atveras jaunā cilnē
        ref.current?.querySelectorAll("a[href]").forEach((a) => {
          if (/^\s*javascript:/i.test(a.getAttribute("href"))) a.removeAttribute("href");
          else { a.target = "_blank"; a.rel = "noopener noreferrer"; }
        });
      })
      .catch((e) => alive && setErr(e.message || String(e)))
      .finally(() => alive && setBusy(false));
    return () => { alive = false; };
  }, [blob]);
  return (
    <div className="bg-gray-100 overflow-auto max-h-[75vh]">
      {busy && <div className="p-3 text-xs text-gray-400">Atver dokumentu…</div>}
      {err && <div className="p-3 text-xs text-red-600">Dokumentu neizdevās attēlot: {err}. To var lejupielādēt.</div>}
      <div ref={ref} />
    </div>
  );
}
