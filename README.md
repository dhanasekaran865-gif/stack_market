# STACK MARKET — Live Technology Auction Platform

**Tagline:** *Bid Smart. Build Better. Think Beyond.*

A production-grade, real-time technology auction platform supporting **40 teams** across **4 independent simultaneous auction rooms** (Groups A, B, C, D), **8 sequential technology categories**, **500 Stack Coins (SC)** starting budget per team, server-authoritative countdown timers, anti-sniping protection, WebSocket live bidding, role-based access control, full audit logging, and isolated demo sandbox mode.

---

## Architecture Overview

| Layer | Technology | Purpose |
|---|---|---|
| **Frontend** | Next.js 15 (App Router), TypeScript, Tailwind CSS, Framer Motion, Lucide Icons | Premium dark-navy trading marketplace UI for Teams, Super Admin, Public Display, and Demo Sandbox |
| **Backend** | Python FastAPI, SQLAlchemy 2.0, WebSockets | Server-validated bidding engine, per-group locking, authoritative timer watcher, RBAC, rate limiting, PDF/XLSX/CSV exports |
| **Database** | **Supabase PostgreSQL** (production migration included) / SQLite WAL (zero-config local dev) | Persistent relational schema with foreign keys, check constraints, unique constraints (`(team_id, category_id)`), and immutable transaction ledger |
| **Realtime** | Native authenticated WebSockets (`/ws/live`, `/ws/public`, `/ws/demo`) | Instant bid updates, outbid alerts, countdown sync, anti-snipe extensions, and auto-reconnection |

---

## Quick Start (Local Development)

### 1. Backend (FastAPI)

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # edit JWT_SECRET and ADMIN_PASSWORD for production
uvicorn app.main:app --reload --port 8000
```

- Health check: http://localhost:8000/api/health
- Interactive OpenAPI docs: http://localhost:8000/docs

### 2. Frontend (Next.js)

```powershell
cd frontend
npm install
copy .env.example .env.local
npm run dev
```

- Landing Page: http://localhost:3000
- Login Portal: http://localhost:3000/login
- Team Portal: http://localhost:3000/team
- Live Auction Room: http://localhost:3000/team/auction
- Super Admin Master Dashboard: http://localhost:3000/admin
- Public LED / Projector Display: http://localhost:3000/display
- Isolated Demo Sandbox: http://localhost:3000/demo

---

## Supabase PostgreSQL Setup (Production)

1. Create a new Supabase project.
2. Open **SQL Editor → New Query**.
3. Copy and run the entire migration file: [`backend/migrations/001_supabase_schema.sql`](backend/migrations/001_supabase_schema.sql).
   - Creates all 12 relational tables (`admins`, `event_settings`, `categories`, `groups`, `teams`, `products`, `auctions`, `bids`, `purchases`, `transactions`, `notifications`, `audit_logs`).
   - Enforces Row Level Security (RLS) so direct browser PostgREST requests cannot tamper with wallets, bids, or credentials.
4. Set `DATABASE_URL` in `backend/.env` using your Supabase connection string:
   ```env
   DATABASE_URL=postgresql+psycopg://postgres.[PROJECT_REF]:[PASSWORD]@aws-0-[REGION].pooler.supabase.com:6543/postgres
   ```
5. Start FastAPI — core categories (Stack 01–08), all 60 catalog products, 4 groups (A–D), and the initial Super Admin account are seeded idempotently on startup.

---

## Default Admin & Team Login Instructions

### Super Admin Login
- **URL:** `/login` → select **Super Admin** tab
- **Default Username:** `admin`
- **Default Password:** `StackMarket@Admin2026` *(change `ADMIN_PASSWORD` in `backend/.env` before hosting live)*

### Team Credentials Setup
1. Log into `/admin/teams`.
2. Click **Auto-Fill 40 Teams (10/Group)** to instantly create `SM-A01`–`SM-A10`, `SM-B01`–`SM-B10`, `SM-C01`–`SM-C10`, and `SM-D01`–`SM-D10` with **500 SC** each (or register custom teams manually).
3. Click **Export Credentials CSV** immediately to download the team login sheet (passwords are bcrypt-hashed in the database and cannot be viewed again).

---

## Environment Variables

### `backend/.env`
| Variable | Description |
|---|---|
| `DATABASE_URL` | Supabase PostgreSQL DSN (or local SQLite `sqlite:///./stack_market.db`) |
| `DEMO_DATABASE_URL` | Separate isolated DB for Demo Mode (never modifies live event data) |
| `JWT_SECRET` | Strong random secret used to sign JWT session tokens |
| `JWT_EXPIRE_MINUTES` | Session lifetime (default `720`) |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Initial Super Admin bootstrap account |
| `DEFAULT_STARTING_BUDGET` | Starting Stack Coins per team (default `500`) |
| `DEFAULT_BID_INCREMENT` | Default minimum bid increment (default `10`) |
| `DEFAULT_AUCTION_DURATION_SECONDS` | Default lot duration (default `60`) |
| `DEFAULT_ANTI_SNIPE_ENABLED` | Enable final-10s anti-sniping extension (default `true`) |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) |

### `frontend/.env.local`
| Variable | Description |
|---|---|
| `NEXT_PUBLIC_API_URL` | Public URL of the FastAPI backend (e.g. `http://localhost:8000`) |
| `NEXT_PUBLIC_WS_URL` | Public WebSocket URL of the FastAPI backend (e.g. `ws://localhost:8000`) |

> **Security Note:** Never place database URLs, service-role keys, or `JWT_SECRET` in `frontend/.env.local`.

---

## Running Automated Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

All 13 automated suites verify: 40-team/4-group setup, 500 SC allocation, inventory validation (≥10 slots/category/group), independent room operation, group isolation, invalid/low/insufficient bids, outbid re-bidding, pause/resume blocking, concurrent bid serialization, atomic wallet deduction only for winners, sequential category gating, anti-sniping extension, report reconciliation & CSV/XLSX/PDF exports, RBAC enforcement, public display sanitization, and isolated Demo Mode.

---

## Deployment Notes

- **Backend:** Deploy FastAPI container or Python service (e.g., Render, Railway, Fly.io, or VPS with `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1` — keep 1 worker when using in-process asyncio room locks & WebSocket broadcast manager, or back WebSockets/locks with Redis for horizontal scaling).
- **Frontend:** Deploy `frontend/` to Vercel or Node server (`npm run build && npm run start`) pointing `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_WS_URL` to your HTTPS/WSS backend URL.
- **Database:** Supabase PostgreSQL (pooler connection string).
- **Docker Compose:** `docker compose up --build` starts both services locally.
