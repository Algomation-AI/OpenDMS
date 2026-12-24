// Pierādījums vienam parakstītam solim: viss, kas auditoram vajadzīgs, lai pats pārliecinātos.
//  - neapstrādātais VC (JWT) un tā atkodētais saturs (kas tieši ir parakstīts)
//  - paraksta vērtība (r, s), parakstīto datu SHA-256, publiskā atslēga un tās avots (did:web)
//  - neatkarīga pārbaude šajā pārlūkā: DID dokumentu ielādē tieši no publiskās adreses,
//    parakstu pārbauda ar @noble/curves (secp256k1 / P-256 / Ed25519) — bez DVS servera
//  - lejupielādējams pierādījums (JSON) un skripts pārbaudei ārpus jebkuras šīs sistēmas daļas
import { useState } from "react";

const b64uToBytes = (s) => {
  const b = atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4));
  return Uint8Array.from(b, (c) => c.charCodeAt(0));
};
const b64uToText = (s) => new TextDecoder().decode(b64uToBytes(s));
const hex = (u8) => Array.from(u8, (x) => x.toString(16).padStart(2, "0")).join("");
const dt = (sec) => sec ? new Date(sec * 1000).toLocaleString("lv-LV", { dateStyle: "medium", timeStyle: "medium" }) : "—";

export function didWebUrl(did) {
  const m = /^did:web:(.+)$/.exec((did || "").split("#")[0]);
  if (!m) return null;
  const parts = m[1].split(":").map(decodeURIComponent);
  return parts.length === 1 ? `https://${parts[0]}/.well-known/did.json` : `https://${parts.join("/")}/did.json`;
}

function parse(vc) {
  const jwt = vc?.proof?.jwt;
  if (!jwt) return null;
  const [h, p, s] = jwt.split(".");
  try {
    return { jwt, h, p, s, header: JSON.parse(b64uToText(h)), payload: JSON.parse(b64uToText(p)), sig: b64uToBytes(s) };
  } catch { return null; }
}

const Field = ({ k, children }) => (<><dt className="text-ink-400">{k}</dt><dd className="min-w-0 break-all text-ink-800">{children}</dd></>);
const Code = ({ children }) => <code className="font-mono text-[11px] break-all">{children}</code>;

const PY = (jwt, url, kid) => `# Pārbaude ārpus DVS (Python 3, pip install cryptography)
import base64, json, hashlib, urllib.request
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives import hashes
b = lambda s: base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
JWT = "${jwt}"
h, p, s = JWT.split(".")
print("galvene:", json.loads(b(h)))
print("saturs:", json.dumps(json.loads(b(p)), ensure_ascii=False, indent=1))
did = json.load(urllib.request.urlopen("${url}"))            # publiskais DID dokuments
jwk = next(v["publicKeyJwk"] for v in did["verificationMethod"] if v["id"] == "${kid}")
pub = ec.EllipticCurvePublicNumbers(int.from_bytes(b(jwk["x"]), "big"), int.from_bytes(b(jwk["y"]), "big"), ec.SECP256K1()).public_key()
sig = b(s)
pub.verify(utils.encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")),
           f"{h}.{p}".encode(), ec.ECDSA(hashes.SHA256()))
print("PARAKSTS DERĪGS")                                   # ja nederīgs — InvalidSignature
`;

export default function EvidencePanel({ vc, source, orgDid, regDid, registryUrl }) {
  const j = parse(vc);
  const [res, setRes] = useState(null);
  const [busy, setBusy] = useState(false);
  const [sha, setSha] = useState(null);
  if (!j) return <div className="text-xs text-ink-500 p-2">Šim VC nav JWT pierādījuma (proof.jwt) — neatkarīgi pārbaudīt nevar.</div>;
  const iss = j.payload.iss || (typeof vc.issuer === "string" ? vc.issuer : vc.issuer?.id);
  const url = didWebUrl(iss);
  const kidGuess = j.header.kid || `${iss}#key-1`;
  if (!sha) crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${j.h}.${j.p}`)).then((d) => setSha(hex(new Uint8Array(d))));
  const subj = j.payload.vc?.credentialSubject || vc.credentialSubject || {};

  const verify = async () => {
    setBusy(true);
    const checks = [];
    const add = (ok, text) => checks.push({ ok, text });
    try {
      add(j.jwt.split(".").length === 3, "JWT sastāv no trim daļām (galvene.saturs.paraksts)");
      add(["ES256K", "ES256", "EdDSA"].includes(j.header.alg), `Algoritms: ${j.header.alg}`);
      if (orgDid) add(iss === orgDid, `Izdevējs (iss) ir iestāde: ${iss}`);
      if (regDid) add(j.payload.sub === regDid || subj.id === regDid, `Parakstītais subjekts (sub) ir šis dokuments: ${j.payload.sub || subj.id}`);
      const r = await fetch(url, { cache: "no-store" });
      if (!r.ok) throw new Error(`DID dokumentu nevarēja ielādēt (${r.status})`);
      const didDoc = await r.json();
      add(didDoc.id === iss.split("#")[0], `DID dokuments ielādēts tieši no ${url}`);
      const vm = (didDoc.verificationMethod || []).find((v) => v.id === kidGuess)
        || (didDoc.verificationMethod || []).find((v) => (didDoc.assertionMethod || []).includes(v.id) && v.publicKeyJwk?.crv === { ES256K: "secp256k1", ES256: "P-256", EdDSA: "Ed25519" }[j.header.alg]);
      if (!vm?.publicKeyJwk) throw new Error("DID dokumentā nav atbilstošas publiskās atslēgas");
      add((didDoc.assertionMethod || []).includes(vm.id), `Atslēga ${vm.id} ir atļauta apliecinājumiem (assertionMethod)`);
      const msg = new TextEncoder().encode(`${j.h}.${j.p}`);
      let valid = false;
      if (j.header.alg === "EdDSA") {
        const { ed25519 } = await import("@noble/curves/ed25519");
        valid = ed25519.verify(j.sig, msg, b64uToBytes(vm.publicKeyJwk.x));
      } else {
        const { sha256 } = await import("@noble/hashes/sha256");
        const curve = j.header.alg === "ES256K" ? (await import("@noble/curves/secp256k1")).secp256k1 : (await import("@noble/curves/p256")).p256;
        const pub = new Uint8Array([4, ...b64uToBytes(vm.publicKeyJwk.x), ...b64uToBytes(vm.publicKeyJwk.y)]);
        valid = curve.verify(j.sig, sha256(msg), pub, { lowS: false });
      }
      add(valid, valid ? "Paraksts matemātiski derīgs: dati nav mainīti, parakstījis atslēgas īpašnieks" : "Paraksts NAV derīgs");
      setRes({ checks, valid: valid && checks.every((c) => c.ok), didDoc, vm, at: new Date().toISOString() });
    } catch (e) {
      add(false, e.message);
      setRes({ checks, valid: false, at: new Date().toISOString() });
    }
    setBusy(false);
  };

  const download = () => {
    const blob = new Blob([JSON.stringify({
      apraksts: "Parakstīta dokumenta soļa pierādījums (W3C VC, JWT)", avots: source,
      jwt: j.jwt, galvene: j.header, saturs: j.payload, parakstitieDatiSha256: sha,
      paraksts: { r: hex(j.sig.slice(0, 32)), s: hex(j.sig.slice(32)) },
      didDokumentaAdrese: url, verifikacijasMetode: res?.vm || kidGuess, didDokumentsParbaudesBrīdī: res?.didDoc,
      parbaude: res ? { laiks: res.at, rezultats: res.valid, soli: res.checks, rīks: "pārlūks, @noble/curves" } : null,
      parbaudeArpusSistemas: PY(j.jwt, url, kidGuess),
    }, null, 2)], { type: "application/json" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = `pieradijums-${(subj.eventType || "vc")}-${(vc.id || "").split(":").pop() || "vc"}.json`; a.click();
  };

  return (
    <div className="bg-gray-50 border-t border-ink-100 p-3 space-y-3 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-semibold text-ink-800">Pierādījums</span>
        <span className="text-ink-400">· VC avots: {source === "dvs" ? "DVS glabātā kopija" : "centrālais reģistrs"}</span>
        <span className="ml-auto flex flex-wrap gap-2">
          {registryUrl && vc?.id && (
            <a target="_blank" rel="noreferrer" onClick={(ev) => ev.stopPropagation()}
               title="Tas pats apliecinājums centrālajā reģistrā (dokregistrs) — ārpus iestādes sistēmas"
               className="px-2 py-1 rounded bg-sky-600 text-white hover:bg-sky-700"
               href={`${registryUrl.replace(/\/$/, "")}/apliecinajums?vc=${encodeURIComponent(vc.id)}`}>
              Atvērt centrālajā reģistrā ↗</a>
          )}
          <button disabled={busy} onClick={verify} className="px-2 py-1 rounded bg-emerald-600 text-white disabled:opacity-50">{busy ? "Pārbauda…" : "Pārbaudīt neatkarīgi šajā pārlūkā"}</button>
          <button onClick={download} className="px-2 py-1 rounded border bg-white">Lejupielādēt pierādījumu (JSON)</button>
        </span>
      </div>

      {res && (
        <div className={`rounded p-2 ${res.valid ? "bg-emerald-50" : "bg-red-50"}`}>
          <div className={`font-semibold ${res.valid ? "text-emerald-800" : "text-red-800"}`}>{res.valid ? "✓ Pierādījums derīgs" : "✗ Pierādījums nav derīgs"}
            <span className="font-normal text-ink-500"> · pārbaudīts {new Date(res.at).toLocaleString("lv-LV")} šajā pārlūkā</span></div>
          <ol className="mt-1 space-y-0.5">{res.checks.map((c, i) => <li key={i} className={c.ok ? "text-emerald-800" : "text-red-700"}>{c.ok ? "✓" : "✗"} {c.text}</li>)}</ol>
        </div>
      )}

      <div>
        <div className="font-medium text-ink-700 mb-1">1. Kas tieši ir parakstīts (JWT saturs)</div>
        <dl className="grid grid-cols-[minmax(10rem,14rem)_1fr] gap-x-3 gap-y-1">
          <Field k="Izdevējs (iss)"><Code>{iss}</Code></Field>
          <Field k="Subjekts (sub) — dokuments"><Code>{j.payload.sub || subj.id}</Code></Field>
          <Field k="Notikums">{subj.eventType || (j.payload.vc?.type || []).slice(-1)[0]}</Field>
          <Field k="Parakstīts (nbf / iat)">{dt(j.payload.nbf || j.payload.iat)}</Field>
          <Field k="VC identifikators"><Code>{j.payload.jti || vc.id}</Code></Field>
          <Field k="Apgalvojumi (credentialSubject)"><pre className="whitespace-pre-wrap font-mono text-[11px] bg-white border rounded p-1.5">{JSON.stringify(subj, null, 1)}</pre></Field>
        </dl>
      </div>

      <div>
        <div className="font-medium text-ink-700 mb-1">2. Paraksts</div>
        <dl className="grid grid-cols-[minmax(10rem,14rem)_1fr] gap-x-3 gap-y-1">
          <Field k="Algoritms (alg)">{j.header.alg} {j.header.alg === "ES256K" && <span className="text-ink-400">— ECDSA, līkne secp256k1, SHA-256</span>}</Field>
          <Field k="Parakstīto datu SHA-256"><Code>{sha || "…"}</Code> <span className="text-ink-400">(no „galvene.saturs”)</span></Field>
          <Field k="Paraksts r"><Code>{hex(j.sig.slice(0, 32))}</Code></Field>
          <Field k="Paraksts s"><Code>{hex(j.sig.slice(32))}</Code></Field>
        </dl>
      </div>

      <div>
        <div className="font-medium text-ink-700 mb-1">3. Publiskā atslēga (kur to atrod)</div>
        <dl className="grid grid-cols-[minmax(10rem,14rem)_1fr] gap-x-3 gap-y-1">
          <Field k="Verifikācijas metode"><Code>{res?.vm?.id || kidGuess}</Code></Field>
          <Field k="DID dokuments"><a className="text-sky-700 hover:underline" href={url} target="_blank" rel="noreferrer">{url}</a></Field>
          {res?.vm?.publicKeyJwk && <>
            <Field k="Līkne">{res.vm.publicKeyJwk.crv}</Field>
            <Field k="x"><Code>{res.vm.publicKeyJwk.x}</Code></Field>
            {res.vm.publicKeyJwk.y && <Field k="y"><Code>{res.vm.publicKeyJwk.y}</Code></Field>}
          </>}
          {!res && <Field k="">Atslēgas vērtības parādās pēc pārbaudes (ielādē no DID dokumenta).</Field>}
        </dl>
      </div>

      <details>
        <summary className="cursor-pointer font-medium text-ink-700">4. Neapstrādātais VC (JWT)</summary>
        <textarea readOnly value={j.jwt} className="mt-1 w-full h-24 font-mono text-[11px] border rounded p-1.5 bg-white" onFocus={(e) => e.target.select()} />
        <div className="text-ink-400">Ielīmējams jebkurā JWT rīkā; daļas: <span className="text-rose-700">galvene</span>.<span className="text-violet-700">saturs</span>.<span className="text-sky-700">paraksts</span></div>
      </details>

      <details>
        <summary className="cursor-pointer font-medium text-ink-700">5. Pārbaude ārpus šīs sistēmas (skripts)</summary>
        <pre className="mt-1 whitespace-pre-wrap font-mono text-[11px] bg-white border rounded p-2">{PY(j.jwt, url, kidGuess)}</pre>
      </details>
    </div>
  );
}
