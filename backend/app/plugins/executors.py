from __future__ import annotations

import csv
import io
import json
import statistics
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import unquote

import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

from app.core.config import get_settings
from app.plugins.mcp_client import MCPClient
from app.plugins.sandbox import sanitize_untrusted_text, validate_safe_public_url


def _resolve_attachment(filename: str, allowed_dir: Path) -> Path:
    safe_name = Path(filename).name
    target = (allowed_dir / safe_name).resolve()
    if allowed_dir.resolve() not in target.parents or not target.exists():
        raise FileNotFoundError(f"Attachment '{safe_name}' was not found in your scoped uploads.")
    return target


async def execute_plugin_tool(
    plugin_id: str,
    tool_name: str,
    arguments: Dict[str, Any],
    config: Dict[str, str],
    mcp_endpoint: str = "",
    attachment_scope_dir: str = "",
) -> Dict[str, Any]:
    """Execute real built-in tools, configured REST/webhook APIs, or external MCP endpoints.

    Never returns fabricated mock data when credentials or endpoints are missing.
    """
    settings = get_settings()
    scope_dir = Path(attachment_scope_dir or settings.upload_dir)

    # ── Built-in: Website Extraction ─────────────────────────────────────────
    if plugin_id == "website_extract" and tool_name == "extract_webpage":
        url = validate_safe_public_url(str(arguments.get("url", "")))
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers={"User-Agent": "SWARM-Agent-Bot/1.0"}) as client:
            resp = await client.get(url)
            resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
            tag.decompose()
        title = soup.title.string.strip() if soup.title and soup.title.string else url
        text = "\n".join(line.strip() for line in soup.get_text("\n").splitlines() if line.strip())
        return {
            "ok": True,
            "source": url,
            "title": title,
            "content": sanitize_untrusted_text(text[:12000], source=url),
        }

    # ── Built-in: Web Search ─────────────────────────────────────────────────
    if plugin_id == "web_search" and tool_name == "search_web":
        query = str(arguments.get("query", "")).strip()
        max_results = min(int(arguments.get("max_results", 5)), 10)
        if not query:
            raise ValueError("Search query is required.")

        tavily_key = config.get("tavily_api_key") or settings.tavily_api_key
        if tavily_key:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    "https://api.tavily.com/search",
                    json={"api_key": tavily_key, "query": query, "max_results": max_results},
                )
                r.raise_for_status()
                items = [{"title": x.get("title"), "url": x.get("url"), "snippet": x.get("content", "")[:400]} for x in r.json().get("results", [])]
            return {"ok": True, "engine": "tavily", "results": items}

        serper_key = config.get("serper_api_key") or settings.serper_api_key
        if serper_key:
            async with httpx.AsyncClient(timeout=15.0) as client:
                r = await client.post(
                    "https://google.serper.dev/search",
                    headers={"X-API-KEY": serper_key},
                    json={"q": query, "num": max_results},
                )
                r.raise_for_status()
                items = [{"title": x.get("title"), "url": x.get("link"), "snippet": x.get("snippet", "")} for x in r.json().get("organic", [])[:max_results]]
            return {"ok": True, "engine": "serper", "results": items}

        # Honest fallback: DuckDuckGo Lite HTML search (may be rate-limited on some networks)
        async with httpx.AsyncClient(timeout=15.0, headers={"User-Agent": "Mozilla/5.0 SWARM/1.0"}) as client:
            r = await client.post("https://lite.duckduckgo.com/lite/", data={"q": query})
            r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        items: List[Dict[str, str]] = []
        for a in soup.select("a.result-link")[:max_results]:
            href = unquote(str(a.get("href", "")))
            items.append({"title": a.get_text(strip=True), "url": href, "snippet": ""})
        return {"ok": True, "engine": "duckduckgo_lite", "results": items, "note": "Configure Tavily or Serper API key for richer snippets."}

    # ── Built-in: Document Reader ────────────────────────────────────────────
    if plugin_id == "document_reader" and tool_name == "read_document":
        path = _resolve_attachment(str(arguments.get("filename", "")), scope_dir)
        raw = path.read_text(encoding="utf-8", errors="replace")
        return {
            "ok": True,
            "filename": path.name,
            "bytes": len(raw.encode("utf-8")),
            "content": sanitize_untrusted_text(raw[:16000], source=path.name),
        }

    # ── Built-in: PDF Analysis ───────────────────────────────────────────────
    if plugin_id == "pdf_analysis" and tool_name == "analyze_pdf":
        path = _resolve_attachment(str(arguments.get("filename", "")), scope_dir)
        max_pages = min(int(arguments.get("max_pages", 15)), 50)
        reader = PdfReader(str(path))
        pages = []
        for i, page in enumerate(reader.pages[:max_pages]):
            pages.append(f"--- Page {i + 1} ---\n{(page.extract_text() or '').strip()}")
        return {
            "ok": True,
            "filename": path.name,
            "total_pages": len(reader.pages),
            "extracted_pages": len(pages),
            "content": sanitize_untrusted_text("\n\n".join(pages)[:18000], source=path.name),
        }

    # ── Built-in: CSV Analyzer ───────────────────────────────────────────────
    if plugin_id == "csv_analyzer" and tool_name == "profile_csv":
        path = _resolve_attachment(str(arguments.get("filename", "")), scope_dir)
        text = path.read_text(encoding="utf-8", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
        fieldnames = reader.fieldnames or []
        profile: Dict[str, Any] = {}
        for col in fieldnames[:30]:
            values = [r.get(col, "").strip() for r in rows]
            non_empty = [v for v in values if v != ""]
            numeric = []
            for v in non_empty:
                try:
                    numeric.append(float(v.replace(",", "")))
                except ValueError:
                    pass
            col_info: Dict[str, Any] = {
                "non_null": len(non_empty),
                "nulls": len(values) - len(non_empty),
                "unique": len(set(non_empty)),
            }
            if len(numeric) >= max(1, len(non_empty) // 2) and numeric:
                col_info.update({
                    "type": "numeric",
                    "min": min(numeric),
                    "max": max(numeric),
                    "mean": round(statistics.fmean(numeric), 4),
                })
            else:
                col_info["type"] = "categorical/text"
            profile[col] = col_info
        return {
            "ok": True,
            "filename": path.name,
            "row_count": len(rows),
            "columns": profile,
            "sample_rows": rows[:5],
        }

    # ── Configurable REST: GitHub ────────────────────────────────────────────
    if plugin_id == "github":
        token = config.get("access_token", "")
        if not token:
            raise RuntimeError("GitHub plugin requires a Personal Access Token configured in Plugins & Integrations.")
        repo = str(arguments.get("repo") or config.get("default_repo") or "").strip()
        if not repo or "/" not in repo:
            raise ValueError("Provide a valid repository in 'owner/repo' format.")
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(timeout=15.0) as client:
            if tool_name == "get_repository":
                r = await client.get(f"https://api.github.com/repos/{repo}", headers=headers)
                r.raise_for_status()
                d = r.json()
                return {"ok": True, "full_name": d.get("full_name"), "description": d.get("description"), "stars": d.get("stargazers_count"), "open_issues": d.get("open_issues_count"), "language": d.get("language"), "url": d.get("html_url")}
            if tool_name == "list_issues":
                r = await client.get(f"https://api.github.com/repos/{repo}/issues", params={"state": "open", "per_page": 15}, headers=headers)
                r.raise_for_status()
                return {"ok": True, "issues": [{"number": i.get("number"), "title": i.get("title"), "url": i.get("html_url")} for i in r.json()]}
            if tool_name == "create_issue":
                r = await client.post(
                    f"https://api.github.com/repos/{repo}/issues",
                    headers=headers,
                    json={"title": arguments.get("title", ""), "body": arguments.get("body", "")},
                )
                r.raise_for_status()
                d = r.json()
                return {"ok": True, "number": d.get("number"), "url": d.get("html_url")}

    # ── Webhook Communication: Slack / Discord ───────────────────────────────
    if plugin_id == "slack" and tool_name == "post_slack_message":
        webhook = config.get("webhook_url", "")
        if not webhook:
            raise RuntimeError("Slack Incoming Webhook URL is not configured.")
        validate_safe_public_url(webhook)
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(webhook, json={"text": str(arguments.get("text", ""))})
            r.raise_for_status()
        return {"ok": True, "delivered": True, "status_code": r.status_code}

    if plugin_id == "discord" and tool_name == "post_discord_message":
        webhook = config.get("webhook_url", "")
        if not webhook:
            raise RuntimeError("Discord Webhook URL is not configured.")
        validate_safe_public_url(webhook)
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(webhook, json={"content": str(arguments.get("content", ""))[:1900]})
            r.raise_for_status()
        return {"ok": True, "delivered": True, "status_code": r.status_code}

    # ── Generic External MCP Server ──────────────────────────────────────────
    endpoint = mcp_endpoint or config.get("mcp_endpoint", "")
    if endpoint:
        validate_safe_public_url(endpoint)
        token = config.get("access_token") or config.get("api_key") or config.get("integration_token") or ""
        client = MCPClient(endpoint=endpoint, bearer_token=token)
        result = await client.call_tool(tool_name, arguments)
        return {"ok": True, "mcp_endpoint": endpoint, "result": json.loads(json.dumps(result, default=str))}

    raise RuntimeError(
        f"Plugin '{plugin_id}' requires external authentication or an MCP server endpoint before tool '{tool_name}' can execute."
    )
