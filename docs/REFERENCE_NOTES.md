# Reference notes

These notes summarise the private reference material that shaped SalesRevive. The material itself is
not in this repository (it is git-ignored). Everything below is written from scratch; no text or code
was copied, and no real company, person or dataset is named.

## 1. The business proposal (requirements source)

**What it describes.** An enterprise proposal for a three-agent system that watches dealer sales, contacts
dealers whose ordering is slipping, and pushes unresolved cases up the sales management chain. It
assumes a large enterprise stack (cloud data lake, ERP feeds, a hosted GPT service, corporate mail and a
paid WhatsApp gateway, a BI tool).

**Ideas SalesRevive reuses.**
- Three cooperating agents in one orchestrated graph: detect → engage → escalate.
- Comparing dealer performance against both history and target, at month, quarter and year level.
- Ranking at-risk dealers by revenue impact rather than by percentage drop alone.
- Approved-offer catalogue and approved message templates; sensitive outreach needs a manager's sign-off,
  with the workflow pausing and resuming around that approval.
- An escalation matrix with configurable thresholds (10–20 %, 20–30 %, >30 %, high-value inactive,
  no recovery after a time limit → next level up).
- Success metrics: recovered revenue, reactivation rate, offer conversion, response rate, escalation
  closure time — and, crucially, comparing contacted dealers with a matched control group.

**What SalesRevive does better / differently.**
- Runs entirely on free tools and a laptop: SQLite (or a free Postgres), Groq's free tier for the LLM,
  and a template fallback so the whole app works with **no API keys at all**.
- Uses a fully synthetic, reproducible dataset with **hidden ground truth**, so detection and
  root-cause quality can actually be measured (precision/recall, false alarms on seasonal dips).
- Seasonality-aware detection: a dealer is compared against its own seasonal baseline, so a normal
  monsoon dip is not raised as a crisis.
- The control-group comparison is implemented, not just recommended: a 60-day forward simulation and a
  difference-in-differences estimate of incremental revenue, explained in plain words on the dashboard.
- Deterministic code (not the LLM) decides offer eligibility; guardrails check every rupee amount and
  percentage in a draft against the input data before a human ever sees it.

## 2. The project list (item: "AI agents for sales degrowth")

**What it adds.** Comparing the latest period with the previous one, ranking declines by rupee impact,
testing each decline against a **root-cause taxonomy**, naming the specific product or account behind it,
and sending each manager a personalised report with actions.

**How SalesRevive uses it.** Agent 1 runs a rule-based root-cause classifier (competitor switch in one
category, credit/payment issue, lost key SKU, slow decline, gone inactive, seasonal dip) before the LLM
writes a short explanation constrained to the computed numbers. Agent 3 produces one report per manager
covering only that manager's dealers (Excel + PDF + email summary).

## 3. The FlyCast app (engineering patterns only)

**What it is.** Someone else's LangGraph + FastAPI + React tool that searches travel options, builds
reports, drafts an email and a WhatsApp message, pauses for the user to approve, then sends.

**Patterns worth learning (re-implemented, not copied).**
- *Graph with progress events:* each node is wrapped so it reports running / done / error and timing
  through LangGraph's custom stream; a run registry fans those events out to SSE subscribers and keeps
  them for late joiners.
- *Human-in-the-loop:* a review node calls `interrupt()` with the drafts; the API resumes the thread
  with `Command(resume=decision)`; a conditional edge skips sending when nothing was approved.
- *Live graph view:* the frontend fetches the graph's node metadata and colours React Flow nodes from
  the event stream.
- *Demo / test mode for sending:* if SMTP points at a local stand-in server, mail is captured, not
  delivered, and the UI says so; same idea for WhatsApp with a fake Cloud API endpoint. Error messages
  from the real APIs are translated into plain advice.
- *Local stand-ins:* an `aiosmtpd` mailbox and a tiny HTTP server that imitates the messaging API, used
  by tests.
- *Exports:* Excel via openpyxl and PDF via reportlab.
- *One-click start:* `run.bat` / `run.sh` create a venv once, install, copy `.env.example`, build the UI
  if needed, start uvicorn and open the browser.

**Where SalesRevive improves on those patterns.**
- **Durable checkpoints:** FlyCast keeps graph state in memory, so a server restart loses a run waiting
  for approval. SalesRevive uses LangGraph's SQLite checkpointer and stores runs/cases in the database,
  so a pending approval survives restarts.
- **Per-item approval:** many drafts per run, each with edit / approve / reject, plus "approve all".
- **Guardrails before review**, recorded per draft and shown in the UI.
- **Pinned dependencies** (exact versions) instead of open ranges, for reproducible installs.
- **Observability:** LLM call count, tokens and latency recorded per run; optional LangSmith tracing.
- **Deployable:** Dockerfile for a free Hugging Face Space plus a Vercel frontend, with CORS locked down.
