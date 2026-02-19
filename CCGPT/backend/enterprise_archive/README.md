# Enterprise archive

Temporarily disabled / archived modules until needed for post-MVP:

- **disaster_recovery** — disaster recovery API and service
- **ab_testing** — A/B testing module
- **performance** — advanced performance dashboard, metrics, admin performance API
- **tracing** — multi-layer performance tracking (tracing_service)
- **performance_middleware** — request-level performance tracking middleware
- **legacy_services/** — unused duplicate services: `document.py`, `embed.py` (canonical: `app.services.document_service`, `app.services.embed_service`)

Core product keeps only: Auth, File upload, RAG, Chat, Billing, Basic analytics.

To re-enable: move relevant code back into `app/` and re-register routes in `app/api.api_v1.api`.
