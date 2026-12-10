# SalesRevive

> Multi-agent (LangGraph) dealer sales recovery for **Aqualine Industries**, a *fictional* building-products
> manufacturer. All data is synthetic. **Work in progress.**

## Run it (no API keys needed)

| Windows | macOS / Linux |
|---|---|
| double-click **`run.bat`** | `./run.sh` |

Needs Python 3.11 or 3.12. The first run creates a virtual environment, installs pinned packages,
copies `.env.example` to `.env` (demo mode), builds the synthetic database and opens http://localhost:8000.

## Dealer recovery demo

Start the app with the run script and open the [dealer dashboard](http://localhost:8000/).
Use **Overview** to run analysis or inspect a dealer by ID. Open a recovery case to review the
outreach draft, then use **Cases** and **Simulated outbox** to track follow-up and queued messages.

To try the same workflow directly, open the [interactive API docs](http://localhost:8000/docs),
expand **dealer recovery**, and use **Try it out**. The default snapshot is September 30, 2026 (seed 42).

1. Run `GET /api/recovery/detections` to see flagged dealers ranked by priority (annualised revenue at risk ×
   recovery likelihood, with each factor shown). Add `include_watchlist=true` for weaker declines.
   `D0027` is down 63.7% against its matched window, a shortfall of ₹4,804,514. Use the `dealer_id`
   filter for `D0171` to see why the monsoon dip does not qualify for a recovery case.
2. Post `{"dealer_id":"D0247"}` to `/api/recovery/cases`. Copy the case ID and `review.revision`.
   The case starts with `RSM-N` and contains a single email draft. The case's simulated outbox is empty.
3. Post `{"decision":"approve","revision":"<copied revision>","reviewer":"Demo reviewer"}` to
   `/api/recovery/cases/{case_id}/review`. Inspect `/api/recovery/outbox` with the case ID.
   Retrying the same approval leaves one captured email.
4. Post `{"on":"2026-10-15","reviewer":"Demo reviewer"}` to `/api/recovery/cases/{case_id}/followup`.
   The unresolved case moves to `NH01`. To record recovery, use `"outcome":"recovered"` and describe
   the evidence in `note`. Follow-up uses the demo date and reviewer input after the seed window.

The API reports current, prior-year and prorated target figures for month, quarter and year to date.
Detection uses an inclusive 90-day window and the same calendar dates last year. Unavailable history
is shown as null. Cause labels are hypotheses based on observed sales, ordering and payment signals.
Cases and outbox entries persist in the configured database. Reviewer names represent demo users.
All captured email and WhatsApp messages stay in the simulated outbox.

## Deploy on Vercel

Import the repository at its root using the FastAPI framework preset. Connect a Vercel Marketplace
Postgres database to the deployment environment, with its connection string in `DATABASE_URL`
or `POSTGRES_URL`. Use a dedicated database for the synthetic demo. The app creates its tables
and seeds them on the first startup, and stores subsequent cases and outbox entries there.

Open `/` on the deployment for the dashboard, `/docs` for the API reference, `/api/health` for the health check and
`/api/summary` to confirm that the seed loaded. Keep `APP_MODE=demo` for hosted outreach.

## Tests

```bash
cd backend
.venv/bin/python -m pytest -q        # Windows: .venv\Scripts\python -m pytest -q
```

See `data/README.md` for how the synthetic dataset is built.
