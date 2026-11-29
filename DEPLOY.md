# Guida al Deploy Pubblico — La Redazione AI

Questa guida spiega come pubblicare **AI Newsroom** online in circa 5 minuti su **Render (Backend + PostgreSQL)** e **Vercel (Frontend)**, alimentato da **Antigravity** come ricercatore.

---

## 1. Carica il progetto su GitHub

Il file `.gitignore` nella root esclude già `.env`, `.venv`, `newsroom.db`, `node_modules` e `.next`.

```powershell
cd C:\Users\hp\.gemini\antigravity\scratch\ai-newsroom
git init
git add .
git commit -m "AI Newsroom pronto per produzione"
git branch -M main
git remote add origin https://github.com/<TUO-UTENTE>/ai-newsroom.git
git push -u origin main
```

---

## 2. Deploy del Backend + PostgreSQL su Render

1. Vai su [dashboard.render.com](https://dashboard.render.com/) → **New +** → **Blueprint**.
2. Collega il repository GitHub: Render rileverà automaticamente `render.yaml` creando:
   - il database PostgreSQL gestito `ai-newsroom-db`;
   - il servizio web leggero `ai-newsroom-api` (`ENABLE_AUTONOMOUS_SCHEDULER=false`, ~60–90 MB RAM, senza Playwright/Chromium).
3. Al termine del deploy, annota:
   - l'URL pubblico del backend (es. `https://ai-newsroom-api.onrender.com`);
   - la variabile **`ADMIN_API_KEY`** generata automaticamente nella sezione **Environment** del servizio `ai-newsroom-api`.
4. Verifica che `https://ai-newsroom-api.onrender.com/api/health` risponda `{"status":"ok","database":"ok",...}`.

*(In alternativa a Render, puoi usare **Railway** puntando alla cartella `backend/` con il `Dockerfile` o `Procfile` già pronti e un servizio PostgreSQL collegato.)*

---

## 3. Deploy del Frontend su Vercel

1. Vai su [vercel.com/new](https://vercel.com/new) e importa lo stesso repository GitHub.
2. Imposta **Root Directory** = `frontend`.
3. Aggiungi queste due **Environment Variables** su Vercel:
   - `BACKEND_INTERNAL_URL` = `https://ai-newsroom-api.onrender.com` *(senza slash finale)*
   - `NEXT_PUBLIC_SITE_URL` = `https://<il-tuo-progetto>.vercel.app`
4. Clicca **Deploy** e verifica l'URL assegnato da Vercel (es. `https://la-redazione-ai.vercel.app`).

---

## 4. Allinea `ALLOWED_ORIGINS` sul Backend

Torna su **Render** → `ai-newsroom-api` → **Environment** e imposta:
- `ALLOWED_ORIGINS` = `https://<il-tuo-progetto>.vercel.app`

*(Se in futuro colleghi un dominio personalizzato su Vercel, es. `https://tuodominio.it`, ti basterà aggiornare `NEXT_PUBLIC_SITE_URL` su Vercel e aggiungere `https://tuodominio.it` in `ALLOWED_ORIGINS` su Render.)*

---

## 5. Pubblicare nuove edizioni dal vivo con Antigravity

Una volta online, il flusso ottimizzato in 3 step (consumo minimo di token, zero duplicati) è:

1. **Discovery a 0 token**:
   ```powershell
   cd C:\Users\hp\.gemini\antigravity\scratch\ai-newsroom\backend
   .\.venv\Scripts\python.exe scripts\fetch_candidates.py --api-url https://ai-newsroom-api.onrender.com --max-age-hours 36
   ```
2. **Fact-checking & Stesura con Antigravity**:
   Antigravity incrocia i candidati con `search_web`, verifica le fonti per Tier (1–3) e genera il JSON dell'edizione.
3. **Pubblicazione atomica con pulizia URL e `X-API-Key`**:
   ```powershell
   .\.venv\Scripts\python.exe scripts\publish_edition.py --input edition.json --api-url https://ai-newsroom-api.onrender.com --api-key <LA_TUA_ADMIN_API_KEY>
   ```
   *(Opzionale: per inviare automaticamente la sintesi dell'edizione anche su un canale Telegram, imposta `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` e `NEXT_PUBLIC_SITE_URL`, oppure passali come `--telegram-bot-token`, `--telegram-chat-id`, `--site-url`.)*

---

## 6. Edizioni a PC Spento (Dal Telefono via Telegram + GitHub Actions)

### A. Edizioni Automatiche 3 volte al giorno (GitHub Actions)
Il workflow `.github/workflows/newsroom_edition.yml` esegue automaticamente `backend/scripts/run_cloud_edition.py` alle **08:00, 14:00 e 20:00** (ora solare italiana) anche a PC spento, ed è avviabile anche dal telefono tramite l'app GitHub (**Actions → Run workflow**).

Su GitHub vai in **Settings → Secrets and variables → Actions → New repository secret** e aggiungi:

| Secret | Valore |
| :--- | :--- |
| `NEWSROOM_API_URL` | `https://ai-newsroom-api.onrender.com` |
| `ADMIN_API_KEY` | la stessa `ADMIN_API_KEY` di Render |
| `NEXT_PUBLIC_SITE_URL` | `https://<il-tuo-progetto>.vercel.app` |
| `GEMINI_API_KEY` | chiave gratuita di Google AI Studio *(consigliata per articoli sintetizzati da Gemini)* |
| `TELEGRAM_BOT_TOKEN` | token del bot Telegram (`@laredazioneai_bot`) |
| `TELEGRAM_CHAT_ID` | `@laredazioneai` |

### B. Lanciare `/edizione` dal Telefono su Telegram (Webhook su Render)
1. Su **Render** → `ai-newsroom-api` → **Environment**, aggiungi:
   - `GEMINI_API_KEY` = la tua chiave Google AI Studio
   - `TELEGRAM_BOT_TOKEN` = token del bot
   - `TELEGRAM_CHAT_ID` = `@laredazioneai`
   - `TELEGRAM_ALLOWED_USER_IDS` = il tuo ID numerico (lo scopri scrivendo `/id` al bot)
   - `TELEGRAM_WEBHOOK_SECRET` = una stringa segreta casuale
   - `NEXT_PUBLIC_SITE_URL` = `https://<il-tuo-progetto>.vercel.app`
   - `TELEGRAM_POLLING` = `false`
2. Registra il webhook una sola volta aprendo questo link (o con `Invoke-RestMethod` / `curl`):
   ```text
   https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook?url=https://ai-newsroom-api.onrender.com/api/telegram/webhook&secret_token=<TELEGRAM_WEBHOOK_SECRET>
   ```
3. Da quel momento ti basta aprire Telegram dal telefono e scrivere **`/edizione`** a `@laredazioneai_bot` per pubblicare nuove notizie a PC spento.
