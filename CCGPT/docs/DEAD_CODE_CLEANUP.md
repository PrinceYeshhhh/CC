# Dead code cleanup (deep analysis)

Summary of unused code removed or documented.

---

## Fixes applied

### 1. Broken import fixed
- **`app/api/v1/endpoints/production_rag.py`** — `from app.core.deps import get_db` → `from app.core.database import get_db` (module `app.core.deps` does not exist; get_db lives in `app.core.database`).

### 2. Unused imports removed
- **`app/main.py`** — Removed unused `queue_manager` and `circuit_breaker_manager` imports from lifespan (they were imported but never used).
- **`app/utils/backup_init.py`** — Removed unused `business_logger` import; removed redundant inner `import asyncio`.

### 3. Dead service files removed
- **`app/services/document.py`** — Not imported anywhere in the app. Canonical document logic is in `app/services/document_service.py`. File moved to `enterprise_archive/legacy_services/document.py` and deleted from `app/services/`.
- **`app/services/embed.py`** — Not imported anywhere in the app. Canonical embed logic is in `app/services/embed_service.py`. File copied to `enterprise_archive/legacy_services/embed.py` and deleted from `app/services/`.

### 4. Enterprise archive updated
- **`enterprise_archive/README.md`** — Documented `legacy_services/` (document.py, embed.py).
- **`enterprise_archive/legacy_services/README.md`** — New; explains that these services are unused and points to canonical modules.

---

## Unused but left in place (no removal)

- **`app/core/load_balancer.py`** — Not imported anywhere. Left in place; can be moved to `enterprise_archive` later if desired.
- **`app/middleware/performance_middleware.py`** — Not imported in `main.py` (performance middleware is disabled). Left in place; depends on `performance_service` and `cache_service`.
- **`app/api/v1/endpoints/production_rag.py`** — Not mounted in `api.py`; RAG is served by `app/api/api_v1/endpoints/rag_query.py` at `/rag`. File kept for reference; import fixed so it at least loads.

---

## Verification

After cleanup:
- `from app.api.api_v1.api import api_router` and key endpoint/module imports succeed.
- `DocumentService` and `EmbedService` are imported from `document_service` and `embed_service` only.

Run: `python -c "from app.api.api_v1.api import api_router; from app.services.document_service import DocumentService; from app.services.embed_service import EmbedService; print('OK')"` (with `TESTING=true` and required env set).
