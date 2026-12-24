// Text inside the landing page illustrations. All names and numbers are invented examples.
const V = {
  lv: {
    letter: {
      to: "Parauga novada pašvaldībai", kind: "Iesniegums",
      body: ["Lūdzu atjaunot ", "ielas apgaismojumu Liepu ielā", " posmā no 4. līdz 18. namam."],
      from: "Jānis Paraugs", date: "2026. gada 14. decembrī",
    },
    card: {
      title: "Dokumenta kartīte", reg: "Nr. 2026/0412",
      fields: [["Dokumenta veids", "Iesniegums"], ["Tēma", "Ielu apgaismojums"], ["Iesniedzējs", "Jānis Paraugs"],
        ["Struktūrvienība", "Komunālā nodaļa"], ["Atbildes termiņš", "2027. gada 14. janvāris"]],
      state: "MI aģenta priekšlikums", approve: "Apstiprināt", done: "Apstiprināts un nodots Komunālajai nodaļai",
      reset: "Atcelt", note: "Piemērs ar izdomātiem datiem",
    },
    process: ["Reģistrācija", "Klasifikācija", "Virzība", "Darbinieka pārbaude"],
    search: { q: "Iesniegumi par ielu apgaismojumu ar atbildes termiņu janvārī", rows: [
      ["2026/0412", "Apgaismojuma atjaunošana Liepu ielā", "14. janvāris"],
      ["2026/0398", "Bojāts laternas stabs Skolas ielā", "8. janvāris"],
      ["2026/0377", "Gājēju pārejas izgaismošana", "4. janvāris"]] },
    trust: {
      title: "Starpiestāžu dokumentu aprite",
      sender: "Nosūtītājs", recipient: "Saņēmējs", a: "Iestāde A", b: "Iestāde B", agent: "MI aģents", person: "Atbildīgais darbinieks",
      pack: "Dokumenta pakotne", items: ["Datnes", "Metadati", "Aprites vēsture", "Apliecinājums"],
      send: "Parakstīšana un nosūtīšana", receive: "Pārbaude un saņemšana",
      register: "Centrālais dokumentu reģistrs", write: "Notikumu reģistrēšana", check: "Apliecinājumu pārbaude",
    },
    status: { available: "Pieejama", tested: "Pārbaudīta testa vidē", planned: "Tiek gatavota" },
  },
  en: {
    letter: {
      to: "To Sample Municipality", kind: "Application",
      body: ["Please repair the ", "street lighting on Linden Street", " between house numbers 4 and 18."],
      from: "John Sample", date: "14 December 2026",
    },
    card: {
      title: "Document record", reg: "No. 2026/0412",
      fields: [["Document type", "Application"], ["Topic", "Street lighting"], ["Sender", "John Sample"],
        ["Unit", "Public Works"], ["Reply due", "14 January 2027"]],
      state: "Suggested by the AI agent", approve: "Approve", done: "Approved and passed to Public Works",
      reset: "Undo", note: "Example with invented data",
    },
    process: ["Registration", "Classification", "Routing", "Staff review"],
    search: { q: "Applications about street lighting with a reply due in January", rows: [
      ["2026/0412", "Street lighting repair, Linden Street", "14 January"],
      ["2026/0398", "Damaged lamp post, School Street", "8 January"],
      ["2026/0377", "Lighting for a pedestrian crossing", "4 January"]] },
    trust: {
      title: "Document exchange between organisations",
      sender: "Sender", recipient: "Recipient", a: "Organisation A", b: "Organisation B", agent: "AI agent", person: "Responsible employee",
      pack: "Document package", items: ["Files", "Metadata", "Event history", "Credential"],
      send: "Sign and send", receive: "Verify and receive",
      register: "Central document register", write: "Events recorded", check: "Credentials verified",
    },
    status: { available: "Available", tested: "Tested in a test environment", planned: "In preparation" },
  },
};
export default V;
