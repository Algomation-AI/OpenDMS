// Landing page text, Latvian and English. Both languages have the same structure.
const COPY = {
  "lv": {
    "ui": {
      "nav": [
        "Funkcijas",
        "Arhitektūra",
        "Integrācijas",
        "Versijas"
      ],
      "login": "Ieiet",
      "source": "Pirmkods",
      "langLabel": "Valodas izvēle"
    },
    "hero": {
      "title": "Aģentiska lietvedības sistēma organizācijām un iestādēm",
      "body": "OpenDMS ir atvērtā pirmkoda aģentiska lietvedības sistēma. MI aģenti nodrošina dokumentu saņemšanu, reģistrāciju, klasifikāciju, virzību un atbilžu projektu sagatavošanu atbilstoši organizācijas lietvedības kārtībai. Lēmumus pieņem un dokumentus apstiprina atbildīgie darbinieki.",
      "buttons": [
        "Pieteikt demonstrāciju",
        "Pirmkods GitHub"
      ],
      "facts": [
        "AGPL-3.0 licence",
        "Neierobežots lietotāju skaits",
        "Uzstādīšana organizācijas infrastruktūrā"
      ]
    },
    "pre": {
      "title": "Dokumentu automātiska priekšapstrāde",
      "body": "MI aģenti veic dokumenta priekšapstrādi uzreiz pēc tā saņemšanas. Atbildīgais darbinieks saņem aizpildītu dokumenta kartīti ar virzības priekšlikumu.",
      "rows": [
        [
          "Satura nolasīšana",
          "Teksta un pielikumu izgūšana no e-pasta vēstulēm, tīmekļa veidlapām un elektroniski parakstītiem dokumentiem."
        ],
        [
          "Metadatu noteikšana",
          "Dokumenta veida, virsraksta, iesniedzēja, adresāta un datuma noteikšana."
        ],
        [
          "Satura atklāsts",
          "Kopsavilkuma, tēmu un iesniedzēja prasījumu sagatavošana strukturētu datu veidā."
        ],
        [
          "Personas datu aizklāšana",
          "Personas datu aizklāšana tekstā pirms tā nodošanas MI modelim."
        ],
        [
          "Klasifikācija",
          "Dokumenta tēmas un lietas noteikšana pēc organizācijas lietu nomenklatūras."
        ],
        [
          "Virzība un termiņi",
          "Atbildīgās struktūrvienības un prioritātes priekšlikums, atbildes termiņa aprēķins."
        ],
        [
          "Atbildes projekts",
          "Atbildes projekta sagatavošana Word formātā uz organizācijas veidlapas."
        ]
      ]
    },
    "arch": {
      "title": "Aģentiskā arhitektūra",
      "body": "OpenDMS arhitektūras pamatā ir MI aģenti, kas darbojas saskaņā ar organizācijas noteiktajiem procesiem un piešķirtajām pilnvarām. Dokumenti, metadati un procesu apraksti ir pieejami mašīnlasāmā formātā.",
      "levels": [
        {
          "name": "Dokumentu saņemšana",
          "items": [
            "E-pasts",
            "Tīmekļa veidlapa",
            "E-adrese",
            "Citi MI aģenti",
            "Esošā DVS"
          ]
        },
        {
          "name": "MI aģenti",
          "items": [
            "Satura nolasīšana",
            "Metadatu noteikšana",
            "Klasifikācija",
            "Virzība un termiņi",
            "Atbildes projekts"
          ]
        },
        {
          "name": "Noteikumi un cilvēka virsvadība",
          "items": [
            "Procesi un noteikumi",
            "Aģentu pilnvaras",
            "Darbinieka apstiprinājums",
            "Lēmumu žurnāls"
          ]
        },
        {
          "name": "Dokumentu pārvaldība",
          "items": [
            "Reģistrs un lietas",
            "Metadati un satura atklāsts",
            "Datņu glabātuve",
            "Notikumu vēsture"
          ]
        },
        {
          "name": "Saskarnes",
          "items": [
            "Tīmekļa saskarne",
            "MCP un A2A protokoli",
            "REST API",
            "Nodošana arhīvā"
          ]
        }
      ],
      "rows": [
        [
          "MI aģenti",
          "Dokumentu apstrāde visos lietvedības procesa posmos piešķirto pilnvaru ietvaros."
        ],
        [
          "Procesi un noteikumi",
          "Lietvedības procesu un lēmumu tabulu pārvaldība BPMN un DMN standartā ar versiju vēsturi."
        ],
        [
          "Aģentu kontrole",
          "Aģentu darbību pārbaude pirms izpildes, darbinieka apstiprinājums un lēmumu žurnāls."
        ],
        [
          "Dokumentu pārvaldība",
          "Dokumentu reģistrs, lietas, metadati, datņu glabātuve un nodošana arhīvā."
        ],
        [
          "Uzticamības ietvars",
          "Unikāls dokumenta identifikators un kriptogrāfiski parakstīta notikumu vēsture."
        ],
        [
          "Saskarnes",
          "Tīmekļa saskarne darbiniekiem, MCP un A2A protokoli MI aģentiem, REST API informācijas sistēmām."
        ]
      ]
    },
    "features": {
      "title": "Funkcijas un iespējas",
      "body": "Aģentiskās lietvedības sistēmas OpenDMS funkcijas aptver pilnu dokumentu aprites ciklu, starpiestāžu dokumentu apmaiņu un integrāciju ar valsts informācijas sistēmām.",
      "groups": [
        [
          "Procesu pārvaldība ārpus sistēmas",
          [
            "Lietvedības procesu un lēmumu tabulu glabāšana atsevišķā procesu krātuvē.",
            "Procesu aprakstīšana BPMN, DMN un CMMN standartā.",
            "Procesu izmaiņu ieviešana bez programmēšanas darbiem, saglabājot versiju vēsturi.",
            "Kopīgu procesu izmantošana vairākās iestādēs ar katras iestādes pielāgojumiem."
          ]
        ],
        [
          "Metadati un semantika",
          [
            "Vienots dokumentu metadatu standarts XML formātā ar automātisku atbilstības pārbaudi.",
            "Dokumenta satura semantiskais apraksts ar kopsavilkumu, tēmām un iesaistītajām pusēm.",
            "Dokumenta tēmu sasaiste ar Eiropas Savienības vārdnīcu EuroVoc.",
            "Dokumenta pakotne ar datnēm, metadatiem, aprites vēsturi un kontrolsummām."
          ]
        ],
        [
          "Klasifikācijas standartizācija",
          [
            "Vienots klasifikatoru formāts visām iestādēm un struktūrvienībām.",
            "Lietu nomenklatūras imports, versiju pārvaldība un glabāšanas termiņu noteikšana.",
            "Tēmas, lietas un atbildīgās struktūrvienības automātiska noteikšana.",
            "Darbinieku veikto labojumu izmantošana turpmāko dokumentu klasifikācijā.",
            "Klasifikācijas precizitātes pārbaude ar testa dokumentu kopām."
          ]
        ],
        [
          "MI meklēšana",
          [
            "Meklēšana pēc dokumenta numura, virsraksta, iesniedzēja un satura kopsavilkuma.",
            "Meklēšana pēc jautājuma nozīmes, izmantojot sinonīmus un nozares terminus.",
            "Informācijas iegūšana sarunā ar MI aģentu par dokumentiem, uzdevumiem un termiņiem."
          ]
        ],
        [
          "Dokumentu aprite un izpildes kontrole",
          [
            "Elektroniski parakstītu eDoc un ASiC-E dokumentu atvēršana, parakstītāju datu nolasīšana un satura neskartības pārbaude.",
            "Uzdevumu, vīzu un rezolūciju pārvaldība.",
            "Atbildes termiņa aprēķins pēc darba dienu kalendāra un brīdinājumi par termiņa tuvošanos.",
            "Atbildes projekta saskaņošana un izejošā dokumenta sagatavošana."
          ]
        ],
        [
          "Centrālais dokumentu reģistrs",
          [
            "Pieslēgšanās valsts, nozares vai uzņēmumu grupas centrālajam dokumentu reģistram pēc organizācijas izvēles.",
            "Vienots dokumenta identifikators visā aprites ciklā un starpiestāžu apmaiņā.",
            "Dokumenta atrašanās vietas un statusa izsekošana starp iestādēm.",
            "Dokumentu satura un personas datu glabāšana iestādes sistēmā."
          ]
        ],
        [
          "Digitālā identitāte un apliecinājumi DID/VC",
          [
            "Iestādes digitālā identitāte saskaņā ar W3C DID standartu.",
            "Dokumenta saņemšanas, reģistrācijas, lēmuma un nosūtīšanas notikumu parakstīšana ar iestādes atslēgu.",
            "Dokumenta aprites vēstures neatkarīga pārbaude ar verificējamiem apliecinājumiem.",
            "Dokumentu apmaiņa starp iestāžu MI aģentiem ar savstarpēji pārbaudāmu identitāti."
          ]
        ],
        [
          "Arhīva pārvaldība",
          [
            "Arhīva procesi saskaņā ar Arhīvu likumu un Ministru kabineta 2024. gada 7. maija noteikumiem Nr. 282 „Dokumentu un arhīvu pārvaldības noteikumi”.",
            "Lietu atvēršana un slēgšana, glabāšanas termiņu kontrole.",
            "Uzskaites sarakstu un dokumentu iznīcināšanas aktu sagatavošana.",
            "Nodošanas pakotņu sagatavošana Latvijas Nacionālajam arhīvam OPEX un EAD3 formātā, dokumentu pārveidošana PDF/A formātā."
          ]
        ],
        [
          "Drošība un personas datu aizsardzība",
          [
            "Personas datu aizklāšana pirms teksta nodošanas MI modelim.",
            "MI modeļa izmantošana organizācijas infrastruktūrā.",
            "MI darbību un darbinieku lēmumu uzskaite auditam.",
            "Vienotā pieteikšanās ar OpenID Connect."
          ]
        ]
      ]
    },
    "integr": {
      "title": "Integrācijas un spraudņi",
      "body": "Integrācijas tiek pievienotas kā atsevišķi spraudņi ar savu konfigurāciju, šifrētiem piekļuves datiem un darbības uzraudzību.",
      "head": [
        "Integrācija",
        "Apraksts",
        "Pieejamība"
      ],
      "rows": [
        [
          "Latvija.gov.lv e-adrese",
          "Dokumentu saņemšana, nosūtīšana un piegādes statusa kontrole",
          "Pārbaudīta testa vidē"
        ],
        [
          "Latvijas Nacionālais arhīvs",
          "Uzskaites sarakstu, aktu un nodošanas pakotņu iesniegšana",
          "Pārbaudīta testa vidē"
        ],
        [
          "Centrālais dokumentu reģistrs",
          "Dokumentu identifikatoru un aprites notikumu reģistrēšana",
          "Pieejama"
        ],
        [
          "Dokumentu vadības sistēma Namejs",
          "Dokumentu un metadatu apmaiņa",
          "Pārbaudīta testa vidē"
        ],
        [
          "E-pasts",
          "Dokumentu saņemšana un nosūtīšana ar IMAP un SMTP protokolu",
          "Pieejama"
        ],
        [
          "Jira",
          "Uzdevumu izveide un statusa maiņa",
          "Pieejama"
        ],
        [
          "Datņu glabātuves",
          "S3 saderīgas glabātuves un Azure Blob",
          "Pieejama"
        ],
        [
          "MI aģenti un informācijas sistēmas",
          "MCP un A2A protokoli, REST API",
          "Pieejama"
        ],
        [
          "eParaksts un eZīmogs",
          "Dokumentu parakstīšana un parakstu pārbaude",
          "Tiek gatavota"
        ],
        [
          "Valsts reģistri",
          "Uzņēmumu reģistra un Valsts adrešu reģistra datu pārbaude, izmantojot DAGR",
          "Tiek gatavota"
        ],
        [
          "Horizon",
          "E-rēķinu nodošana un darbinieku prombūtnes datu saņemšana",
          "Tiek gatavota"
        ]
      ]
    },
    "options": {
      "title": "Izmantošanas iespējas",
      "rows": [
        [
          "Organizācijas lietvedības sistēma",
          "Pilns dokumentu aprites cikls vienotā sistēmā visām struktūrvienībām un padotības iestādēm."
        ],
        [
          "Integrācija ar esošo dokumentu vadības sistēmu",
          "Ienākošo dokumentu priekšapstrāde un sagatavoto dokumentu nodošana esošajai sistēmai kopā ar metadatiem."
        ],
        [
          "Vienots risinājums vairākām iestādēm",
          "Kopīgs metadatu standarts, klasifikatori un centrālais dokumentu reģistrs. Dokumentu saturs tiek glabāts iestādē, kas tos pārvalda."
        ],
        [
          "MI aģentu sadarbība",
          "Dokumentu iesniegšana, statusa pārbaude un rezultātu saņemšana starp dažādu organizāciju MI aģentiem."
        ]
      ]
    },
    "oversight": {
      "title": "Cilvēka virsvadība",
      "list": [
        "Aģentu sagatavotos priekšlikumus apstiprina vai labo atbildīgais darbinieks.",
        "Dokumentu nosūtīšanai ir nepieciešams darbinieka apstiprinājums.",
        "Lēmumu žurnālā tiek saglabāts priekšlikuma pamatojums, piemērotais noteikums un MI modeļa atbilde.",
        "Aģentu darba precizitāte tiek pārbaudīta ar organizācijas sagatavotiem testa piemēriem.",
        "Klasifikācijas un virzības noteikumus pārvalda organizācijas lietvedības speciālisti."
      ]
    },
    "open": {
      "title": "Atvērtā pirmkoda risinājums",
      "list": [
        "Licences maksa par lietotāju skaitu nav paredzēta.",
        "Pirmkods ir publiski pieejams drošības un kvalitātes pārbaudei.",
        "Sistēmas uzturēšanu un attīstību var nodrošināt organizācija vai tās izvēlēts pakalpojumu sniedzējs.",
        "MI modeli izvēlas organizācija. Sistēma atbalsta mākoņpakalpojumu modeļus un organizācijas serverī uzstādītus modeļus."
      ]
    },
    "editions": {
      "title": "OpenDMS versijas",
      "head": [
        "",
        "OpenDMS Community",
        "OpenDMS Enterprise"
      ],
      "rows": [
        [
          "Pieejamība",
          "Pieejama GitHub",
          "Tiek gatavota"
        ],
        [
          "Licence",
          "AGPL-3.0, bez maksas",
          "Komerciāls abonements"
        ],
        [
          "Lietotāju skaits",
          "Neierobežots",
          "Atbilstoši līgumam"
        ],
        [
          "Uzstādīšana",
          "Organizācijas infrastruktūrā",
          "Organizācijas infrastruktūrā vai mākonī"
        ],
        [
          "Atjauninājumi",
          "Patstāvīga uzstādīšana",
          "Iekļauti abonementā"
        ],
        [
          "Atbalsts",
          "GitHub kopiena",
          "Izstrādātāja tehniskais atbalsts ar noteiktu reakcijas laiku"
        ],
        [
          "Papildu funkcijas",
          "–",
          "Funkcijas lielām organizācijām"
        ]
      ],
      "buttons": [
        "Lejupielādēt Community",
        "Saņemt informāciju par Enterprise"
      ]
    },
    "support": {
      "title": "Ieviešana un atbalsts",
      "body": [
        "Algomation izstrādā un uztur OpenDMS. Pakalpojumi ietver sistēmas ieviešanu, lietvedības procesu aprakstīšanu, datu migrāciju, integrāciju izstrādi, darbinieku apmācību un tehnisko atbalstu.",
        "Algomation aicina sadarboties IT uzņēmumus, kas nodrošina lietvedības sistēmu ieviešanu un uzturēšanu."
      ],
      "buttons": [
        "Sazināties",
        "Pieteikties sadarbībai"
      ]
    },
    "sectors": {
      "title": "Risinājumi pa nozarēm",
      "rows": [
        [
          "Pašvaldības",
          "Iedzīvotāju iesniegumu, rīkojumu un sarakstes pārvaldība vienotā sistēmā pašvaldības administrācijai un iestādēm."
        ],
        [
          "Valsts pārvaldes iestādes",
          "Dokumentu klasifikācija pēc lietu nomenklatūras, atbilžu termiņu kontrole un starpiestāžu dokumentu aprite."
        ],
        [
          "Uzņēmumi",
          "Līgumu, rēķinu un klientu sarakstes pārvaldība ar integrāciju uzņēmuma informācijas sistēmās."
        ]
      ]
    },
    "faq": {
      "title": "Biežāk uzdotie jautājumi",
      "rows": [
        [
          "Kas ir aģentiska lietvedības sistēma?",
          "Aģentiska lietvedības sistēma ir sistēma, kurā dokumentu apstrādi veic MI aģenti saskaņā ar organizācijas procesiem, noteikumiem un piešķirtajām pilnvarām. Rezultātu pārbauda un apstiprina atbildīgie darbinieki."
        ],
        [
          "Kādi ir lietošanas nosacījumi?",
          "OpenDMS Community ir pieejama bez maksas saskaņā ar AGPL-3.0 licenci valsts, pašvaldību un privātajā sektorā. Ja pārveidota versija ir pieejama lietotājiem tīklā, tiem ir nepieciešams nodrošināt piekļuvi šīs versijas pirmkodam."
        ],
        [
          "Kur tiek glabāti dokumenti?",
          "Dokumenti tiek glabāti organizācijas izvēlētā glabātuvē: vietējā serverī, S3 saderīgā glabātuvē vai Azure Blob."
        ],
        [
          "Kā tiek nodrošināta datu aizsardzība MI apstrādē?",
          "MI modeli ir iespējams uzstādīt organizācijas infrastruktūrā. Izmantojot ārēju MI modeli, OpenDMS var aizklāt personas datus pirms teksta nodošanas."
        ],
        [
          "Vai OpenDMS var izmantot kopā ar esošo dokumentu vadības sistēmu?",
          "Jā. OpenDMS nodrošina ienākošo dokumentu priekšapstrādi un sagatavoto dokumentu nodošanu esošajai sistēmai."
        ]
      ]
    },
    "demo": {
      "title": "Demonstrācija",
      "body": "Demonstrācijā ir iespējams iepazīties ar dokumenta apriti no saņemšanas līdz atbildes projektam, izmantojot organizācijas dokumentu paraugus.",
      "button": "Pieteikt demonstrāciju"
    },
    "footer": [
      "OpenDMS",
      "Aģentiska lietvedības sistēma",
      "AGPL-3.0 licence",
      "Izstrādātājs: Algomation"
    ],
    "seo": {
      "title": "OpenDMS – aģentiska lietvedības sistēma organizācijām un iestādēm",
      "description": "Atvērtā pirmkoda aģentiska lietvedības sistēma. Dokumentu automātiska priekšapstrāde, reģistrācija, klasifikācija, virzība un atbilžu projektu sagatavošana."
    }
  },
  "en": {
    "ui": {
      "nav": [
        "Features",
        "Architecture",
        "Integrations",
        "Editions"
      ],
      "login": "Log in",
      "source": "Source code",
      "langLabel": "Language"
    },
    "hero": {
      "title": "Agentic document management for organisations and public bodies",
      "body": "OpenDMS is an open-source, agentic document management system. AI agents receive, register, classify and route documents, and draft replies, following your organisation’s own procedures. Decisions and approvals stay with your staff.",
      "buttons": [
        "Book a demo",
        "Source code on GitHub"
      ],
      "facts": [
        "AGPL-3.0 licence",
        "Unlimited users",
        "Installed on your own infrastructure"
      ]
    },
    "pre": {
      "title": "Automatic document preprocessing",
      "body": "AI agents start work on a document as soon as it is received. The responsible employee gets a completed record with a routing suggestion.",
      "rows": [
        [
          "Content extraction",
          "Text and attachments from emails, web forms and electronically signed documents."
        ],
        [
          "Metadata",
          "Document type, title, sender, addressee and date."
        ],
        [
          "Content description",
          "Summary, topics and the sender’s requests as structured data."
        ],
        [
          "Personal data masking",
          "Personal data is masked in the text before it goes to an AI model."
        ],
        [
          "Classification",
          "Topic and case file, based on your records schedule."
        ],
        [
          "Routing and deadlines",
          "Suggested unit and priority, with the reply date calculated."
        ],
        [
          "Draft reply",
          "A Word draft on your organisation’s letterhead."
        ]
      ]
    },
    "arch": {
      "title": "Agentic architecture",
      "body": "OpenDMS is built around AI agents that work within the processes and permissions your organisation sets. Documents, metadata and process descriptions are all machine-readable.",
      "levels": [
        {
          "name": "Intake",
          "items": [
            "Email",
            "Web form",
            "Official e-address",
            "Other AI agents",
            "Existing system"
          ]
        },
        {
          "name": "AI agents",
          "items": [
            "Read content",
            "Metadata",
            "Classification",
            "Route, deadline",
            "Draft reply"
          ]
        },
        {
          "name": "Rules and human oversight",
          "items": [
            "Processes and rules",
            "Agent permissions",
            "Human approval",
            "Decision log"
          ]
        },
        {
          "name": "Document management",
          "items": [
            "Register and case files",
            "Metadata and semantics",
            "File storage",
            "Signed events"
          ]
        },
        {
          "name": "Interfaces",
          "items": [
            "Web interface",
            "MCP and A2A",
            "REST API",
            "Transfer to archive"
          ]
        }
      ],
      "rows": [
        [
          "AI agents",
          "Process documents at every stage of records management, within the permissions they are given."
        ],
        [
          "Processes and rules",
          "Procedures and decision tables in BPMN and DMN, with version history."
        ],
        [
          "Agent control",
          "Checks before each action, staff approval and a decision log."
        ],
        [
          "Document management",
          "Document register, case files, metadata, file storage and transfer to an archive."
        ],
        [
          "Trust framework",
          "A unique document identifier and a cryptographically signed event history."
        ],
        [
          "Interfaces",
          "Web interface for staff, MCP and A2A for AI agents, REST API for other systems."
        ]
      ]
    },
    "features": {
      "title": "Functions and features",
      "body": "OpenDMS covers the full document cycle, document exchange between institutions and integration with national information systems.",
      "groups": [
        [
          "Processes managed outside the system",
          [
            "Procedures and decision tables are kept in a separate process repository.",
            "Processes are described in the BPMN, DMN and CMMN standards.",
            "Changes need no programming, and every version is kept.",
            "Institutions can share a process and adapt it to their own needs."
          ]
        ],
        [
          "Metadata and semantics",
          [
            "A single document metadata standard in XML, with automatic validation.",
            "A semantic description of each document: summary, topics and parties involved.",
            "Topics linked to EuroVoc, the European Union’s vocabulary.",
            "A document package holding files, metadata, event history and checksums."
          ]
        ],
        [
          "Standardised classification",
          [
            "One classifier format for all institutions and departments.",
            "Records schedules can be imported and versioned, with retention periods.",
            "Topic, case file and responsible unit are identified automatically.",
            "Staff corrections are used when later documents are classified.",
            "Accuracy is checked on sets of test documents."
          ]
        ],
        [
          "AI search",
          [
            "Search by document number, title, sender and content summary.",
            "Search by meaning, using synonyms and professional terms.",
            "Ask an AI agent about documents, tasks and deadlines."
          ]
        ],
        [
          "Document workflow and control",
          [
            "Opens signed eDoc and ASiC-E documents, reads signatory details and checks that the content is unaltered.",
            "Tasks, endorsements and resolutions.",
            "Reply deadlines based on the working-day calendar, with warnings as they approach.",
            "Approval of draft replies and preparation of the outgoing document."
          ]
        ],
        [
          "Central document register",
          [
            "Optional connection to a national, sector or company-group register.",
            "One document identifier for the whole cycle, including exchange between institutions.",
            "Tracking of a document’s location and status across institutions.",
            "Document content and personal data are stored in the institution’s own system."
          ]
        ],
        [
          "Digital identity and credentials (DID/VC)",
          [
            "A digital identity for each institution under the W3C DID standard.",
            "Receipt, registration, decision and dispatch events are signed with the institution’s key.",
            "Anyone can verify a document’s history independently, using verifiable credentials.",
            "AI agents of different institutions exchange documents with identities that each side can check."
          ]
        ],
        [
          "Archive management",
          [
            "Archive processes follow Latvia’s Archives Law and Cabinet Regulation No. 282 of 7 May 2024 on document and archive management.",
            "Case files are opened and closed, and retention periods monitored.",
            "Archival inventories and destruction records are prepared.",
            "Transfer packages for the National Archives of Latvia are built in OPEX and EAD3, with documents converted to PDF/A."
          ]
        ],
        [
          "Security and personal data protection",
          [
            "Personal data is masked before text goes to an AI model.",
            "The AI model can run on the organisation’s own infrastructure.",
            "AI actions and staff decisions are recorded for audit.",
            "Single sign-on with OpenID Connect."
          ]
        ]
      ]
    },
    "integr": {
      "title": "Integrations and plugins",
      "body": "Each integration is a separate plugin with its own configuration, encrypted credentials and monitoring.",
      "head": [
        "Integration",
        "Description",
        "Availability"
      ],
      "rows": [
        [
          "Latvija.gov.lv e-address",
          "Receiving and sending documents, delivery status",
          "Tested in a test environment"
        ],
        [
          "National Archives of Latvia",
          "Submission of inventories, records and transfer packages",
          "Tested in a test environment"
        ],
        [
          "Central document register",
          "Registration of document identifiers and events",
          "Available"
        ],
        [
          "Namejs document management system",
          "Exchange of documents and metadata",
          "Tested in a test environment"
        ],
        [
          "Email",
          "Receiving and sending documents over IMAP and SMTP",
          "Available"
        ],
        [
          "Jira",
          "Creating tasks and changing their status",
          "Available"
        ],
        [
          "File storage",
          "S3-compatible storage and Azure Blob",
          "Available"
        ],
        [
          "AI agents and information systems",
          "MCP and A2A protocols, REST API",
          "Available"
        ],
        [
          "eParaksts and eZīmogs",
          "Signing documents and validating signatures",
          "In preparation"
        ],
        [
          "National registers",
          "Company and address data checks through DAGR",
          "In preparation"
        ],
        [
          "Horizon",
          "Passing on e-invoices and receiving staff absence data",
          "In preparation"
        ]
      ]
    },
    "options": {
      "title": "Deployment options",
      "rows": [
        [
          "Main records system",
          "The full document cycle in one system for all departments and subordinate bodies."
        ],
        [
          "Integration with an existing system",
          "Incoming documents are preprocessed and handed to the existing system with their metadata."
        ],
        [
          "Shared solution for several institutions",
          "A common metadata standard, classifiers and central document register. Content is stored by the institution that manages it."
        ],
        [
          "Agent-to-agent exchange",
          "AI agents of different organisations submit documents, check their status and receive results."
        ]
      ]
    },
    "oversight": {
      "title": "Human oversight",
      "list": [
        "The responsible employee approves or corrects what the agents suggest.",
        "Sending a document requires staff approval.",
        "The decision log keeps the reason for each suggestion, the rule applied and the AI model’s answer.",
        "Agent accuracy is tested on examples prepared by your organisation.",
        "Your records specialists manage the classification and routing rules."
      ]
    },
    "open": {
      "title": "Open source",
      "list": [
        "There is no licence fee per user.",
        "The source code is public and open to security and quality review.",
        "Your organisation, or any provider you choose, can maintain and develop the system.",
        "You choose the AI model. Cloud models and models on your own server are both supported."
      ]
    },
    "editions": {
      "title": "OpenDMS editions",
      "head": [
        "",
        "OpenDMS Community",
        "OpenDMS Enterprise"
      ],
      "rows": [
        [
          "Availability",
          "On GitHub now",
          "In preparation"
        ],
        [
          "Licence",
          "AGPL-3.0, free of charge",
          "Commercial subscription"
        ],
        [
          "Users",
          "Unlimited",
          "By agreement"
        ],
        [
          "Installation",
          "Your infrastructure",
          "Your infrastructure or the cloud"
        ],
        [
          "Updates",
          "Self-installed",
          "Included in the subscription"
        ],
        [
          "Support",
          "GitHub community",
          "Developer support with agreed response times"
        ],
        [
          "Extra features",
          "–",
          "Features for large organisations"
        ]
      ],
      "buttons": [
        "Download Community",
        "Get information on Enterprise"
      ]
    },
    "support": {
      "title": "Implementation and support",
      "body": [
        "Algomation develops and maintains OpenDMS. Its services cover implementation, process modelling, data migration, integrations, staff training and technical support.",
        "IT companies that implement and maintain records systems are welcome as partners."
      ],
      "buttons": [
        "Contact us",
        "Become a partner"
      ]
    },
    "sectors": {
      "title": "Solutions by sector",
      "rows": [
        [
          "Municipalities",
          "Residents’ requests, orders and correspondence in one system for the administration and its institutions."
        ],
        [
          "Public bodies",
          "Classification by records schedule, reply deadline control and document exchange between institutions."
        ],
        [
          "Companies",
          "Contracts, invoices and customer correspondence, integrated with company systems."
        ]
      ]
    },
    "faq": {
      "title": "Frequently asked questions",
      "rows": [
        [
          "What is an agentic document management system?",
          "It is a system in which AI agents process documents according to an organisation’s processes, rules and permissions. Responsible staff check and approve the results."
        ],
        [
          "What are the terms of use?",
          "OpenDMS Community is free under the AGPL-3.0 licence for the public and private sector. If you modify it and make your version available to users over a network, you must offer them its source code."
        ],
        [
          "Where are documents stored?",
          "In storage you choose: a local server, S3-compatible storage or Azure Blob."
        ],
        [
          "How is data protected during AI processing?",
          "The AI model can run on your own infrastructure. With an external model, OpenDMS can mask personal data before the text is sent."
        ],
        [
          "Can OpenDMS be used with our existing system?",
          "Yes. OpenDMS preprocesses incoming documents and hands them to the existing system."
        ]
      ]
    },
    "demo": {
      "title": "Demo",
      "body": "The demo follows a document from intake to draft reply, using your organisation’s own samples.",
      "button": "Book a demo"
    },
    "footer": [
      "OpenDMS",
      "Agentic document management system",
      "AGPL-3.0 licence",
      "Developed by Algomation"
    ],
    "seo": {
      "title": "OpenDMS – agentic document management for organisations and public bodies",
      "description": "Open-source, agentic document management system. Automatic preprocessing, registration, classification, routing and draft replies."
    }
  }
};

export default COPY;
