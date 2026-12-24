// Landing page — bilingual (LV/EN). Page text: landingCopy.js. Text inside illustrations: landingVisualCopy.js.

import { useEffect, useState } from "react";
import "@fontsource-variable/manrope/wght.css";
import "./landing.css";
import BrandMark from "./BrandMark.jsx";
import CONFIG from "./landingConfig.js";
import COPY from "./landingCopy.js";
import VISUAL from "./landingVisualCopy.js";
import { Building, Emboss, I, OptionDrawing, ProcessDrawing } from "./landingArt.jsx";

const GH = "https://github.com/Algomation-AI/OpenDMS";
// Where the demo, contact and partner buttons lead. Can be a mailto: address.
const CONTACT = GH + "/issues/new";
const MARK = "linear-gradient(145deg,#2a5fe6,#0f9c96)";
const ext = { target: "_blank", rel: "noreferrer" };

const STEPS = [["text", "blue"], ["tag", "blue"], ["summary", "violet"], ["mask", "amber"], ["folder", "violet"], ["route", "teal"], ["reply", "teal"]];
const LEVELS = ["inbox", "agent", "approve", "db", "plug"];
const HUES = ["blue", "violet", "amber", "teal", "blue"];
// Order of landingCopy features.groups; 5 and 6 are shown in the exchange section.
const FEATURES = [[0, "process", "blue"], [1, "tag", "violet"], [2, "folder", "violet"], [3, "search", "blue"], [4, "cycle", "teal"], [7, "archive", "amber"], [8, "shield", "teal"]];
const INTEGRATIONS = ["at", "archive", "registry", "cycle", "mail", "task", "db", "agent", "sign", "registry", "erp"];

/* Items: [label, address or click handler]. Addresses on this site open in the same tab. */
function Buttons({ items }) {
  return <div className="btns">{items.map(([label, to], i) => {
    const cls = "b b" + (i ? 2 : 1);
    if (typeof to === "function") return <button key={label} onClick={to} className={cls}>{label}</button>;
    return <a key={label} href={to} {...(to.startsWith("/") ? {} : ext)} className={cls}>{label}</a>;
  })}</div>;
}

function Ticks({ items }) {
  return <ul className="ticks">{items.map((x) => <li key={x}><I n="check" /><span>{x}</span></li>)}</ul>;
}

/* An incoming letter and the record filled from it: the same colour marks the source text and the field. */
function Scene({ v }) {
  const [ok, setOk] = useState(false);
  const { letter: l, card: c } = v;
  return (
    <div className="stage">
      <Emboss />
      <div className="letter">
        <div className="to">{l.to}</div>
        <div className="kind"><mark className="c-blue s1">{l.kind}</mark></div>
        <p>{l.body[0]}<mark className="c-violet s2">{l.body[1]}</mark>{l.body[2]}</p>
        <div className="sig"><mark className="c-amber s3">{l.from}</mark><small>{l.date}</small></div>
      </div>
      <div className="rec">
        <header><b>{c.title}</b><span>{c.reg}</span></header>
        <dl>{c.fields.map(([k, val], i) => (
          <div key={k} className={"c-" + HUES[i === 4 ? 3 : i]}><i className={"s" + (i + 1)} /><dt>{k}</dt><dd className={"s" + (i + 1)}>{val}</dd></div>))}</dl>
        <div className={"act" + (ok ? " ok" : "")} aria-live="polite">
          <span>{ok ? c.done : c.state}</span>
          {ok ? <button className="u" onClick={() => setOk(false)}>{c.reset}</button>
              : <button className="b" onClick={() => setOk(true)}>{c.approve}</button>}
        </div>
      </div>
      <p className="cap">{c.note}</p>
    </div>
  );
}

function Exchange({ x }) {
  const org = (role, name, kind) => (
    <div className="org"><span className="pill">{role}</span><Building kind={kind} className="bld" /><strong>{name}</strong>
      <ul><li><I n="agent" />{x.agent}</li><li><I n="person" />{x.person}</li></ul></div>);
  return (
    <>
      <div className="xch">
        {org(x.sender, x.a, "hall")}
        <div className="arrow">{x.send}<i /></div>
        <div className="pack"><span className="pill">{x.pack}</span>
          <ul>{x.items.map((t, i) => <li key={t}><I n={["text", "tag", "cycle", "shield"][i]} />{t}</li>)}</ul></div>
        <div className="arrow">{x.receive}<i /></div>
        {org(x.recipient, x.b, "ministry")}
      </div>
      <div className="anchor"><div className="l"><span>{x.write}</span></div><div className="reg"><I n="registry" />{x.register}</div><div className="l r"><span>{x.check}</span></div></div>
    </>
  );
}

function initialLang() {
  return new URLSearchParams(window.location.search).get("lang") === "en" ? "en" : "lv";
}

export default function LandingPage({ brand, onLoginClick }) {
  const [lang, setLang] = useState(initialLang);
  const t = COPY[lang], v = VISUAL[lang];
  const own = CONFIG.useBranding ? brand : null;
  const name = own?.brand_name || "OpenDMS";
  const links = CONFIG.links.map((l) => [l[lang], l.href]);
  const anchors = ["features", "architecture", "integrations", "editions"];

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = CONFIG.useBranding ? name : t.seo.title;
    document.querySelector('meta[name="description"]')?.setAttribute("content", t.seo.description);
  }, [lang, t, name]);

  const pick = (l) => {
    setLang(l);
    window.history.replaceState(null, "", (l === "en" ? "?lang=en" : window.location.pathname) + window.location.hash);
  };

  const hue = (s) => (s === v.status.available ? "teal" : s === v.status.tested ? "blue" : "amber");
  const rank = { teal: 0, blue: 1, amber: 2 };
  const integrations = t.integr.rows.map((r, i) => ({ r, icon: INTEGRATIONS[i], h: hue(r[2]) })).sort((a, b) => rank[a.h] - rank[b.h]);

  return (
    <div className="lp">
      <header className="top"><div className="w">
        <div className="brand">{own?.brand_logo_url
          ? <img src={own.brand_logo_url} alt="" width="36" height="36" />
          : <BrandMark size={36} color={MARK} className="!rounded-[11px]" />}<span>{name}</span></div>
        <nav>
          {t.ui.nav.map((n, i) => <a key={n} href={"#" + anchors[i]}>{n}</a>)}
          <div className="lang" role="group" aria-label={t.ui.langLabel}>
            {["lv", "en"].map((l) => <button key={l} onClick={() => pick(l)} aria-pressed={lang === l}>{l.toUpperCase()}</button>)}
          </div>
          {links[0] && <a href={links[0][1]} className="b b2 keep">{links[0][0]}</a>}
          <button onClick={onLoginClick} className={CONFIG.offers ? "b b2" : "b b1"}>{t.ui.login}</button>
        </nav>
      </div></header>

      <main>
        <section className="hero"><div className="w">
          <div>
            <h1>{t.hero.title}</h1>
            <p className="lead">{t.hero.body}</p>
            <Buttons items={[CONFIG.offers ? [t.hero.buttons[0], CONTACT] : [t.ui.login, onLoginClick], ...links, [t.hero.buttons[1], GH]]} />
            <ul className="facts">{t.hero.facts.map((f) => <li key={f}><I n="check" />{f}</li>)}</ul>
          </div>
          <Scene key={lang} v={v} />
        </div></section>

        <section id="preprocessing" className="sec"><div className="w">
          <h2>{t.pre.title}</h2><p className="intro">{t.pre.body}</p>
          <ol className="pipe">{t.pre.rows.map(([h, b], i) => (
            <li key={h} className={"c-" + STEPS[i][1]}><div className="node"><I n={STEPS[i][0]} /></div><h3>{h}</h3><p>{b}</p></li>))}</ol>
        </div></section>

        <section id="architecture"><div className="w darkwrap"><div className="dark">
          <h2>{t.arch.title}</h2><p className="intro">{t.arch.body}</p>
          <div className="stack">{t.arch.levels.map((l, i) => (
            <div key={l.name} className={"lev" + (i === 1 ? " hot" : "")}><h3><I n={LEVELS[i]} />{l.name}</h3>
              <ul>{l.items.map((x) => <li key={x}>{x}</li>)}</ul></div>))}</div>
          <div className="arows">{t.arch.rows.map(([h, b]) => <div key={h}><h3>{h}</h3><p>{b}</p></div>)}</div>
        </div></div></section>

        <section id="features" className="sec"><div className="w">
          <h2>{t.features.title}</h2><p className="intro">{t.features.body}</p>
          <div className="grid">{FEATURES.map(([n, icon, c]) => {
            const [h, items] = t.features.groups[n];
            const text = <div><div className="tile"><I n={icon} /></div><h3>{h}</h3><Ticks items={items} /></div>;
            if (n === 0) return <div key={n} className={"f two c-" + c}>{text}<div className="pic"><ProcessDrawing labels={v.process} /></div></div>;
            if (n === 3) return <div key={n} className={"f two c-" + c}>{text}<div className="pic" aria-hidden="true"><div>
              <div className="q"><I n="search" />{v.search.q}</div>
              <ul className="hits">{v.search.rows.map(([nr, name, due]) => <li key={nr}><b>{name}</b><span>{nr}, {due}</span></li>)}</ul></div></div></div>;
            return <div key={n} className={"f c-" + c}>{text}</div>;
          })}</div>
        </div></section>

        <section id="exchange" className="sec mist"><div className="w">
          <h2>{v.trust.title}</h2>
          <Exchange x={v.trust} />
          <div className="two-col">{[5, 6].map((n) => <div key={n}><h3>{t.features.groups[n][0]}</h3><Ticks items={t.features.groups[n][1]} /></div>)}</div>
        </div></section>

        <section id="integrations" className="sec"><div className="w">
          <h2>{t.integr.title}</h2><p className="intro">{t.integr.body}</p>
          <ul className="ints">{integrations.map(({ r, icon, h }) => (
            <li key={r[0]} className={"c-" + h}><div className="tile"><I n={icon} /></div><div><b>{r[0]}</b><p>{r[1]}</p></div><span className="st">{r[2]}</span></li>))}</ul>
        </div></section>

        <section id="options" className="sec mist"><div className="w">
          <h2>{t.options.title}</h2>
          <div className="opts">{t.options.rows.map(([h, b], i) => <div key={h}><div className="draw"><OptionDrawing i={i} /></div><h3>{h}</h3><p>{b}</p></div>)}</div>
        </div></section>

        <section className="sec"><div className="w pair">
          {[[t.oversight, "approve", "teal", "#e8f6f4"], [t.open, "open", "blue", "#edf2fe"]].map(([s, icon, c, bg]) => (
            <div key={s.title} className={"c-" + c} style={{ background: bg }}><I n={icon} className="big" /><h2>{s.title}</h2><Ticks items={s.list} /></div>))}
        </div></section>

        <section id="sectors" className="sec" style={{ paddingTop: 0 }}><div className="w">
          <h2>{t.sectors.title}</h2>
          <div className="secs">{t.sectors.rows.map(([h, b], i) => <div key={h}><Building kind={["hall", "ministry", "company"][i]} /><h3>{h}</h3><p>{b}</p></div>)}</div>
        </div></section>

        <section id="editions" className="sec mist"><div className="w">
          <h2>{t.editions.title}</h2>
          <div className="tbl"><table>
            <thead><tr>{t.editions.head.map((h, i) => (h ? <th key={i} scope="col">{h}</th> : <td key={i} />))}</tr></thead>
            <tbody>{t.editions.rows.map((r) => <tr key={r[0]}><th scope="row">{r[0]}</th><td>{r[1]}</td><td>{r[2]}</td></tr>)}</tbody>
          </table></div>
          <Buttons items={[[t.editions.buttons[0], GH], [t.editions.buttons[1], CONTACT]]} />
        </div></section>

        <section id="faq" className="sec"><div className="w faq">
          <h2>{t.faq.title}</h2>
          <div>{t.faq.rows.map(([q, a], i) => <details key={q} open={i === 0}><summary>{q}<I n="plus" /></summary><p>{a}</p></details>)}</div>
        </div></section>

        {CONFIG.offers && <section id="support"><div className="w darkwrap"><div className="dark close">
          <div><h2>{t.support.title}</h2>{t.support.body.map((p) => <p key={p}>{p}</p>)}
            <Buttons items={[[t.support.buttons[0], CONTACT], [t.support.buttons[1], CONTACT]]} /></div>
          <div id="demo"><h2>{t.demo.title}</h2><p>{t.demo.body}</p><Buttons items={[[t.demo.button, CONTACT]]} /></div>
        </div></div></section>}
      </main>

      <footer className="end"><div className="w">
        <div className="brand"><BrandMark size={30} color={MARK} className="!rounded-[9px]" />{t.footer[0]}</div>
        <ul>{t.footer.slice(1).map((x) => <li key={x}>{x}</li>)}</ul>
        <a href={GH} {...ext}>{t.ui.source}</a>
      </div></footer>
    </div>
  );
}
