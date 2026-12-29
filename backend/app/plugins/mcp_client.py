from __future__ import annotations

from typing import Any, Dict, List

import httpx


class MCPClient:
    """Model Context Protocol (MCP) JSON-RPC 2.0 over HTTP client.

    Designed for safe external tool servers without allowing arbitrary local shell execution.
    """

    def __init__(self, endpoint: str, bearer_token: str = "", timeout: float = 20.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.bearer_token = bearer_token
        self.timeout = timeout

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        return headers

    async def rpc(self, method: str, params: Dict[str, Any] | None = None, req_id: int = 1) -> Dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(self.endpoint, headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        if "error" in data:
            raise RuntimeError(f"MCP error {data['error'].get('code')}: {data['error'].get('message')}")
        return data.get("result", {})

    async def initialize(self) -> Dict[str, Any]:
        return await self.rpc(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "clientInfo": {"name": "swarm-ai-agent-studio", "version": "1.0.0"},
            },
        )

    async def list_tools(self) -> List[Dict[str, Any]]:
        result = await self.rpc("tools/list")
        return result.get("tools", [])

    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        return await self.rpc("tools/call", {"name": name, "arguments": arguments})
