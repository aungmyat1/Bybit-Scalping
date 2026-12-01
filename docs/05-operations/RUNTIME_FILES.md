# Runtime files

Every file the system or its scripts create outside `src/`, `tests/` and `docs/`.
None of them is committed except where stated. Never commit `.env`.

| File | Written by | Purpose | Tracked in git |
|---|---|---|---|
| `.env` | owner | API key and one signing credential, `BYBIT_ENV`. Never printed. | no (ignored) |
| `.env.example` | repo | Template with no secrets | yes |
| `.env.bak-*` | owner/editor | Old copies of `.env`; delete once not needed | no (ignored) |
| `trades.db` | `journal.py`, `session.py`, `scan.py`, `alert.py` | The journal: trades, sessions, decisions, alerts. Mutable SQLite. See [JOURNAL_SCHEMA.md](../07-reference/JOURNAL_SCHEMA.md) | no (`*.db`) |
| `.preflight-pass` | `preflight.py` | Proof that preflight passed for this session; path overridable with `BYBIT_PREFLIGHT_PASS_PATH` | no |
| `HALT` | owner | Presence stops all submission (kill switch) | no |
| `var/readiness.db` | `scripts/readiness.py` | Replay-harness journal for the R1 integration check | no |
| `var/drill_live.db` (and `-journal`) | `scripts/process_kill_drill_live.py` | Journal used by the live kill drill. A `-journal` file left behind means the drill stopped mid-write; inspect before deleting | no |
| `live-verification.jsonl` | a read-only verification run (no script in this repo writes it) | Read by `scripts/update_status.py` for the last-verification date | no |
| `data/*.csv`, `data/*_manifest.json` | `scripts/fetch_bars.py`, `fetch_funding.py` | Bars and funding history | see `.gitignore` |
| `specs/*.json`, `specs/*.sha256` | owner/Planner | Frozen strategy specs | yes |
| `docs/evidence/trials.jsonl` | `ledger.py` | The trial ledger the Deflated Sharpe deflates against | yes (deliberately) |
| `docs/evidence/lifecycle-evidence.jsonl`, `live-kill-evidence.jsonl` | lifecycle and kill-drill scripts | Scenario evidence read by `tests/test_lifecycle.py` | no (`*.jsonl`) |

Generated documents and their generators are listed in [docs/evidence/README.md](../evidence/README.md).
