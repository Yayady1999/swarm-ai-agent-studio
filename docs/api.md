# SWARM API Reference

Interactive OpenAPI documentation is served automatically at `/docs` (Swagger UI) and `/redoc`.

## Authentication
- `GET /api/auth/config` — Check Google OAuth configuration status
- `POST /api/auth/register` — Register user & bootstrap starter swarm workspace
- `POST /api/auth/login` — Authenticate and receive JWT bearer token
- `GET /api/auth/me` — Current user profile and projects
- `POST /api/auth/projects` — Create isolated project workspace

## Multi-Provider Vault
- `GET /api/providers` — List providers, masked fingerprints, status, models
- `PUT /api/providers/{provider_id}` — Save encrypted API key, base URL, default model, priority
- `POST /api/providers/{provider_id}/verify` — Run live health check & model discovery
- `DELETE /api/providers/{provider_id}` — Remove stored credentials

## Plugins & MCP
- `GET /api/plugins` — List 18 catalog plugins + custom MCP servers
- `PUT /api/plugins/{plugin_id}` — Enable/disable and store encrypted plugin credentials
- `POST /api/plugins/custom-mcp` — Register external MCP JSON-RPC HTTP server & discover tools
- `POST /api/plugins/{plugin_id}/execute` — Execute tool (pauses for HITL approval on write actions)

## Agents & Marketplace
- `GET /api/agents/templates` — List 10 prebuilt specialist agent templates
- `POST /api/agents/templates/{template_id}/deploy` — Deploy template into user roster
- `GET /api/agents` | `POST /api/agents` | `PATCH /api/agents/{id}` | `DELETE /api/agents/{id}`

## Tasks & Orchestration
- `POST /api/tasks/upload` — Upload scoped attachment (`.pdf`, `.csv`, `.md`, `.txt`, `.json`, etc.)
- `POST /api/tasks` — Submit & schedule async multi-agent swarm task
- `GET /api/tasks` — List user's task runs
- `GET /api/tasks/{id}` — Full replay detail (subtasks, messages, events, confidence map)
- `POST /api/tasks/{id}/cancel` — Cancel active execution
- `POST /api/tasks/{id}/retry` — Clone and re-run task
- `GET /api/tasks/{id}/export?format=markdown|json` — Export deliverable & trace

## Workflows (DAG)
- `GET /api/workflows` | `POST /api/workflows` | `PUT /api/workflows/{id}` | `DELETE /api/workflows/{id}`
- `POST /api/workflows/{id}/run` — Execute React Flow DAG topologically
- `GET /api/workflows/{id}/runs` — Execution history

## Model Arena
- `GET /api/arena` | `POST /api/arena` | `GET /api/arena/{id}`
- `POST /api/arena/{id}/vote` — Mark winning response
- `POST /api/arena/{id}/judge` — Invoke Judge Agent for scoring & verdict

## Memory Bank, Approvals & Analytics
- `GET /api/memory?scope=&q=` | `POST /api/memory` | `DELETE /api/memory/{id}`
- `GET /api/approvals` | `POST /api/approvals/{id}/decide`
- `GET /api/analytics/overview` — KPIs, 14-day timeseries, provider/model breakdowns
- `GET /api/analytics/audit-logs` — Security & activity audit trail

## Real-Time WebSockets
- `WS /ws/tasks/{task_id}?token=<JWT>` — Live stream of events & messages for one task
- `WS /ws/events?token=<JWT>` — Global event stream for the authenticated user
