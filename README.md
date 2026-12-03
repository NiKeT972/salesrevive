# SalesRevive

> Multi-agent (LangGraph) dealer sales recovery for **Aqualine Industries**, a *fictional* building-products
> manufacturer. All data is synthetic. **Work in progress** — see the Progress list in `CLAUDE.md`.

## Run it (no API keys needed)

| Windows | macOS / Linux |
|---|---|
| double-click **`run.bat`** | `./run.sh` |

Needs Python 3.11 or 3.12. The first run creates a virtual environment, installs pinned packages,
copies `.env.example` to `.env` (demo mode), builds the synthetic database and opens http://localhost:8000.

## Tests

```bash
cd backend
.venv/bin/python -m pytest -q        # Windows: .venv\Scripts\python -m pytest -q
```

See `data/README.md` for how the synthetic dataset is built.
