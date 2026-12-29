# SWARM System Architecture

## Design Decisions

1. **Modular Monolith Backend (FastAPI + SQLAlchemy Async)**
   - Chosen for fast iteration, strong typing (Pydantic v2), native async concurrency (`asyncio.gather` for parallel swarms & Model Arena), and first-class WebSocket support.
   - Clean internal boundaries (`providers/`, `plugins/`, `orchestration/`, `api/`, `models/`) allow extracting workers (e.g., Celery/ARQ + Redis) independently when scaling horizontally.

2. **Database Portability (SQLite Dev → PostgreSQL + pgvector Prod)**
   - Uses SQLAlchemy 2.0 async ORM across all models so local onboarding requires zero database setup while Docker/production runs cleanly against `pgvector/pgvector:pg16`.
   - The `MemoryEntry` model stores portable JSON embeddings alongside text tokens; production deployments can swap TF-IDF cosine similarity ranking in `app/orchestration/memory_service.py` with pgvector HNSW `<=>` vector queries.

3. **Provider Adapter Registry (`app/providers/`)**
   - Every AI provider implements `BaseProviderAdapter` (`catalog_models`, `discover_models`, `health_check`, `complete`).
   - Adding a new provider requires only implementing the adapter and calling `provider_registry.register(...)` — zero changes to orchestration, API, or frontend code.
   - All native REST calls use `httpx.AsyncClient` with explicit timeouts, exponential-backoff retries on `429/5xx`, and ordered fallback across enabled providers.

4. **Security & Trust Boundaries**
   - **Credential Vault**: Fernet symmetric encryption derived via SHA-256 from `SWARM_ENCRYPTION_KEY`. Responses return only masked fingerprints (`AIza••••1234`), never plaintext secrets.
   - **Zero Arbitrary Shell Execution**: External plugins speak MCP JSON-RPC 2.0 over HTTP with SSRF validation (`validate_safe_public_url` blocks loopback, link-local, metadata, and private IP ranges).
   - **Prompt Injection Defense**: All external web/PDF/document content is wrapped in `<untrusted_data>` delimiters and scanned for injection heuristics before entering agent prompts.
   - **Human-in-the-Loop (HITL)**: Consequential tools (`send_`, `delete_`, `post_`, `publish_`, write-flagged tools) and Workflow Approval Gate nodes pause execution and create an `ApprovalRequest` record requiring explicit user approval or rejection.

5. **Truthfulness Guarantee**
   - Configured vs Verified provider states are strictly separated.
   - Unconfigured external plugins explicitly report `external_auth_required` / `configurable_api` / `webhook_ready` and throw clear runtime errors instead of returning mocked data.
   - Disagreement maps explicitly warn that self-reported model confidence is not verified accuracy.
