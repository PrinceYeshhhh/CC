# Dev Tools & Scripts

This directory contains development-only utilities. **Not used at runtime and not included in production Docker images.**

- **performance/** – K6 load/stress test configs and scripts
- **scripts/** – Test runners, coverage analysis, fix/seed scripts
- Root-level `.py` – Ad-hoc test/audit scripts (e.g. `performance_test.py`, `security_audit.py`)

For production deployment, use only `backend/`, `frontend/`, and root config as documented in `docs/`.
