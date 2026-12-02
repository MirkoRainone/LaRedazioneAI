# La Redazione AI

Quotidiano digitale italiano automatizzato basato su **verifica incrociata multi-fonte** (*fact-checking*), alimentato da 32 feed RSS autorevoli, sintesi editoriale con intelligenza artificiale e distribuzione automatica su web e Telegram.

- **Sito Web Live**: https://la-redazione-ai.vercel.app
- **Canale Telegram**: https://t.me/laredazioneai (`@laredazioneai`)
- **API Backend (Render)**: https://ai-newsroom-api.onrender.com/api/health

---

## Funzionalità principali

### Redazione & Fact-Checking
- **Discovery RSS da 32 fonti curate** divise in 3 categorie (`tech_ai`, `economia`, `attualita`), con classificazione dell'autorevolezza per **Tier 1 / Tier 2 / Tier 3** (`ANSA`, `AGI`, `BCE`, `Il Sole 24 Ore`, `TechCrunch`, `BBC World`, ecc.).
- **Verifica incrociata & Punteggio di consenso (`0–100`)**: ogni dossier distingue tra **fatti verificati da più fonti**, **affermazioni riportate da una sola testata**, **discrepanze**, **numeri chiave** e **confronto del taglio editoriale** (*framing*).
- **Selezione delle notizie principali**: priorità automatica ai cluster coperti da almeno 2 testate o da fonti Tier 1 (fino a 4 articoli importanti per categoria per edizione) con deduplica rispetto agli ultimi 100 articoli già pubblicati.
- **Filtro anti-pubblicità & anti-affiliazione**: blocco multi-livello su titolo, URL, descrizione e controllo LLM per escludere offerte commerciali (Black Friday, Cyber Monday, sconti, link affiliati), guide shopping e cronaca sportiva.

### Esperienza di lettura (Frontend Next.js)
- **Server-Side Rendering (SSR)** con metadati OpenGraph dinamici (`opengraph-image`), JSON-LD `NewsArticle`, `sitemap.xml`, `robots.txt` e feed [RSS](/rss.xml).
- **L'Edizione in 60 secondi**: box di briefing rapido in apertura con i titoli principali della giornata.
- **Dossier & Timeline**: filtraggio per argomento (`#Dossier`), ricerca istantanea e collegamento tra sviluppi della stessa vicenda.
- **Ascolto Audio (TTS)**: sintesi vocale in italiano direttamente dal browser (`AudioReaderButton`).
- **Tema Chiaro/Scuro & Articoli Salvati**: supporto Dark Mode e segnalibri locali (`localStorage`).

---

## Architettura

```mermaid
flowchart LR
    RSS["32 Feed RSS + Google News"] --> Engine["Discovery & Filtro Anti-Promo"]
    Engine --> LLM["Sintesi & Verifica AI (Gemini / Fallback)"]
    LLM --> API["FastAPI Backend (Render)"]
    API --> DB[("PostgreSQL / SQLite")]
    API --> Web["Frontend Next.js 14 (Vercel)"]
    API --> TG["Canale Telegram (@laredazioneai)"]
    GHA["GitHub Actions (:17)"] --> API
    Cron["cron-job.org (/api/cron/edition)"] --> API
    UserTG["Bot Telegram (/edizione)"] --> API
```

---

## Stack Tecnologico

| Componente | Tecnologie |
| :--- | :--- |
| **Frontend** | Next.js `14.2.15` (App Router, SSR), React `18`, TypeScript, Tailwind CSS, `lucide-react` |
| **Backend** | Python, FastAPI, Uvicorn, SQLAlchemy `2.0`, Pydantic `2`, `httpx`, `psycopg` |
| **Database** | PostgreSQL (produzione su Render) / SQLite (sviluppo locale) |
| **AI & Automazione** | Google Gemini (`gemini-3.1-flash-lite`), GitHub Actions, Webhook Telegram, `cron-job.org` |

---

## Struttura del repository

```text
ai-newsroom/
├── .github/workflows/
│   └── newsroom_edition.yml        # Workflow automatico 3 volte al giorno + workflow_dispatch
├── backend/
│   ├── app/
│   │   ├── main.py                 # API REST, auth X-API-Key, rate limiting, webhook e cron
│   │   ├── config.py               # Configurazione Pydantic Settings
│   │   ├── database.py             # Modelli ORM (Edition, Article, SourceItem) e auto-migrazione
│   │   ├── schemas.py              # Schemi Pydantic request/response
│   │   ├── utils.py                # Categorie, slugify, source Tier 1-3, fallback metrics/framing
│   │   └── services/
│   │       ├── sources_catalog.py  # Catalogo 32 feed RSS per categoria
│   │       └── telegram_bot.py     # Gestione comandi bot (/edizione, /stato, /id)
│   ├── scripts/
│   │   ├── fetch_candidates.py     # Raccolta RSS, filtro anti-promo, clustering e deduplica
│   │   ├── publish_edition.py      # Risoluzione redirect URL, publish batch e digest Telegram
│   │   └── run_cloud_edition.py    # Runner cloud autonomo (discovery + LLM + publish)
│   ├── tests/
│   │   ├── test_pipeline.py
│   │   └── test_publisher.py
│   ├── requirements.txt            # Dipendenze leggere per deploy cloud
│   ├── requirements-local.txt      # Dipendenze complete per pipeline locale (opzionale)
│   ├── Dockerfile
│   └── Procfile
├── frontend/
│   ├── src/
│   │   ├── app/                    # Pagine SSR (home, /article/[id], /metodologia, rss.xml, OG)
│   │   ├── components/             # HomeFeedClient, AudioReaderButton, ThemeToggle, BookmarkButton...
│   │   └── lib/                    # Client API e tipi TypeScript
│   ├── next.config.mjs             # Proxy /api/:path* verso il backend e header di sicurezza
│   └── package.json
├── DEPLOY.md                       # Guida passo-passo al deploy su Render, Vercel, GitHub e Telegram
└── render.yaml                     # Blueprint Infrastructure-as-Code per Render
```

---

## Automazioni a PC spento

Il giornale può pubblicare nuove edizioni in modo completamente autonomo attraverso tre canali:

1. **GitHub Actions** ([newsroom_edition.yml](.github/workflows/newsroom_edition.yml)):
   - Schedulato 3 volte al giorno al minuto `:17` (`17 7,13,19 * * *` UTC → **08:17, 14:17, 20:17** ora solare italiana) e avviabile manualmente dalla scheda **Actions → Run workflow**.
2. **Scheduler esterno puntuale (`cron-job.org`)**:
   - Endpoint dedicato `GET` / `POST /api/cron/edition?per_category=4` protetto da header `X-API-Key` (`ADMIN_API_KEY`). Risponde immediatamente `202 Accepted` avviando generazione e pubblicazione in background.
3. **Bot Telegram (`@laredazioneai_bot`)**:
   - Risponde al webhook `POST /api/telegram/webhook` per utenti autorizzati (`TELEGRAM_ALLOWED_USER_IDS`):
     - `/edizione` (o `/edizione 5`) — raccoglie dai 32 feed RSS, verifica, pubblica sul sito e invia il digest su `@laredazioneai`.
     - `/stato` — mostra il conteggio articoli e i dettagli dell'ultima edizione.
     - `/id` — restituisce il proprio ID Telegram.

---

## API Principali

| Metodo | Endpoint | Accesso | Descrizione |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Pubblico | Stato del servizio e connessione al database |
| `GET` | `/api/status` | Pubblico | Statistiche editoriali e conteggio articoli per categoria |
| `GET` | `/api/articles` | Pubblico | Elenco articoli paginato con filtri (`category`, `topic`, `q`, `exclude_slug`) |
| `GET` | `/api/articles/{id_o_slug}` | Pubblico | Dettaglio completo del dossier con fonti e verifica |
| `POST` | `/api/editions/publish` | `X-API-Key` | Pubblicazione atomica batch (con supporto `update_if_exists`) |
| `POST`/`GET` | `/api/cron/edition` | `X-API-Key` | Trigger asincrono per scheduler esterni (`202 Accepted`) |
| `DELETE` | `/api/articles/{id_o_slug}` | `X-API-Key` | Rimozione di un articolo dal database |
| `POST` | `/api/telegram/webhook` | Secret Telegram | Ricezione aggiornamenti del bot Telegram |

---

## Sviluppo locale

### 1. Backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env   # Configura ADMIN_API_KEY e opzionalmente GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```powershell
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

Apri `http://localhost:3000` nel browser.

### 3. Test
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/ -v
```

---

## Deploy in produzione

Per la configurazione completa su **Render (API + PostgreSQL)**, **Vercel (Frontend)**, **GitHub Secrets** e **Telegram Webhook**, consulta [DEPLOY.md](DEPLOY.md).
