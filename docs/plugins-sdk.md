# SWARM Plugin & MCP SDK Guide

SWARM prefers the **Model Context Protocol (MCP)** over HTTP/JSON-RPC 2.0 for third-party tool extensions so that agents never execute arbitrary shell commands on the host.

## Implementing an MCP Server for SWARM

Your server must expose a single HTTPS JSON-RPC 2.0 endpoint supporting three methods:

### 1. `initialize`
```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize",
  "params": {
    "protocolVersion": "2024-11-05",
    "capabilities": { "tools": {} },
    "clientInfo": { "name": "swarm-ai-agent-studio", "version": "1.0.0" }
  }
}
```

### 2. `tools/list`
Returns the list of tools SWARM will register in your workspace:
```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "tools": [
      {
        "name": "search_crm",
        "description": "Search customer records by keyword.",
        "parameters": { "query": "string" }
      }
    ]
  }
}
```

### 3. `tools/call`
Executes a single tool call:
```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "search_crm",
    "arguments": { "query": "enterprise" }
  }
}
```

## Security Requirements

- Serve over **HTTPS** on a public host (SSRF protection blocks loopback, RFC-1918 private, and link-local addresses).
- Tools whose names begin with or contain consequential verbs (`send_`, `delete_`, `remove_`, `publish_`, `post_`, `write_`, `update_`, `merge_`, `drop_`, `modify_`) are automatically paused for **Human-in-the-Loop approval** inside SWARM.
- Returned text is sanitized and wrapped inside `<untrusted_data>` delimiters before entering agent context windows to mitigate prompt injection.

## Registering Your Plugin

1. Open **Plugins & Integrations → Register Custom MCP Server**.
2. Enter a slug ID, display name, HTTPS endpoint URL, and optional bearer token (stored encrypted at rest).
3. Click **Connect & Discover Tools**. SWARM runs `initialize` and `tools/list` and makes discovered tools assignable inside **Agent Studio**.
