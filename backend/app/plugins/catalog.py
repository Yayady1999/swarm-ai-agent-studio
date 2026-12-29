from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: Dict[str, Any] = field(default_factory=dict)
    is_write_action: bool = False


@dataclass
class PluginSpec:
    plugin_id: str
    name: str
    category: str  # Productivity | Development | Research | Data & Analytics | Communication
    description: str
    implementation_status: str  # builtin_ready | configurable_api | webhook_ready | mcp_external_auth
    auth_type: str  # none | api_key | token | webhook | oauth2 | mcp_url | connection_string
    required_config_fields: List[Dict[str, str]]
    permissions: List[str]
    tools: List[ToolDefinition]
    docs_note: str = ""


PLUGIN_CATALOG: List[PluginSpec] = [
    # ── Research ──────────────────────────────────────────────────────────────
    PluginSpec(
        plugin_id="website_extract",
        name="Website Extraction",
        category="Research",
        description="Fetch public web pages and extract clean readable text and metadata with SSRF protection.",
        implementation_status="builtin_ready",
        auth_type="none",
        required_config_fields=[],
        permissions=["network:public_http_read"],
        tools=[ToolDefinition("extract_webpage", "Fetch a public URL and extract clean main text & title.", {"url": "string"})],
        docs_note="Works out of the box using SWARM's built-in SSRF-guarded extractor.",
    ),
    PluginSpec(
        plugin_id="web_search",
        name="Web Search",
        category="Research",
        description="Search the live web using Tavily API, Serper API, or DuckDuckGo HTML fallback.",
        implementation_status="builtin_ready",
        auth_type="api_key",
        required_config_fields=[
            {"key": "tavily_api_key", "label": "Tavily API Key (optional, recommended)", "type": "secret"},
            {"key": "serper_api_key", "label": "Serper API Key (optional)", "type": "secret"},
        ],
        permissions=["network:search_read"],
        tools=[ToolDefinition("search_web", "Search the web for recent information and citations.", {"query": "string", "max_results": "integer"})],
        docs_note="Uses Tavily/Serper when keys are supplied; falls back to DuckDuckGo Lite HTML search.",
    ),
    PluginSpec(
        plugin_id="document_reader",
        name="Document Reader",
        category="Research",
        description="Read and summarize uploaded text, Markdown, JSON, YAML, and HTML files inside task scope.",
        implementation_status="builtin_ready",
        auth_type="none",
        required_config_fields=[],
        permissions=["files:task_attachment_read"],
        tools=[ToolDefinition("read_document", "Read an uploaded attachment scoped to the current task.", {"filename": "string"})],
        docs_note="Strictly isolated to the user's uploaded task attachments directory.",
    ),
    PluginSpec(
        plugin_id="pdf_analysis",
        name="PDF Analysis",
        category="Research",
        description="Extract text, page count, and metadata from uploaded PDF documents using pypdf.",
        implementation_status="builtin_ready",
        auth_type="none",
        required_config_fields=[],
        permissions=["files:task_pdf_read"],
        tools=[ToolDefinition("analyze_pdf", "Extract structured text and page summaries from a PDF attachment.", {"filename": "string", "max_pages": "integer"})],
        docs_note="Works out of the box on uploaded PDFs.",
    ),
    # ── Data & Analytics ──────────────────────────────────────────────────────
    PluginSpec(
        plugin_id="csv_analyzer",
        name="CSV Analyzer",
        category="Data & Analytics",
        description="Profile uploaded CSV files: column schemas, null counts, min/max/mean statistics, and sample rows.",
        implementation_status="builtin_ready",
        auth_type="none",
        required_config_fields=[],
        permissions=["files:task_csv_read"],
        tools=[ToolDefinition("profile_csv", "Compute column statistics and schema for an uploaded CSV.", {"filename": "string"})],
        docs_note="Works out of the box on uploaded CSV attachments.",
    ),
    PluginSpec(
        plugin_id="postgresql",
        name="PostgreSQL",
        category="Data & Analytics",
        description="Connect read-only PostgreSQL databases via MCP Postgres server for schema discovery and analytics queries.",
        implementation_status="mcp_external_auth",
        auth_type="connection_string",
        required_config_fields=[
            {"key": "mcp_endpoint", "label": "MCP Server URL", "type": "text"},
            {"key": "connection_uri", "label": "Read-only Postgres URI", "type": "secret"},
        ],
        permissions=["database:read"],
        tools=[
            ToolDefinition("list_tables", "List tables and columns in the schema.", {}),
            ToolDefinition("query_readonly", "Execute a read-only SELECT query.", {"sql": "string"}),
        ],
        docs_note="Requires an external MCP Postgres server URL or database credentials. Write queries are blocked.",
    ),
    PluginSpec(
        plugin_id="google_sheets",
        name="Google Sheets",
        category="Data & Analytics",
        description="Read ranges and append structured rows in Google Sheets via OAuth2 MCP connector.",
        implementation_status="mcp_external_auth",
        auth_type="oauth2",
        required_config_fields=[{"key": "mcp_endpoint", "label": "MCP Google Sheets Endpoint", "type": "text"}],
        permissions=["sheets:read", "sheets:write_approval_required"],
        tools=[
            ToolDefinition("read_sheet", "Read cell ranges from a spreadsheet.", {"spreadsheet_id": "string", "range": "string"}),
            ToolDefinition("write_sheet_rows", "Append rows to a sheet (requires approval).", {"spreadsheet_id": "string", "rows": "array"}, is_write_action=True),
        ],
        docs_note="Requires Google OAuth2 credentials and an MCP Google Workspace server.",
    ),
    PluginSpec(
        plugin_id="bigquery",
        name="BigQuery",
        category="Data & Analytics",
        description="Run analytical SQL queries against Google BigQuery datasets via MCP.",
        implementation_status="mcp_external_auth",
        auth_type="oauth2",
        required_config_fields=[
            {"key": "project_id", "label": "GCP Project ID", "type": "text"},
            {"key": "mcp_endpoint", "label": "MCP BigQuery Endpoint", "type": "text"},
        ],
        permissions=["bigquery:jobs_create_read"],
        tools=[ToolDefinition("run_bq_query", "Run a read-only BigQuery SQL query.", {"sql": "string"})],
        docs_note="Requires GCP service account or OAuth2 and MCP endpoint configuration.",
    ),
    # ── Development ───────────────────────────────────────────────────────────
    PluginSpec(
        plugin_id="github",
        name="GitHub",
        category="Development",
        description="Inspect repositories, issues, and pull requests using the real GitHub REST API.",
        implementation_status="configurable_api",
        auth_type="token",
        required_config_fields=[
            {"key": "access_token", "label": "GitHub Personal Access Token", "type": "secret"},
            {"key": "default_repo", "label": "Default Repo (owner/name, optional)", "type": "text"},
        ],
        permissions=["github:repo_read", "github:issues_read", "github:issues_write_approval_required"],
        tools=[
            ToolDefinition("get_repository", "Fetch repository metadata, stars, language, and open issues.", {"repo": "string"}),
            ToolDefinition("list_issues", "List recent open issues for a repository.", {"repo": "string"}),
            ToolDefinition("create_issue", "Create a new GitHub issue (requires approval).", {"repo": "string", "title": "string", "body": "string"}, is_write_action=True),
        ],
        docs_note="Functional via GitHub REST API when a Personal Access Token is configured.",
    ),
    PluginSpec(
        plugin_id="gitlab",
        name="GitLab",
        category="Development",
        description="Query GitLab projects, issues, and merge requests via MCP GitLab integration.",
        implementation_status="mcp_external_auth",
        auth_type="token",
        required_config_fields=[
            {"key": "base_url", "label": "GitLab Base URL", "type": "text"},
            {"key": "access_token", "label": "GitLab Personal Access Token", "type": "secret"},
        ],
        permissions=["gitlab:read", "gitlab:write_approval_required"],
        tools=[ToolDefinition("list_merge_requests", "List merge requests for a project.", {"project_id": "string"})],
        docs_note="Configure a GitLab token and MCP server to activate live calls.",
    ),
    PluginSpec(
        plugin_id="jira",
        name="Jira",
        category="Development",
        description="Track sprints, inspect tickets, and draft issue updates in Atlassian Jira via MCP.",
        implementation_status="mcp_external_auth",
        auth_type="token",
        required_config_fields=[
            {"key": "site_url", "label": "Jira Site URL", "type": "text"},
            {"key": "email", "label": "Atlassian Email", "type": "text"},
            {"key": "api_token", "label": "Jira API Token", "type": "secret"},
        ],
        permissions=["jira:read", "jira:write_approval_required"],
        tools=[
            ToolDefinition("search_issues", "Search Jira issues with JQL.", {"jql": "string"}),
            ToolDefinition("create_jira_issue", "Create a Jira issue (requires approval).", {"project": "string", "summary": "string"}, is_write_action=True),
        ],
        docs_note="Requires Atlassian API credentials and MCP server endpoint.",
    ),
    PluginSpec(
        plugin_id="linear",
        name="Linear",
        category="Development",
        description="Search Linear issues, roadmaps, and cycles via MCP GraphQL connector.",
        implementation_status="mcp_external_auth",
        auth_type="token",
        required_config_fields=[{"key": "api_key", "label": "Linear API Key", "type": "secret"}],
        permissions=["linear:read", "linear:write_approval_required"],
        tools=[
            ToolDefinition("list_linear_issues", "List open issues in a team.", {"team": "string"}),
            ToolDefinition("create_linear_issue", "Create an issue (requires approval).", {"title": "string", "team": "string"}, is_write_action=True),
        ],
        docs_note="Requires a Linear API key to activate live GraphQL queries.",
    ),
    # ── Productivity ──────────────────────────────────────────────────────────
    PluginSpec(
        plugin_id="google_drive",
        name="Google Drive",
        category="Productivity",
        description="Search and read files in Google Drive via OAuth2 MCP server.",
        implementation_status="mcp_external_auth",
        auth_type="oauth2",
        required_config_fields=[{"key": "mcp_endpoint", "label": "MCP Google Drive Endpoint", "type": "text"}],
        permissions=["drive:readonly", "drive:delete_blocked_without_approval"],
        tools=[
            ToolDefinition("search_drive_files", "Search Drive documents by query.", {"query": "string"}),
            ToolDefinition("delete_drive_file", "Delete a Drive file (requires approval).", {"file_id": "string"}, is_write_action=True),
        ],
        docs_note="Requires Google OAuth2 consent and an MCP Drive server.",
    ),
    PluginSpec(
        plugin_id="gmail",
        name="Gmail",
        category="Productivity",
        description="Read threads and draft/send emails with mandatory human-in-the-loop approval before sending.",
        implementation_status="mcp_external_auth",
        auth_type="oauth2",
        required_config_fields=[{"key": "mcp_endpoint", "label": "MCP Gmail Endpoint", "type": "text"}],
        permissions=["gmail:read", "gmail:send_approval_required"],
        tools=[
            ToolDefinition("search_emails", "Search inbox threads.", {"query": "string"}),
            ToolDefinition("send_email", "Send an email (always requires user approval).", {"to": "string", "subject": "string", "body": "string"}, is_write_action=True),
        ],
        docs_note="Requires Google OAuth2 consent and an MCP Gmail server.",
    ),
    PluginSpec(
        plugin_id="google_calendar",
        name="Google Calendar",
        category="Productivity",
        description="Check availability and propose calendar events via OAuth2 MCP connector.",
        implementation_status="mcp_external_auth",
        auth_type="oauth2",
        required_config_fields=[{"key": "mcp_endpoint", "label": "MCP Calendar Endpoint", "type": "text"}],
        permissions=["calendar:read", "calendar:write_approval_required"],
        tools=[
            ToolDefinition("list_events", "List upcoming calendar events.", {"days_ahead": "integer"}),
            ToolDefinition("create_event", "Schedule a new event (requires approval).", {"summary": "string", "start": "string"}, is_write_action=True),
        ],
        docs_note="Requires Google OAuth2 consent and an MCP Calendar server.",
    ),
    PluginSpec(
        plugin_id="notion",
        name="Notion",
        category="Productivity",
        description="Search Notion pages and databases or publish deliverables (with approval).",
        implementation_status="mcp_external_auth",
        auth_type="token",
        required_config_fields=[
            {"key": "integration_token", "label": "Notion Integration Token", "type": "secret"},
            {"key": "mcp_endpoint", "label": "MCP Notion Endpoint (optional)", "type": "text"},
        ],
        permissions=["notion:read", "notion:write_approval_required"],
        tools=[
            ToolDefinition("search_notion", "Search Notion workspace pages.", {"query": "string"}),
            ToolDefinition("publish_notion_page", "Create or update a Notion page (requires approval).", {"title": "string", "content": "string"}, is_write_action=True),
        ],
        docs_note="Requires a Notion internal integration token.",
    ),
    # ── Communication ─────────────────────────────────────────────────────────
    PluginSpec(
        plugin_id="slack",
        name="Slack",
        category="Communication",
        description="Post swarm summaries and alerts to Slack channels via Incoming Webhook (approval gated).",
        implementation_status="webhook_ready",
        auth_type="webhook",
        required_config_fields=[{"key": "webhook_url", "label": "Slack Incoming Webhook URL", "type": "secret"}],
        permissions=["slack:post_message_approval_required"],
        tools=[ToolDefinition("post_slack_message", "Post a message to Slack (requires approval).", {"text": "string"}, is_write_action=True)],
        docs_note="Functional with a Slack Incoming Webhook URL; sends always pause for approval.",
    ),
    PluginSpec(
        plugin_id="discord",
        name="Discord",
        category="Communication",
        description="Send structured agent reports to Discord channels via Webhook URL (approval gated).",
        implementation_status="webhook_ready",
        auth_type="webhook",
        required_config_fields=[{"key": "webhook_url", "label": "Discord Webhook URL", "type": "secret"}],
        permissions=["discord:post_message_approval_required"],
        tools=[ToolDefinition("post_discord_message", "Post a message to Discord (requires approval).", {"content": "string"}, is_write_action=True)],
        docs_note="Functional with a Discord Webhook URL; sends always pause for approval.",
    ),
]

PLUGIN_MAP: Dict[str, PluginSpec] = {p.plugin_id: p for p in PLUGIN_CATALOG}
