# Active test suite

Tests are trimmed to match product stage. This directory contains only:

- **Auth tests** — `unit/test_auth.py`, `unit/test_auth_endpoints_core.py`, `unit/test_auth_security.py`, `unit/test_auth_comprehensive.py`
- **File upload / documents tests** — `test_file_processing.py`, `unit/test_documents_endpoints_core.py`
- **RAG retrieval test** — `integration/test_rag_query_integration.py`
- **Billing test** — `unit/test_billing_webhook_signature.py`
- **One integration test suite** — `test_integration.py`

All other tests (websocket stress, migration simulations, CI simulations, performance/load/stress, comprehensive suites) are in **`archived_tests/`**.

Run active tests:
```bash
pytest tests/ -v --ignore=tests/archived_tests
```
