# Baseline before the re-entry and data-platform work (T103)

Recorded 2026-12-18 on commit `45d3d60` (branch `claude/brave-bell-dcrxf9`, documentation-only changes on top of `a117881`).
Environment: Linux container, Python 3.13.18 in a fresh virtual environment installed from `backend/requirements-dev.lock`
with `--require-hashes` (the lock was compiled for Python 3.12; it installed cleanly on 3.13), Node 22.23.5, npm 10.9.9,
`npm ci` from `frontend/package-lock.json`. No Docker, PostgreSQL or Redis was used: the backend tests run against the
repository's own test fixtures (fakeredis, test database settings in `conftest.py`).

| Check | Command | Result |
|-------|---------|--------|
| Backend tests | `python -m pytest -q -W ignore` (in `backend/`) | exit 0; 653 passed, 36 skipped, 0 failed (counts taken from the progress dots; the summary line was suppressed by `-q`), about 2 min 46 s |
| Backend coverage | `python -m pytest --cov=app --cov-report=term -q` | 88.49% total; required minimum 70% reached |
| Frontend lint | `npm run lint` | passed (`--max-warnings=0`) |
| Frontend types | `npm run typecheck` | passed |
| Frontend build | `npm run build` | passed |
| Frontend node tests | `test:auth-pages`, `test:frontend-flows`, `test:consent`, `test:tracker` | 7, 9, 7 and 13 passed; 0 failed |

## Not run

- `npm run test:selenium` (needs a browser and a running stack) and the Docker Compose stack.
- Semgrep, Bandit, Gitleaks and Trivy (CI only).
- The 36 skipped backend tests were not inspected in this pass; their reasons are not recorded here.

## Lowest-coverage modules (context for later work)

`app/services/email.py` 24%, `app/workers/backup_risk.py` 0%, `app/workers/resume_parser.py` 0%, `app/workers/tasks.py` 59%,
`app/services/two_factor.py` 62%, `app/services/resumes.py` 71%.

## Reproduce

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install --require-hashes -r backend/requirements-dev.lock
cd backend && python -m pytest -q -W ignore
cd ../frontend && npm ci && npm run lint && npm run typecheck && npm run build
```
