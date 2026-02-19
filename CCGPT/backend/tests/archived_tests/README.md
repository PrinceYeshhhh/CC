# Archived tests

These tests were moved here to match product stage. The active test suite keeps only:

- Auth tests
- File upload / documents tests
- RAG retrieval test
- Billing test
- One integration test suite

**Archived categories:**
- Websocket stress / reliability tests
- Migration chain simulations
- CI simulation tests (e.g. run_cloud_tests)
- Performance benchmarking / load / stress tests
- Enterprise-scale and comprehensive test suites (whitebox, blackbox, system)
- Additional integration and unit tests beyond the minimal set above

To run archived tests, use from repo root:
`pytest tests/archived_tests/ [options]`
