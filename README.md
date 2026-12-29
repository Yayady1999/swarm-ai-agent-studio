# SWARM — AI Agent Orchestration Studio

> **An extensible multi-provider AI agent orchestration platform.** Create specialized agents, connect AI models and MCP tool plugins, and orchestrate collaborative autonomous workflows in real time.

Describe **WHAT** you want accomplished — **SWARM** determines **HOW** to accomplish it.

---

## Architecture Overview

```mermaid
flowchart LR
  UI["Next.js 15 Studio UI\n(Tailwind + Recharts + React Flow)"] -->|"REST + WebSockets"| API["FastAPI Backend\n(Auth, Vault, Rate Limit)"]
  API --> ORCH["Swarm Orchestration Engine\n(Solo / Parallel / Collab / Debate / Hierarchical)"]
  ORCH --> ROUTER["Intelligent Model Router\n& Fallback Chain"]
  ROUTER --> G["Google Gemini"]
  ROUTER --> O["OpenAI"]
  ROUTER --> A["Anthropic Claude"]
  ROUTER --> R["OpenRouter"]
  ROUTER --> L["Ollama (Local)"]
  ORCH --> MCP["MCP Plugin Layer\n(18 Connectors + Built-in Tools)"]
  ORCH --> MEM["Scoped Memory Bank\n(Project / Agent / Task)"]
  ORCH --> CRITIC["Critic & Disagreement Map"]
  API --> DB["SQLAlchemy Async\n(SQLite dev / PostgreSQL + pgvector prod)"]
```

---

## Core Capabilities

| Capability | Highlights |
| --- | --- |
| **Multi-Provider AI Vault** | Native REST adapters for **Google Gemini**, **OpenAI**, **Anthropic Claude**, **OpenRouter**, and **Ollama (local)**. Fernet encryption at rest, masked fingerprints, live health checks, dynamic model discovery, fallback priorities, and explicit `Configured` vs `Verified` status. |
| **MCP-First Plugin Ecosystem** | 18 catalog plugins across Research, Data & Analytics, Development, Productivity, and Communication plus custom MCP JSON-RPC server registration. Built-in working tools (Website Extraction with SSRF guard, Web Search, Document Reader, PDF Analysis, CSV Profiler) execute out of the box. External SaaS connectors transparently state credential/OAuth requirements — never faking execution. |
| **Agent Studio & Marketplace** | Full custom agent builder (provider, model, system prompt, capabilities, reasoning level, temperature, token/budget caps, timeout, memory scope, output format) plus **10 prebuilt specialist templates**. |
| **5 Orchestration Modes + Auto** | **Solo**, **Parallel**, **Collaborative**, **Debate** (with Judge verdict), and **Hierarchical** (manager delegation). Async state machine with retries, exponential backoff, cancellation, budget caps, deadlines, and real-time WebSocket event streaming. |
| **SWARM Intelligence** | **Model Arena** (side-by-side comparison + voting + Judge agent), **Confidence & Disagreement Map** (critic-audited, never treating self-reported confidence as verified accuracy), **Intelligent Model Router**, **Scoped Memory Bank**, **Human-in-the-Loop Approvals**, and **Execution Replay**. |
| **Interactive Workflow Builder** | Drag-and-connect **React Flow** DAG canvas supporting Input, Agent, Condition, Approval Gate, and Output nodes with save & live execution. |
| **Security & Reliability** | Fernet-encrypted credentials (never sent to frontend), bcrypt + JWT auth, strict user/project isolation, SSRF protection, prompt-injection delimiter isolation, consequential-tool HITL gating, sliding-window rate limiting, and audit logs. |

---

## Quick Start (Local Development)

### 1. Backend (FastAPI)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs available at `http://localhost:8000/docs`. Default local dev uses SQLite (`./data/swarm.db`) with zero external setup.

### 2. Frontend (Next.js 15)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### 3. First 60 Seconds

1. Register an account — SWARM automatically seeds 3 starter agents (*Research Analyst*, *Fact Checker*, *Content Writer*), zero-auth built-in research tools, and a starter multi-agent workflow.
2. Go to **Settings → AI Provider Vault**, paste your **Google Gemini** API key (or OpenAI / Anthropic / OpenRouter / Ollama URL), click **Save Configuration**, then **Verify & Discover Models**.
3. Open **Task Command Center**, describe a complex task, pick an orchestration mode (or leave on **Auto Swarm**), and watch agents execute and stream telemetry in real time.

---

## Production Stack (Docker Compose)

```bash
cp .env.example .env
# Populate SWARM_SECRET_KEY and SWARM_ENCRYPTION_KEY in .env
docker compose up --build -d
```

Includes `pgvector/pgvector:pg16`, `redis:7-alpine`, FastAPI backend (non-root container), and Next.js standalone frontend.

---

## Environment Variables

See [`.env.example`](.env.example) for the complete reference. Key variables:

- `SWARM_SECRET_KEY` — JWT signing secret
- `SWARM_ENCRYPTION_KEY` — Key derivation secret for Fernet API-vault encryption
- `DATABASE_URL` — `sqlite+aiosqlite:///./data/swarm.db` (default) or `postgresql+asyncpg://...`
- `REDIS_URL` — Optional Redis Pub/Sub / queue URL for multi-replica deployments
- `CORS_ORIGINS` — Allowed frontend origins
- `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY` — Optional server-level defaults (users normally enter keys encrypted in the UI)
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` — Optional Google OAuth configuration

---

## Testing

```bash
cd backend
pytest -v
```

Frontend verification:

```bash
cd frontend
npx tsc --noEmit
npm run build
```

---

## Documentation

- [System Architecture](docs/architecture.md)
- [REST & WebSocket API Reference](docs/api.md)

## License

MIT License — see [LICENSE](LICENSE).
