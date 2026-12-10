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

## Folder layout (current)
```
salesrevive/
├─ backend/
│  ├─ app/
│  │  ├─ main.py                 FastAPI app, serves frontend/ and the API
│  │  ├─ config.py               settings from .env (DATABASE_URL / POSTGRES_URL, VERCEL)
│  │  ├─ db/                     SQLAlchemy models (incl. recovery cases + outbox), seeding
│  │  ├─ recovery_detection.py   Agent 1: seasonal comparison, noise-aware flags, signals, priority
│  │  ├─ recovery_engagement.py  Agent 2: offer eligibility (code), draft text (templates for now)
│  │  ├─ recovery_workflow.py    LangGraph graph (detect → engage → route), review, follow-up, escalation
│  │  └─ routes/                 data.py (read-only data), recovery.py (/api/recovery/*)
│  ├─ tests/                     pytest (temp SQLite DB; ~30 s)
│  └─ requirements.txt           pinned; includes ../requirements.txt
├─ requirements.txt              runtime subset used by the Vercel Function
├─ app.py + vercel.json          Vercel entry point (FastAPI preset, Postgres required there)
├─ data/                         generate.py, sales_sim.py, catalog.py, response_model.py + README.md
├─ eval/run_eval.py              evaluation vs hidden ground truth → eval/results.md
├─ frontend/                     plain HTML/JS dashboard (to be replaced by React in Fix 5)
├─ docs/                         REFERENCE_NOTES.md
└─ run.bat / run.sh              one-command start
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
| Dashboard | served by the backend at http://localhost:8000/ (no build step yet) | same |
| Evaluation | `backend\.venv\Scripts\python eval\run_eval.py` | `backend/.venv/bin/python eval/run_eval.py` |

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
Phases 0–1 were built here; a Codex session then built a first version of Agents 1–3, the case workflow,
simulated outbox and a plain dashboard (branch `feature/dealer-recovery-workflow`, PR #1). Remaining work
is tracked as fixes against the original spec, done one at a time on that branch:

- [x] Phase 0 — `.gitignore` first commit, reference notes, CLAUDE.md, `.env.example`, phase plan
- [x] Phase 1 — repo skeleton, run scripts, data generator + data README, data-shape tests
- [x] Codex pass — detection, eligibility, cases, review, follow-up/escalation, outbox, dashboard, Vercel config
- [x] Fix 1 — restore CLAUDE.md; noise-aware detection + watchlist (precision 57%→93%); explainable priority
      score; `eval/run_eval.py` with baselines; detection-quality tests
- [ ] Fix 2 — Groq LLM explanations/drafts with template fallback; guardrails (₹/% figures, offer validity,
      contacts); true LangGraph `interrupt()` approval with a durable checkpointer; per-draft edit/approve all
- [ ] Fix 3 — `config/escalation.yaml` drives routing; per-manager Excel + PDF reports + email summary
- [ ] Fix 4 — Measurement: 60-day forward simulation (`data/sales_sim.py` + `response_model.py`), matched
      control group, difference-in-differences, KPIs
- [ ] Fix 5 — React + Vite + Tailwind frontend (7 pages), Recharts, React Flow live graph over SSE
- [ ] Fix 6 — real sending (SMTP, WhatsApp Cloud API) behind `.env` flags, clear errors
- [ ] Fix 7 — README (screenshots, Mermaid, eval table, limitations), deployment, resume bullets

### Notes for the next session
- Work on branch `feature/dealer-recovery-workflow` (PR #1 is open, not merged). Only one tool (Claude or Codex)
  should push to it at a time.
- `main` history was rewritten by the user after Phase 1 (same content, new hashes).
- Data window 2024-10-01 → 2026-09-30; default as-of 2026-09-30 (end of monsoon: seasonal-dip trap is live).
- Detection thresholds live at the top of `recovery_detection.py` (MIN_DECLINE_PCT, NOISE_MULTIPLE,
  MIN_SIGNALS, CAUSE_LIKELIHOOD). Noise = robust spread of all dealers' 90-day YoY change, computed at run time.
- Hidden tables (`hidden_ground_truth`, `hidden_dealer_profiles`) are for eval/simulation only — agents must not query them.
- `data/sales_sim.py` is the reusable sales engine for the Fix 4 simulation.
- Packages are pinned to versions that support BOTH Python 3.11 and 3.12 (numpy held at 2.4.6).
- Groq defaults: main `openai/gpt-oss-120b`, fast `llama-3.1-8b-instant` (check console.groq.com/docs/models).
- Hosting: Codex set up Vercel (+ Postgres) for the backend; the original spec said Hugging Face Spaces.
  Decide in Fix 7.
