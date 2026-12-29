# SAJHA AI — upgraded prototype

**One Network. Shared Capabilities. Bigger Opportunities.**

SAJHA AI is a collective-commerce prototype that connects buyers, small entrepreneurs and business-support / fulfilment partners. A buyer can describe an order, review extracted details, discover a collective supplier proposal, receive entrepreneur approvals, and confirm the order. Partners can publish material or logistics listings and respond to relevant sourcing requests.

This is a functional hackathon prototype, not a production marketplace. Sample accounts and seed listings are fictional demo data. Supplier listings and prices are partner-entered and are not independently verified.

## Main capabilities

### Three role-based workspaces

- **Buyer:** natural-language requirement analysis, editable confirmation, proposals, entrepreneur allocation review, quotation review, organisation profile, and confirmed-order tracking.
- **Entrepreneur:** product/capacity profile, opportunity radar, collaboration decisions, deterministic pricing calculator, sourcing recommendations, market intelligence, and production-status updates.
- **Partner / fulfilment:** organisation profile, raw-material and logistics listings, listing edit, CSV listing import, price history snapshots, relevant sourcing requests, and fulfilment-status updates.

### Intelligence modules

1. **Requirement understanding:** Anthropic LLM integration when configured; validated structured output; conservative rule-based fallback when no key is configured or the request fails.
2. **Opportunity Radar:** deterministic matching of saved buyer requirements against an entrepreneur's product and available capacity.
3. **Capacity Intelligence:** deterministic capacity calculation using working days, free capacity, material units and product match. The system returns allocation, combined capacity and any gap.
4. **Smart Pricing Advisor:** deterministic calculation from entered material, manufacturing, labour, packaging, transport, other costs and margin.
5. **Smart Sourcing Assistant:** matches requested materials against partner-entered listings; an LLM may explain the supplied matches, but must not invent suppliers or availability.
6. **Market Price Intelligence:** partner-entered listing prices, calculated min / max / average prices and listing snapshots created when partners add or update listings. CSV import is supported.
7. **Market / supplier landscape analysis:** analysis of the records currently stored in SAJHA. LLM interpretation is optional and grounded in those records. It does not claim to know overall market size, market share or competitor identities.

**Important AI boundary:** only requirement understanding, sourcing explanations and market-analysis interpretation call an LLM. Pricing, capacity allocation, price statistics and opportunity matching use deterministic Python logic. When an API key is absent, fallbacks are labelled as non-generative. Never represent sample records as live market evidence.

## Tech stack

- Frontend: React 18, Vite, JavaScript, custom responsive CSS.
- Backend: Python, FastAPI, Pydantic, SQLAlchemy.
- Database: SQLite by default; PostgreSQL URL support is included but should be tested in the deployment environment.
- Optional LLM: Anthropic Messages API through `ANTHROPIC_API_KEY`.
- Tests: pytest, FastAPI TestClient and HTTPX.

The frontend intentionally uses a small dependency set and custom CSS rather than introducing TypeScript, Tailwind or a component framework into the existing codebase.

## Project structure

```text
SAJHA-AI-FINAL/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI app, authentication, business profile
│   │   ├── db.py              # SQLAlchemy models, seed accounts, password hashing
│   │   ├── engine.py          # Parsing, product normalization, capacity and quote logic
│   │   ├── flow.py            # Requirement workflow, proposals, partner requests, orders
│   │   ├── extra.py           # Listings, account profiles, pricing, price snapshots
│   │   └── intelligence.py    # Market, price-history, CSV and sourcing intelligence APIs
│   └── requirements.txt
├── frontend/
│   ├── src/main.jsx
│   ├── src/style.css
│   └── package.json
├── docs/architecture.md
├── tests/
└── .env.example
```

## Local setup on Windows

Requirements: Python 3.10+ and Node.js 18+.

### 1. Extract and open in VS Code

Open the `SAJHA-AI-FINAL` folder in VS Code.

Copy `.env.example` to `.env` in the project root. Set a long random `SECRET_KEY`. Add an Anthropic API key only if you want to enable the LLM features.

### 2. Start the backend

In VS Code Terminal 1:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Backend API documentation: http://localhost:8000/docs

### 3. Start the frontend

In VS Code Terminal 2:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

Vite proxies `/api` requests to `http://localhost:8000`.

### 4. Run tests

From the project root, with the backend dependencies installed:

```powershell
py -m pytest -q
```

### Demo logins

All listed accounts use the fictional sample password `demo1234`.

| Role | Email |
|---|---|
| Buyer | `buyer@demo.in` |
| Entrepreneur | `a@demo.in` |
| Entrepreneur | `b@demo.in` |
| Entrepreneur | `c@demo.in` |
| Fabric / material partner | `fabric@demo.in` |
| Transport partner | `transport@demo.in` |

The demo accounts are created at backend startup if the database is empty. The first startup creates the demo dataset; restarting with the same database preserves your changes.

## Main demonstration workflow

1. Sign in as the buyer and open **New requirement**.
2. Enter: `I need 500 reusable cotton bags delivered within 15 days.`
3. Select **Understand requirement**, review the extracted values, then confirm them.
4. Sign in as an entrepreneur and review the opportunity / proposal. Accept or reject the proposed contribution.
5. If a participant rejects, the backend recalculates the collective allocation and marks the proposal for buyer revision if capacity is insufficient.
6. Sign in as a relevant partner and review the sourcing request. Partner requests are filtered by material relevance and delivery location where available.
7. After all assigned entrepreneurs accept, the buyer can confirm the proposal. A trackable order is then created.
8. Entrepreneurs update production progress; accepted fulfilment partners update dispatch; the buyer confirms delivery after dispatch.

## Useful API groups

- `/api/auth/*` — registration and login.
- `/api/profile` — entrepreneur production profile.
- `/api/account-profile` — buyer / partner / entrepreneur organisation details.
- `/api/requirements/*` — requirement analysis and confirmation.
- `/api/proposals*` — proposal review, decisions, revision, quotation adjustment and history.
- `/api/opportunities` — opportunity radar.
- `/api/partner-requests*` — partner sourcing-request workflow.
- `/api/listings*` — partner listings.
- `/api/pricing` — deterministic pricing calculation; `/api/proposals/{id}/quote` adjusts proposal packaging, transport and margin assumptions before order confirmation.
- `/api/market/prices` and `/api/market/price-history` — stored prices and snapshots.
- `/api/market/prices/import-csv` — partner CSV import.
- `/api/intelligence/market-analysis` — record-grounded market analysis.
- `/api/intelligence/sourcing` — supplier matching and optional AI explanation.
- `/api/orders*` — order tracking and role-restricted status progression.
- `/api/dashboard`, `/api/notifications` — workspace data.

## CSV import format

Partner users can import listings in the Listings screen or call `POST /api/market/prices/import-csv` with JSON containing `csv_text`.

```csv
kind,item,location,price,quantity
material,Cotton fabric,Madurai,85,400
logistics,Local delivery,Madurai,1500,2
```

`kind` must be `material` or `logistics`. Prices are in INR as entered by the partner. Each imported listing receives an initial price snapshot.

## Security and configuration notes

- A configured `SECRET_KEY` should be used to keep signed sessions valid across backend restarts.
- Keep `.env` out of Git. The `.gitignore` excludes it.
- The demo password is intentionally shared by all sample accounts; change demo credentials before any external deployment.
- SQLite is the default local database. PostgreSQL connection support is included, but PostgreSQL migrations, concurrency and deployment behaviour have not been validated as part of this package check.
- This prototype does not include production-grade email/SMS delivery, payment processing, identity verification, external market feeds or a live competitor data provider.

## Verification performed for this ZIP

- Backend automated tests: **9 passed** in the review environment.
- Separate API smoke test: buyer requirement → entrepreneur approvals → buyer confirmation → production progress → partner dispatch → buyer delivery completed successfully.
- Frontend JSX/JavaScript syntax parsing: passed.
- Full Vite production build: **not verified here** because the package registry was unreachable during dependency installation (`EAI_AGAIN`). Run `npm install` and `npm run build` on your laptop before submission.
- Live Anthropic request: **not verified**; mock-response tests pass, but a real `ANTHROPIC_API_KEY` and network access are required.

## Known limitations

- The built-in deterministic parser is a conservative fallback and will not understand every product description. The LLM path requires a valid API key, model access and network connectivity.
- Capacity planning is a transparent heuristic, not a full industrial scheduling/operations-research solver. It uses saved daily capacity, working days, free capacity and available material units.
- Material sourcing is based on partner-entered listings; listing quantity is not proof of reservation or guaranteed supply.
- Market analysis describes only records present in this database. It is not a substitute for verified external market research.
- Price history starts when listings are created or updated after this version is installed; it is not historical market data.
- Authentication and role checks are appropriate for a local hackathon prototype, not a security-audited public production service.
- Frontend build and backend tests must be run on the target laptop before the final event submission.
