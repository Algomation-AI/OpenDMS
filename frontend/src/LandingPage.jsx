// Landing page — bilingual (LV/EN). The text lives in landingCopy.js.

import { useEffect, useState } from "react";
import BrandMark from "./BrandMark.jsx";
import Icon from "./Icon.jsx";
import COPY from "./landingCopy.js";

const GH = "https://github.com/Algomation-AI/OpenDMS";
// Where the demo, contact and partner buttons lead. Can be a mailto: address.
const CONTACT = GH + "/issues/new";
const ACCENT = "#0d7c66";

const ext = { target: "_blank", rel: "noreferrer" };

function Section({ id, title, intro, tint, children }) {
  return (
    <section id={id} className={"scroll-mt-16 px-6 py-14 sm:py-16 " + (tint ? "bg-ink-50 border-y border-ink-100" : "")}>
      <div className="mx-auto max-w-6xl">
        <h2 className="text-2xl font-bold tracking-tight text-ink-900">{title}</h2>
        {intro && <p className="mt-3 text-lg text-ink-600 max-w-3xl leading-relaxed">{intro}</p>}
        <div className="mt-8">{children}</div>
      </div>
    </section>
  );
}

/* Name and description, side by side on wide screens and stacked on a phone. */
function Rows({ rows }) {
  return (
    <dl className="border-t border-ink-200">
      {rows.map(([h, b]) => (
        <div key={h} className="grid gap-1 border-b border-ink-200 py-3.5 md:grid-cols-[18rem_1fr] md:gap-8">
          <dt className="text-[15px] font-semibold text-ink-900">{h}</dt>
          <dd className="text-[15px] text-ink-600 leading-relaxed">{b}</dd>
        </div>
      ))}
    </dl>
  );
}

function List({ items }) {
  return (
    <ul className="space-y-2">
      {items.map((x) => (
        <li key={x} className="flex gap-2.5 text-[15px] text-ink-600 leading-relaxed">
          <span className="mt-[9px] h-1.5 w-1.5 rounded-full shrink-0" style={{ background: ACCENT }} />
          <span>{x}</span>
        </li>
      ))}
    </ul>
  );
}

function Architecture({ levels, label }) {
  return (
    <div role="group" aria-label={label} className="mb-10">
      {levels.map((l, i) => (
        <div key={l.name}>
          {i > 0 && <div aria-hidden="true" className="mx-auto h-4 w-px bg-ink-300" />}
          <div className={"rounded-lg border p-4 " + (i === 1 ? "border-brand-600 bg-brand-50" : "border-ink-200 bg-ink-50")}>
            <div className="text-[15px] font-semibold text-ink-900">{l.name}</div>
            <ul className={"mt-3 grid grid-cols-2 gap-2 " + (l.items.length === 5 ? "lg:grid-cols-5" : "lg:grid-cols-4")}>
              {l.items.map((x) => (
                <li key={x} className="flex items-center justify-center rounded border border-ink-200 bg-white px-2 py-2 text-center text-sm text-ink-800">{x}</li>
              ))}
            </ul>
          </div>
        </div>
      ))}
    </div>
  );
}

function Table({ head, rows, minWidth }) {
  return (
    <div className="overflow-x-auto rounded-lg border border-ink-200 bg-white">
      <table className="w-full text-left text-sm" style={{ minWidth }}>
        <thead className="bg-ink-50">
          <tr>{head.map((h, i) => <th key={i} scope="col" className="px-4 py-3 font-semibold text-ink-900">{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r[0]} className="border-t border-ink-100 align-top">
              {r.map((c, i) => i === 0
                ? <th key={i} scope="row" className="px-4 py-3 font-medium text-ink-900">{c}</th>
                : <td key={i} className="px-4 py-3 text-ink-600">{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function initialLang() {
  return new URLSearchParams(window.location.search).get("lang") === "en" ? "en" : "lv";
}

export default function LandingPage({ onLoginClick }) {
  const [lang, setLang] = useState(initialLang);
  const t = COPY[lang];
  const anchors = ["features", "architecture", "integrations", "editions"];

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = t.seo.title;
    document.querySelector('meta[name="description"]')?.setAttribute("content", t.seo.description);
  }, [lang, t]);

  const pick = (l) => {
    setLang(l);
    window.history.replaceState(null, "", (l === "en" ? "?lang=en" : window.location.pathname) + window.location.hash);
  };

  return (
    <div className="min-h-screen bg-white text-ink-800">
      <header className="sticky top-0 z-40 bg-white/95 backdrop-blur border-b border-ink-100">
        <div className="mx-auto max-w-6xl px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <BrandMark size={34} color={ACCENT} className="rounded-md" />
            <span className="text-lg font-semibold text-ink-900">OpenDMS</span>
          </div>
          <nav className="flex items-center gap-5 text-sm">
            {t.ui.nav.map((n, i) => (
              <a key={n} href={"#" + anchors[i]} className="hidden lg:inline text-ink-600 hover:text-ink-900 transition-colors">{n}</a>
            ))}
            <div className="flex rounded-md border border-ink-200 overflow-hidden" role="group" aria-label={t.ui.langLabel}>
              {["lv", "en"].map((l) => (
                <button key={l} onClick={() => pick(l)} aria-pressed={lang === l}
                  className={"px-2.5 py-1.5 text-2xs font-semibold uppercase transition-colors cursor-pointer " +
                    (lang === l ? "text-white" : "text-ink-600 hover:bg-ink-50")}
                  style={lang === l ? { background: ACCENT } : undefined}>{l}</button>
              ))}
            </div>
            <button onClick={onLoginClick} className="btn-quiet">{t.ui.login}</button>
          </nav>
        </div>
      </header>

      <main>
        <section className="px-6 pt-16 pb-14 sm:pt-20">
          <div className="mx-auto max-w-6xl">
            <h1 className="max-w-3xl text-3xl sm:text-[2.6rem] font-bold tracking-tight leading-[1.15] text-ink-900">{t.hero.title}</h1>
            <p className="mt-5 max-w-3xl text-lg text-ink-600 leading-relaxed">{t.hero.body}</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <a href={CONTACT} {...ext} className="btn-primary px-5 py-2.5">{t.hero.buttons[0]}</a>
              <a href={GH} {...ext} className="btn-quiet px-5 py-2.5">{t.hero.buttons[1]} <Icon name="chevron" size={14} /></a>
            </div>
            <ul className="mt-6 flex flex-wrap gap-x-6 gap-y-1 text-sm text-ink-500">
              {t.hero.facts.map((f) => <li key={f}>{f}</li>)}
            </ul>
          </div>
        </section>

        <Section id="preprocessing" title={t.pre.title} intro={t.pre.body} tint><Rows rows={t.pre.rows} /></Section>

        <Section id="architecture" title={t.arch.title} intro={t.arch.body}>
          <Architecture levels={t.arch.levels} label={t.arch.title} />
          <Rows rows={t.arch.rows} />
        </Section>

        <Section id="features" title={t.features.title} intro={t.features.body} tint>
          <div className="grid gap-x-12 gap-y-10 md:grid-cols-2">
            {t.features.groups.map(([h, items]) => (
              <div key={h}>
                <h3 className="mb-3 text-lg font-semibold text-ink-900">{h}</h3>
                <List items={items} />
              </div>
            ))}
          </div>
        </Section>

        <Section id="integrations" title={t.integr.title} intro={t.integr.body}>
          <Table head={t.integr.head} rows={t.integr.rows} minWidth="38rem" />
        </Section>

        <Section id="options" title={t.options.title} tint><Rows rows={t.options.rows} /></Section>

        <section className="px-6 py-14 sm:py-16">
          <div className="mx-auto grid max-w-6xl gap-12 md:grid-cols-2">
            {[t.oversight, t.open].map((s) => (
              <div key={s.title}>
                <h2 className="mb-5 text-2xl font-bold tracking-tight text-ink-900">{s.title}</h2>
                <List items={s.list} />
              </div>
            ))}
          </div>
        </section>

        <Section id="editions" title={t.editions.title} tint>
          <Table head={t.editions.head} rows={t.editions.rows} minWidth="36rem" />
          <div className="mt-6 flex flex-wrap gap-3">
            <a href={GH} {...ext} className="btn-primary px-5 py-2.5">{t.editions.buttons[0]}</a>
            <a href={CONTACT} {...ext} className="btn-quiet px-5 py-2.5">{t.editions.buttons[1]}</a>
          </div>
        </Section>

        <Section id="sectors" title={t.sectors.title}><Rows rows={t.sectors.rows} /></Section>

        <Section id="support" title={t.support.title} intro={t.support.body[0]} tint>
          <p className="-mt-4 max-w-3xl text-lg text-ink-600 leading-relaxed">{t.support.body[1]}</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <a href={CONTACT} {...ext} className="btn-primary px-5 py-2.5">{t.support.buttons[0]}</a>
            <a href={CONTACT} {...ext} className="btn-quiet px-5 py-2.5">{t.support.buttons[1]}</a>
          </div>
        </Section>

        <Section id="faq" title={t.faq.title}><Rows rows={t.faq.rows} /></Section>

        <Section id="demo" title={t.demo.title} intro={t.demo.body} tint>
          <a href={CONTACT} {...ext} className="btn-primary px-5 py-2.5">{t.demo.button}</a>
        </Section>
      </main>

      <footer className="px-6 py-8">
        <div className="mx-auto max-w-6xl flex flex-wrap items-center justify-between gap-4 text-sm text-ink-500">
          <span>{t.footer.join(" · ")}</span>
          <a href={GH} {...ext} className="hover:text-ink-900 transition-colors">{t.ui.source}</a>
        </div>
      </footer>
    </div>
  );
}
