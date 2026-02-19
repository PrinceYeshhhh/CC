# Beta Success Criteria

Before moving from controlled beta to public launch, the system must meet the following.

## Success criteria (all must be met)

- **&lt;3% failed chat responses**  
  Ratio of failed chat responses to total chat requests over the beta period stays below 3%.  
  Monitor via: `/api/v1/admin/metrics` → `chat_failed_pct`, and `chat_failed` vs `chat_requests`.

- **Average response time &lt; 2.5 seconds**  
  Mean time from RAG request to response (including retrieval + LLM) is under 2.5s.  
  Monitor via: `/api/v1/admin/metrics` → `average_chat_response_time_ms` (target &lt; 2500 ms).

- **No system crashes**  
  No unhandled process crashes, worker exits, or OOM during beta.  
  Check: app and worker logs, process restarts.

- **No database lock issues**  
  No sustained lock timeouts or deadlocks observed in DB logs or admin health.  
  Check: DB metrics, connection pool stats, slow query log.

- **No token explosion**  
  No single request or user consuming an abnormal volume of tokens (e.g. runaway context).  
  Monitor: chat quality logs (`tokens_used`), token budget usage, and any cost alerts.

## How to verify

1. Run the beta simulation:  
   `python scripts/beta_simulation.py --base-url <BACKEND_URL>`
2. Review admin dashboard:  
   `GET /api/v1/admin/metrics` (as superuser).
3. Review errors:  
   `GET /api/v1/admin/errors`.
4. Check chat quality and empty retrieval:  
   Logs with `chat_quality`, `retrieval_empty`, and `chat_failed_pct` in metrics.

If all criteria are met → proceed to public launch. If not → fix the top recurring issues (see BETA_FEEDBACK_LOOP.md) and re-run beta.
