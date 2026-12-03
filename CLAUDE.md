# CLAUDE.md — SalesRevive

## Project summary
SalesRevive is a portfolio-grade LangGraph multi-agent system for **Aqualine Industries**, a *fictional*
building-products manufacturer (water tanks, pipes, fittings) that sells through ~300 dealers across India.
A **Sales Intelligence** agent finds dealers whose sales are falling or have stopped (ignoring normal
seasonal dips), ranks them by revenue at risk × recovery likelihood and explains the likely cause. A
**Dealer Engagement** agent picks eligible approved offers and drafts email + WhatsApp messages that a
manager must approve (LangGraph `interrupt()`). An **Escalation** agent routes per-manager reports through a
YAML escalation matrix and tracks cases. A **Measurement** step simulates 60 days and estimates incremental
revenue against a matched control group (difference-in-differences). All data is synthetic; demo mode
(no keys, no real sending) is the default.

## Stack
- Backend: Python 3.11/3.12, FastAPI, LangGraph (SQLite checkpointer), langchain-core, Pydantic v2, SQLAlchemy
- DB: SQLite by default; Postgres (e.g. Supabase) when `DATABASE_URL` is set
- Data/ML: pandas, numpy, scikit-learn
- LLM: Groq (models from `.env`); template fallback when `GROQ_API_KEY` is empty
- Frontend: React + Vite + Tailwind, Recharts, React Flow (`@xyflow/react`); SSE for live progress
- Sending: SMTP (Gmail App Password) / local `aiosmtpd` stand-in + Outbox; WhatsApp Cloud API / simulated phone
- Reports: openpyxl (Excel), reportlab (PDF). Tests: pytest
- Deploy: backend on Hugging Face Spaces (Docker), frontend on Vercel

## Folder layout (target)
```
salesrevive/
├─ backend/
│  ├─ app/
│  │  ├─ main.py            FastAPI app, routes, SSE, static UI
│  │  ├─ config.py          settings from .env
│  │  ├─ db/                SQLAlchemy models, session, seeding
│  │  ├─ agents/            intelligence.py, engagement.py, escalation.py, measurement.py
│  │  ├─ graph.py           LangGraph wiring + interrupt approval
│  │  ├─ runs.py            run registry, event fan-out, resume
│  │  ├─ guardrails.py      draft checks (numbers, offers, contacts)
│  │  └─ services/          llm.py, email.py, whatsapp.py, reports.py, clock.py
│  ├─ tests/                pytest suites + local mail/WhatsApp stand-ins
│  └─ requirements.txt      pinned
├─ data/                    generate.py (seeded synthetic data) + README.md
├─ config/escalation.yaml   escalation matrix (editable)
├─ eval/                    evaluation scripts (detection, root cause, guardrails)
├─ frontend/                React app
├─ docs/                    REFERENCE_NOTES.md, architecture notes
├─ run.bat / run.sh         one-command start
├─ Dockerfile               Hugging Face Spaces image
└─ .env.example
```
`_reference/` holds private reference material. It is git-ignored and must never be committed.

## Commands
| Task | Windows (cmd) | macOS / Linux |
|---|---|---|
| One-command start | `run.bat` | `./run.sh` |
| Activate venv | `backend\.venv\Scripts\activate` | `source backend/.venv/bin/activate` |
| Generate data (CSV) | `python data\generate.py` | `python data/generate.py` |
| Rebuild DB | `cd backend && python -m app.db.seed --reset` | same |
| Tests | `cd backend && python -m pytest -q` | `cd backend && python -m pytest -q` |
| Backend only | `cd backend && python -m uvicorn app.main:app --reload` | same |
| Frontend dev | `cd frontend && npm install && npm run dev` | same |
| Evaluation | `python eval\run_eval.py` | `python eval/run_eval.py` |

## Rules (apply in every phase)
- Never copy code or text from `_reference/`; learn the pattern, write fresh code.
- Never use the names of the real companies in the reference material, or any real person's name, email or
  phone number. Dealers use made-up names, `@example.com` emails and clearly invalid `+91 90000 0xxxx` phones.
- Never commit secrets, `.env`, `_reference/` or personal data. Run `git status` and check what is staged
  before every commit. The repo is **public**; keep commit messages professional.
- End of each phase: run tests, start the app and fix errors, update **Progress** below, commit, push, tell
  the user exactly how to check it on Windows, then wait for "continue".
- Pin dependency versions. If unsure of a library's current API, read the installed version's docs/source.
- LLM text is generated only from computed numbers; code (not the LLM) decides eligibility and guardrails.
- Nothing is sent to a dealer without human approval. Demo mode is the default.

## Progress
- [x] Phase 0 — `.gitignore` first commit, reference notes, CLAUDE.md, `.env.example`, phase plan
- [x] Phase 1 — repo skeleton, run scripts, data generator + data README, data-shape tests
- [ ] Phase 2 — Agent 1 (Sales Intelligence) + evaluation script
- [ ] Phase 3 — Agent 2 (Engagement): eligibility, guardrails, `interrupt()` approval (API + pytest)
- [ ] Phase 4 — Agent 3 (Escalation) + case tracking + per-manager Excel/PDF reports
- [ ] Phase 5 — Measurement: 60-day simulation, matched control, difference-in-differences, KPIs
- [ ] Phase 6 — Frontend (all 7 pages) + SSE live graph
- [ ] Phase 7 — Real sending (SMTP, WhatsApp Cloud API) behind `.env` flags, clear errors
- [ ] Phase 8 — README, Mermaid diagram, eval table, Dockerfile, Vercel + HF Spaces deploy, resume bullets

### Notes for the next session
- Data window 2024-10-01 → 2026-09-30; default as-of 2026-09-30 (end of monsoon: seasonal-dip trap is live).
- `data/sales_sim.py` is the reusable sales engine (Phase 5 forward simulation should call `simulate_orders`
  with `DealerProfile.from_json` from `hidden_dealer_profiles` and an `extra_mult` uplift array).
- Hidden tables (`hidden_ground_truth`, `hidden_dealer_profiles`) are for eval/simulation only — agents must not query them.
- `.env` lives in the repo root; settings in `backend/app/config.py`. DB: `backend/var/salesrevive.db`.
- Tests use a temp SQLite DB (see `backend/tests/conftest.py`); the full suite takes ~25 s.
- Packages are pinned to versions that support BOTH Python 3.11 and 3.12 (numpy held at 2.4.6).
- Development happens on `main` of `NiKeT972/salesrevive` (the user asked for this).
- Groq defaults chosen Dec 2026 from Groq's production model list: main `openai/gpt-oss-120b`,
  fast `llama-3.1-8b-instant`. Re-check https://console.groq.com/docs/models if a call fails.
