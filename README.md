# PrintFlow AI

**Smarter Orders. Faster Printing. Better Business.**

An agentic AI system that runs a print shop's order desk: it chats with customers, collects missing details, prices the job from the shop's own rate card, checks stock and production capacity, and sends everything to the owner for approval.

| Part | Tech |
|---|---|
| Frontend | React 18, Vite 6, Tailwind CSS 4, Lucide icons, Recharts |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, SQLite |
| Agents | LangGraph workflow + Gemini (AI Mode) or rule-based extractor (Demo Mode) |
| Files | PyMuPDF (PDF), Pillow (images) |

> **New in v4: QR code ordering.** Owner → My QR Code; customers scan to order. See [docs/QR_ORDERING.md](docs/QR_ORDERING.md).
>
> **v3:** artwork pre-flight, invoices & payments, live tracking, notifications, production calendar & machines, AI business insights, employees & roles, suppliers & purchases. See [docs/V3_FEATURES.md](docs/V3_FEATURES.md).
>
> **v2: Customer Marketplace.** Customers sign up, find shops and chat with each shop's own AI agent.
> Open http://localhost:5173 and see [docs/CUSTOMER_MARKETPLACE.md](docs/CUSTOMER_MARKETPLACE.md).

---

## 1. What you need (one-time)

- **Python 3.11+** → https://www.python.org/downloads/ (tick **"Add Python to PATH"** during install)
- **Node.js 20+ (LTS)** → https://nodejs.org
- **VS Code** (optional, recommended)

Check in PowerShell:
```powershell
python --version
node --version
```

---

## 2. Run it on Windows (easy way)

Open the `printflow-ai` folder in VS Code. Open **two terminals** (Terminal → New Terminal).

**Terminal 1 – backend:**
```powershell
powershell -ExecutionPolicy Bypass -File .\start-backend.ps1
```
First run creates a virtual environment, installs packages, creates `.env` and the sample database. Wait for `Uvicorn running on http://127.0.0.1:8000`.

**Terminal 2 – frontend:**
```powershell
powershell -ExecutionPolicy Bypass -File .\start-frontend.ps1
```
Wait for `Local: http://localhost:5173`.

**Open in your browser:**
- Customer marketplace → http://localhost:5173 (demo customer `demo@printflow.test` / `demo1234`)
- Owner dashboard → http://localhost:5173/owner (login `owner` / `owner123`)
- API docs (Swagger) → http://127.0.0.1:8000/docs

---

## 3. Run it on Windows (manual way)

What each command does is in the comment after it.

```powershell
# ---- Backend ----
cd backend
python -m venv .venv                 # make a private Python environment
.\.venv\Scripts\Activate.ps1         # switch into it (you'll see (.venv))
pip install -r requirements.txt      # install Python packages
copy .env.example .env               # create your settings file
python -m app.seed                   # create database + sample data (fresh install only)
python -m app.migrate                # upgrade an existing database (keeps your data)
python -m uvicorn app.main:app --reload --port 8000   # start API

# ---- Frontend (new terminal) ----
cd frontend
npm install                          # install JS packages
npm run dev                          # start website
```

---

## 4. AI Mode vs Demo Mode

| | Demo Mode (default) | AI Mode |
|---|---|---|
| Needs API key | No | Yes (free Gemini key) |
| Understanding messages | Deterministic rules (regex) | Gemini with JSON output |
| Follow-up questions | Templates built from product options | Phrased by Gemini |
| Prices, stock, dates | Python engines | **Same** Python engines |

To switch on AI Mode: get a key at https://aistudio.google.com/apikey, put it in `backend/.env` as `GEMINI_API_KEY=...`, restart the backend. The badge at the top shows the active mode. If a Gemini call fails, that message falls back to Demo Mode and the Agent Activity panel records it. Every chat bubble is labelled "AI-generated (LLM)", "Rule-based reply (Demo Mode)" or "System", so fallback replies are never presented as LLM output.

---

## 5. Demo accounts and sample data

| Login | Password | Role |
|---|---|---|
| `owner` | `owner123` | Owner of *Sri Lakshmi Printers* (full access) |
| `staff` | `staff123` | Production Staff (production tasks + stock only) |
| `manager` / `orders` | `manager123` / `orders123` | Manager / Order Staff (see docs/V3_FEATURES.md) |
| `coastal` | `coastal123` | Owner of a **second** business (shows data isolation) |
| `saiowner` / `abcowner` | `owner123` | Owners of Sri Sai Printers / ABC Digital Prints |
| `demo@printflow.test` | `demo1234` | **Customer** account (log in at `/login`) |

Sample order IDs for tracking: `PF-DEMO-1001` … `PF-DEMO-1009`.

**Reset everything**: Owner dashboard → sidebar → *Reset demo data* (or run `python -m app.seed`).

---

## 6. Run the tests

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m pytest -v
```
15 tests cover: extraction without invented values, the full demo flow, multi-field messages, contradictions, quote versioning, brochure stock shortage, flyer deadline conflict, pricing changes, roles, business isolation, request-changes, owner quote override, duplicate detection, and file inspection.

---

## 7. Project structure

```
printflow-ai/
├─ backend/
│  ├─ app/
│  │  ├─ main.py              FastAPI app, error handling, startup
│  │  ├─ config.py            settings from .env
│  │  ├─ database.py          SQLAlchemy engine/session
│  │  ├─ models.py            all database tables
│  │  ├─ seed.py              sample business, products, stock, orders
│  │  ├─ agents/
│  │  │  ├─ graph.py          LangGraph workflow (the 7 agents)
│  │  │  ├─ extraction.py     Demo Mode extractor + validation of LLM output
│  │  │  └─ llm.py            Gemini REST client (AI Mode)
│  │  ├─ services/            deterministic business tools
│  │  │  ├─ pricing.py        quotation engine
│  │  │  ├─ inventory.py      material estimates, stock checks
│  │  │  ├─ scheduling.py     capacity planning, deadline conflicts
│  │  │  ├─ orders.py         statuses, audit, quotes, notifications
│  │  │  ├─ files.py          PDF/image inspection
│  │  │  └─ auth.py           login tokens, roles
│  │  └─ routers/             customer.py (public) and owner.py (dashboard)
│  ├─ tests/                  pytest suite
│  ├─ requirements.txt
│  └─ .env.example
├─ frontend/
│  └─ src/
│     ├─ pages/CustomerPortal.jsx
│     ├─ pages/owner/         Overview, Orders, Approvals, Production, Inventory,
│     │                       Pricing, Customers, Payments, Analytics, Activity
│     ├─ components/ui.jsx    shared design system
│     └─ api.js
├─ docs/  ARCHITECTURE.md · API.md · DEMO_GUIDE.md
├─ start-backend.ps1
└─ start-frontend.ps1
```

---

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `running scripts is disabled on this system` | Use `powershell -ExecutionPolicy Bypass -File .\start-backend.ps1`, or run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| `python` not found | Reinstall Python with "Add to PATH" ticked, then reopen VS Code |
| Website says "Cannot reach the server" | Backend isn't running. Start Terminal 1 and check http://127.0.0.1:8000/api/health |
| `Port 8000 is already in use` | Close the other terminal running it, or use `--port 8001` and change the port in `frontend/vite.config.js` |
| Strange data after many demos | Owner dashboard → *Reset demo data* |
| Flyer/visiting card dates look different | Dates are relative to today; Sundays are non-working days. Reset demo data for fresh capacity |
| `pip install` fails on pymupdf | Upgrade pip: `python -m pip install --upgrade pip`, then retry |
| AI Mode badge not showing | Check `GEMINI_API_KEY` in `backend/.env` and restart the backend |

---

## 9. Known limitations (honest list)

- **Notifications are in-app only.** No SMS/WhatsApp/email is sent.
- **No real payment gateway.** Payments are recorded manually; invoices and PDF are generated by the app.
- **Auth is basic**: signed tokens + hashed passwords, no password reset or user management screen.
- **Scheduling is a capacity model** (minutes per working day), not machine-by-machine planning.
- **Material estimates** use a simple imposition (units per sheet) + 5% wastage.
- **File inspection** checks type, size, page dimensions, bleed vs ordered size, image resolution and colour mode. It cannot verify colour accuracy, safe zones, overprint or content, and it never declares a file "print-ready".
- **Demo Mode** understands common phrasings only; unusual wording may need rephrasing. AI Mode handles free text better.
- **Multi-business** is supported in the data model and APIs; the customer portal is wired to one demo business (`sri-lakshmi-printers`).
- SQLite is for the prototype; switch `DATABASE_URL` to PostgreSQL for production.
