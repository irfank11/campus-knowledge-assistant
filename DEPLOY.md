# Campus Knowledge Assistant — Deployment (Vercel + Render)

Prepared 20 Dec 2026. Clean copy, no `.env`, no secrets.
Source zip: `campus-knowledge-assistant-simple-frontend-design-improvement-df702`
Clean copy: `~/workspace/projects/campus-knowledge-assistant/deploy/`

## What changed vs the zip (deploy copy only)
1. `backend/app/core/config.py` — DATABASE_URL normalizer: `postgres://` /
   `postgresql://` are rewritten to `postgresql+psycopg://`. Render Postgres
   hands out `postgres://` URLs; without this SQLAlchemy defaults to the
   psycopg2 driver, which is NOT installed (project uses psycopg 3). MySQL
   URLs are untouched, so local dev is unaffected.
2. `backend/.env.example` — the example JWT value was replaced with
   `change-me-to-a-long-random-secret-in-production` (it was a real-looking
   value in an example file that goes into git).
3. Removed: `.env`, `__pycache__`, `.pytest_cache`, `.deck-work`,
   `presentation/`, `uploads/` (kept `backend/uploads/.gitkeep` only),
   `node_modules`, `frontend/dist`, `Archive.zip`, `.DS_Store`, `*.pyc`.
   Secret scan of the clean copy: Pinecone key-pattern matches 0, Gemini
   key-pattern matches 0, `.env` files 0. (One `sk-` hit is just package
   names in `frontend/package-lock.json`.)

## Order of operations
1. **Render Postgres first** — create a free PostgreSQL database in Render.
   Copy its **External Database URL** (starts `postgres://`).
2. **Render web service** (backend) — see settings below. Set env vars in
   the Render dashboard (names only listed here; values come from the
   user's original `backend/.env`, entered via the dashboard, never pasted
   into chat or git). After first deploy succeeds, run migrations:
   `alembic upgrade head` from the Render Shell (or as a one-off job).
   Copy the service URL, e.g. `https://campus-knowledge-backend.onrender.com`.
3. **Vercel** (frontend) — root directory `frontend`, set
   `VITE_API_BASE_URL` to the Render service URL from step 2, deploy.
   Copy the Vercel URL, e.g. `https://campus-knowledge-assistant.vercel.app`.
4. **Back to Render** — set `FRONTEND_URL` to the Vercel URL and redeploy
   (CORS only allows that one origin). Then test end-to-end.

## Render — web service settings
- Type: Web Service. Source: this repo (see "GitHub" note below).
- Root directory: `backend`
- Runtime / environment: Python. Python version: **3.12** (local test used
  3.12.3; requirements pin grpcio/pymupdf wheels that need a modern Python;
  do NOT use 3.13 — untested here).
- Build command: `pip install -r requirements.txt`
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Free plan: spins down after inactivity (first request after idle is slow);
  disk is ephemeral (see "Uploads" below).
- Health check path: `/api/health`

### Render env vars (names only — values from the user's original .env)
- `DATABASE_URL` = Render Postgres External Database URL
- `JWT_SECRET_KEY` = a long random secret (generate a fresh one; do NOT reuse
  the example value)
- `JWT_ALGORITHM` = HS256
- `ACCESS_TOKEN_EXPIRE_MINUTES` = 120
- `PINECONE_API_KEY`, `PINECONE_INDEX_NAME` (= campus-knowledge),
  `PINECONE_NAMESPACE` (= default), `PINECONE_CLOUD` (= aws),
  `PINECONE_REGION` (= us-east-1)
- `GEMINI_API_KEY`, `LLM_MODEL` (= gemini-flash-latest),
  `EMBEDDING_MODEL` (= models/gemini-embedding-001),
  `EMBEDDING_DIMENSIONS` = 768
- `UPLOAD_DIR` = uploads
- `MAX_UPLOAD_SIZE_MB` = 25
- `OCR_ENABLED` = true, `OCR_ENGINE` = auto, `OCR_LANGUAGE` = eng,
  `OCR_DPI` = 300, `OCR_MIN_TEXT_CHARS` = 15, `OCR_USE_GEMINI_FALLBACK` = true
  (Note: no `tesseract` binary on Render free — OCR falls back to Gemini
  Vision automatically, per the code.)
- `RAG_TOP_K` = 5, `RAG_MIN_SCORE` = 0.70, `CHUNK_SIZE` = 1000,
  `CHUNK_OVERLAP` = 150, `CHAT_HISTORY_TURNS` = 4
- `FRONTEND_URL` = the Vercel URL (set after step 3, then redeploy)
- `ENVIRONMENT` = production, `LOG_LEVEL` = INFO

## Vercel — project settings
- Framework preset: Vite (React). Root directory: `frontend`
- Build command: `npm run build`
- Output directory: `dist` (Vite default)
- Install command: `npm install`
- Node version: 24 works locally (tested 24.22.1); Vite 4 + React 18.
- Env var: `VITE_API_BASE_URL` = Render service URL from step 2
  (e.g. `https://campus-knowledge-backend.onrender.com` — no trailing slash).
  The frontend defaults to `http://localhost:8000` if this is unset, so it
  MUST be set or the deployed site will call localhost.

## GitHub note (blocker for one-click deploys)
- `gh` CLI is installed but NOT logged in (`gh auth status`: not logged into
  any GitHub hosts). No GitHub repo was created — creating one needs the
  user's GitHub sign-in (browser) or `gh auth login`.
- Either: the parent/browser agent creates a repo from the clean copy and
  connects Render + Vercel to it (recommended), or deploys via the Vercel
  CLI / Render dashboard manual upload. Do NOT commit the original zip's
  `.env` — the clean copy has none.

## Uploads — known limitation (do NOT silently change)
- Uploaded documents are stored on local disk under `backend/uploads/`
  (`app/utils/file_utils.py: save_upload`). On Render's free plan the disk
  is ephemeral: files vanish on every redeploy/restart, and the file path
  stored in the DB will point at a missing file. The already-uploaded
  documents in the zip (9 MB, ~20 PDFs/images) were NOT copied into the
  deploy copy and are NOT in the deployed DB.
- Consequence: after deployment, an admin must re-upload documents, and
  they will need re-uploading after restarts/redeploys. A durable fix
  (S3/R2/Render persistent disk) is a separate decision — not done here.

## Local test results (20 Dec 2026)
- Frontend: `npm install && npm run build` — PASSED. Vite 4.5.14, 1,788
  modules, built in 6.3s, `dist/` 452 KB (Node 24.22.1, npm 10.9.4).
- Backend: venv (Python 3.12.3) + `pip install --only-binary=:all:
  -r requirements.txt` — PASSED, exit 0, ~4.5 min, all packages installed
  (FastAPI 0.111.0, SQLAlchemy 2.0.31, psycopg 3.2.4, langchain 0.3.27,
  pinecone 6.0.2, pymupdf 1.25.5, grpcio 1.67.1).
- Backend import: `import app.main` — PASSED with a dummy Postgres URL;
  the DATABASE_URL normalizer rewrote the scheme to
  `postgresql+psycopg` as intended. All 25 routes registered, including
  `/api/health`, `/api/health/ready`, `/api/auth/*`, `/api/chat/*`,
  `/api/documents/*`, `/api/users`, `/docs`.
- Backend live run (uvicorn, port 8123, no DB / no API keys):
  `GET /api/health` → 200 `{"status":"ok"}`; `GET /api/health/ready` →
  503 `{"status":"degraded","checks":{"database":false,"pinecone":false}}`
  — expected and correct with no DB and no keys set; `/docs` → 200.
  CORS preflight from a non-allowed origin was rejected (400) — CORS is
  locked to FRONTEND_URL only, so FRONTEND_URL must be the real Vercel URL.
- Warnings only: google-api-core/google-auth emit FutureWarnings that
  pinned grpcio 1.67.1 lacks Post-Quantum Cryptography support and that
  Google will require grpcio >= 1.83.0 in April 2027. Non-blocking now;
  the pins should be revisited before April 2027.
- No live DB was used locally and no alembic migration was run against
  any database (per instructions); `alembic upgrade head` is a post-deploy
  step on Render (see order of operations).

## End-to-end checks after deploy
1. `GET <render-url>/api/health` → `{"status":"ok"}`
2. `GET <render-url>/api/health/ready` → 200 with database + pinecone true
   (after `alembic upgrade head` and with Pinecone/Gemini keys set)
3. Open the Vercel URL, register a user, log in, ask a question in chat.
4. Admin: upload a document, wait for ingestion, ask a question about it.
