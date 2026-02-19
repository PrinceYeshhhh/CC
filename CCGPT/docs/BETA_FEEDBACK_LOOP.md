# Beta Feedback Loop Plan

Weekly process to improve from real usage without feature creep. Fix real pain only.

## Weekly cycle

1. **Review error logs**  
   - `GET /api/v1/admin/errors`  
   - Identify recurring error types and routes.  
   - Fix root causes (config, validation, dependencies), not symptoms.

2. **Review failed chat logs**  
   - `GET /api/v1/admin/metrics` → `chat_failed`, `chat_failed_pct`.  
   - Check application logs for "RAG query failed" or "chat_failed".  
   - Fix: rate limits, token budget, Gemini errors, timeouts.

3. **Review empty retrieval logs**  
   - Metrics: `retrieval_empty_count`, `retrieval_empty_pct`.  
   - Logs: `chat_quality` with `retrieval_empty=True`.  
   - Fix: indexing delays, chunking, query embedding, or document coverage.

4. **Review user feedback**  
   - `GET /api/v1/admin/feedback`  
   - Categories: something_broke, response_wrong, ui_confusing, other.  
   - Prioritize "something broke" and "response wrong"; then UI.

5. **Identify top 3 recurring issues**  
   - From the above, pick the three issues that appear most often or have highest impact.  
   - Document them (one line each) in a weekly log or ticket.

6. **Fix only those**  
   - Implement fixes for the top 3 only.  
   - No feature creep. No "nice to have" scope expansion.  
   - Deploy and re-observe in the next week.

## Signals to watch

| Signal              | Where to look                          | Action if bad              |
|---------------------|----------------------------------------|----------------------------|
| Failed chat %       | Admin metrics, logs                    | Fix RAG/Gemini/rate limits|
| Avg response time   | Admin metrics                          | Optimize retrieval or LLM  |
| Empty retrieval %   | Admin metrics, chat_quality logs       | Fix indexing/query flow   |
| Gemini failures     | Admin metrics, error logs             | Fix API key, model, limits|
| File upload failure | Admin metrics, error logs             | Fix validation/storage    |
| User feedback       | Admin feedback list                   | Prioritize and fix top 3   |

## Rules

- Do not add new features during the loop; only fixes and small improvements that address the top 3.
- Do not refactor architecture; only changes that directly reduce errors, latency, or empty retrieval.
- Keep instrumentation as-is; use it to decide what to fix next.
