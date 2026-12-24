"""Single unified registry of MCP servers, specialist skills, and typed tools."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.config import settings


@dataclass(frozen=True)
class McpServerSpec:
    name: str
    title: str
    purpose: str
    default_url: str
    trust_boundary: str

    @property
    def url(self) -> str:
        return {
            "mcp-reporting": settings.mcp_reporting_url,
            "mcp-credit-risk": settings.mcp_credit_risk_url,
            "mcp-workspace-ui": settings.mcp_workspace_ui_url,
            "mcp-compliance-profile": settings.mcp_compliance_url,
            "mcp-oracle-search": settings.mcp_oracle_search_url,
            "mcp-query-planner": settings.mcp_query_planner_url,
            "mcp-retrieval": settings.mcp_retrieval_url,
            "mcp-verification": settings.mcp_verification_url,
            "mcp-email": settings.mcp_email_url,
            "mcp-email-writer": settings.mcp_email_writer_url,
            "mcp-email-verifier": settings.mcp_email_verifier_url,
        }.get(self.name, self.default_url)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    server: str
    description: str
    scope: str
    required_roles: tuple[str, ...]
    input_schema: dict[str, Any]
    read_only: bool = True

    def as_mcp_tool(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": {
                "readOnlyHint": self.read_only,
                "destructiveHint": False,
                "openWorldHint": False,
            },
        }


@dataclass(frozen=True)
class SkillSpec:
    id: str
    name: str
    mission: str
    servers: tuple[str, ...]
    primary_tools: tuple[str, ...]
    introspection_focus: str


MCP_SERVERS: dict[str, McpServerSpec] = {
    "mcp-reporting": McpServerSpec(
        name="mcp-reporting",
        title="Reporting & Database Connector MCP",
        purpose="Read-only live Oracle reporting connector, approved SQL tools, and data-contract verification.",
        default_url="http://mcp-reporting:8101/mcp",
        trust_boundary="database-read-only",
    ),
    "mcp-credit-risk": McpServerSpec(
        name="mcp-credit-risk",
        title="Credit & Affordability MCP",
        purpose="Configured live FOIR affordability math, loan scenarios, and repayment risk checks.",
        default_url="http://mcp-credit-risk:8102/mcp",
        trust_boundary="risk-policy-engine",
    ),
    "mcp-workspace-ui": McpServerSpec(
        name="mcp-workspace-ui",
        title="Workspace UI & Skill Catalog MCP",
        purpose="Structured dashboard widget/layout actions, skill metadata, and report catalog discovery.",
        default_url="http://mcp-workspace-ui:8103/mcp",
        trust_boundary="stateless-ui-commands",
    ),
    "mcp-compliance-profile": McpServerSpec(
        name="mcp-compliance-profile",
        title="Compliance & Private Profile MCP",
        purpose="High-sensitivity private_profile access checks, purpose codes, and fail-closed audit store verification.",
        default_url="http://mcp-compliance-profile:8104/mcp",
        trust_boundary="pii-strict-audit",
    ),
    "mcp-oracle-search": McpServerSpec(
        name="mcp-oracle-search",
        title="Live Oracle Search & Safe SQL MCP",
        purpose="Live Oracle entity resolution (RM/branch search), live schema discovery, and AST-gated read-only SELECT execution.",
        default_url="http://mcp-oracle-search:8105/mcp",
        trust_boundary="oracle-live-ast-gated",
    ),
    "mcp-query-planner": McpServerSpec(
        name="mcp-query-planner",
        title="Prompt Builder & SQL Planner MCP",
        purpose="Builds structured retrieval briefs from question + skill context and drafts schema-grounded Oracle SQL.",
        default_url="http://mcp-query-planner:8106/mcp",
        trust_boundary="llm-planner",
    ),
    "mcp-retrieval": McpServerSpec(
        name="mcp-retrieval",
        title="Unified Retrieval & Context MCP",
        purpose="Loads full agent skill context, runs hybrid pgvector/RRF catalog search, fetches latest Oracle date, and builds grounded live context bundles.",
        default_url="http://mcp-retrieval:8107/mcp",
        trust_boundary="retrieval-rag-live",
    ),
    "mcp-verification": McpServerSpec(
        name="mcp-verification",
        title="Independent Verification Gate MCP",
        purpose="Independent AST SQL safety gate, deterministic numeric grounding, PII leak guard, context integrity check, and LLM verification verdict.",
        default_url="http://mcp-verification:8108/mcp",
        trust_boundary="independent-verifier",
    ),
    "mcp-email": McpServerSpec(
        name="mcp-email",
        title="Report PDF & Email Dispatch MCP",
        purpose="Generates formatted live-Oracle PDF reports, drafts staff-reviewable emails, and dispatches confirmed emails (with optional PDF attachments) via SMTP or audited local outbox.",
        default_url="http://mcp-email:8109/mcp",
        trust_boundary="email-confirmed-outbox",
    ),
    "mcp-email-writer": McpServerSpec(
        name="mcp-email-writer",
        title="Email Writer Subagent MCP",
        purpose="Selects requested live Oracle reports (0, 1, or multiple) and drafts grounded executive email subjects and bodies about any topic.",
        default_url="http://mcp-email-writer:8110/mcp",
        trust_boundary="llm-email-writer",
    ),
    "mcp-email-verifier": McpServerSpec(
        name="mcp-email-verifier",
        title="Email Verifier Subagent MCP",
        purpose="Independent safety, PII/secret redaction, header-injection, policy, attachment, and numeric grounding verifier for drafted and outgoing emails.",
        default_url="http://mcp-email-verifier:8111/mcp",
        trust_boundary="independent-email-verifier",
    ),
}

TOOL_REGISTRY: dict[str, ToolSpec] = {
    # mcp-reporting
    "check_reporting_connector": ToolSpec(
        name="check_reporting_connector",
        server="mcp-reporting",
        description="Verify the active live Oracle thin-mode connector and read-only posture.",
        scope="system",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "check_data_contracts": ToolSpec(
        name="check_data_contracts",
        server="mcp-reporting",
        description="Verify schema contracts including zero CL/LOAN overlap between deposit filter and loan table.",
        scope="system",
        required_roles=("admin", "bank_reporting", "customer_360_all"),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "resolve_customer_context": ToolSpec(
        name="resolve_customer_context",
        server="mcp-reporting",
        description="Resolve a CIF or account number into verified linked deposit and loan accounts.",
        scope="customer",
        required_roles=("customer_360_all", "analyst", "admin"),
        input_schema={
            "type": "object",
            "properties": {
                "id_type": {"type": "string", "enum": ["cif", "account_no"]},
                "identifier": {"type": "string"},
                "as_of_date": {"type": "string"},
            },
            "required": ["id_type", "identifier"],
        },
    ),
    "run_approved_report": ToolSpec(
        name="run_approved_report",
        server="mcp-reporting",
        description="Execute one approved read-only query from the central registry with bind variables and row caps.",
        scope="report",
        required_roles=("bank_reporting", "customer_360_all", "analyst", "admin"),
        input_schema={
            "type": "object",
            "properties": {"tool_name": {"type": "string"}, "params": {"type": "object"}},
            "required": ["tool_name", "params"],
        },
    ),
    "fetch_credit_evidence": ToolSpec(
        name="fetch_credit_evidence",
        server="mcp-reporting",
        description="Retrieve live Oracle recorded income, loan EMI, and YTD credit history observations.",
        scope="customer",
        required_roles=("customer_360_all", "analyst", "credit_reporting", "admin"),
        input_schema={
            "type": "object",
            "properties": {"cust_no": {"type": "string"}, "as_of_date": {"type": "string"}},
            "required": ["cust_no", "as_of_date"],
        },
    ),
    # mcp-credit-risk
    "get_credit_policy": ToolSpec(
        name="get_credit_policy",
        server="mcp-credit-risk",
        description="Return the active configured live FOIR policy thresholds (40% warning / 60% max) and review requirements.",
        scope="system",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "assess_affordability": ToolSpec(
        name="assess_affordability",
        server="mcp-credit-risk",
        description="Compute EMI, FOIR, stress FOIR (-20% income), max affordable principal, and residual income from explicit inputs.",
        scope="credit",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "monthly_income": {"type": "number"},
                "existing_obligations": {"type": "number"},
                "loan_amount": {"type": "number"},
                "annual_rate": {"type": "number"},
                "tenure_months": {"type": "integer"},
            },
            "required": ["monthly_income", "existing_obligations", "loan_amount", "annual_rate", "tenure_months"],
        },
    ),
    "simulate_loan_scenario": ToolSpec(
        name="simulate_loan_scenario",
        server="mcp-credit-risk",
        description="Parse a what-if loan scenario prompt and compute configured-policy affordability metrics.",
        scope="credit",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {"prompt": {"type": "string"}, "history": {"type": "array"}},
            "required": ["prompt"],
        },
    ),
    # mcp-workspace-ui
    "list_skills": ToolSpec(
        name="list_skills",
        server="mcp-workspace-ui",
        description="List all 8 specialist skills, their MCP server bindings, tools, and verification focus.",
        scope="ui",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "get_catalog_summary": ToolSpec(
        name="get_catalog_summary",
        server="mcp-workspace-ui",
        description="Return approved dashboard reports grouped by desk from the active catalog.",
        scope="ui",
        required_roles=(),
        input_schema={"type": "object", "properties": {"dashboard_id": {"type": "string"}}},
    ),
    "extract_ui_actions": ToolSpec(
        name="extract_ui_actions",
        server="mcp-workspace-ui",
        description="Convert a natural-language chart/theme/widget instruction into typed UI actions.",
        scope="ui",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {"prompt": {"type": "string"}, "active_widgets": {"type": "array"}},
            "required": ["prompt"],
        },
    ),
    # mcp-compliance-profile
    "audit_policy_status": ToolSpec(
        name="audit_policy_status",
        server="mcp-compliance-profile",
        description="Confirm fail-closed audit store reachability and private_profile access guardrails.",
        scope="compliance",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "get_purpose_codes": ToolSpec(
        name="get_purpose_codes",
        server="mcp-compliance-profile",
        description="Return valid purpose codes required before revealing sensitive customer fields.",
        scope="compliance",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "verify_private_access": ToolSpec(
        name="verify_private_access",
        server="mcp-compliance-profile",
        description="Validate whether the signed caller holds private_profile + CIF authorization and a valid purpose code.",
        scope="compliance",
        required_roles=("private_profile",),
        input_schema={
            "type": "object",
            "properties": {"cif": {"type": "string"}, "purpose": {"type": "string"}},
            "required": ["cif", "purpose"],
        },
    ),
    # mcp-oracle-search
    "search_rm_by_name": ToolSpec(
        name="search_rm_by_name",
        server="mcp-oracle-search",
        description="Search live Oracle for Relationship Managers by partial name (rm_ids, customer counts, branches; no customer PII).",
        scope="rm-search",
        required_roles=("bank_reporting", "rm_reporting", "admin"),
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    ),
    "get_rm_dossier": ToolSpec(
        name="get_rm_dossier",
        server="mcp-oracle-search",
        description="Retrieve live Oracle portfolio totals (customers, deposits, loans, arrears) for an RM by name or ID.",
        scope="rm-search",
        required_roles=("bank_reporting", "rm_reporting", "admin"),
        input_schema={
            "type": "object",
            "properties": {"rm_name_or_id": {"type": "string"}, "as_of_date": {"type": "string"}},
            "required": ["rm_name_or_id"],
        },
    ),
    "search_branch_by_name": ToolSpec(
        name="search_branch_by_name",
        server="mcp-oracle-search",
        description="Search live Oracle branches by name or code.",
        scope="branch-search",
        required_roles=("bank_reporting", "admin"),
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    ),
    "describe_oracle_schema": ToolSpec(
        name="describe_oracle_schema",
        server="mcp-oracle-search",
        description="Inspect live Oracle tables and approved non-PII columns before drafting dynamic SQL.",
        scope="system",
        required_roles=("bank_reporting", "rm_reporting", "admin"),
        input_schema={"type": "object", "properties": {"table_filter": {"type": "string"}}},
    ),
    "run_safe_readonly_sql": ToolSpec(
        name="run_safe_readonly_sql",
        server="mcp-oracle-search",
        description="Execute one AST-validated, PII-blocked, ROWNUM-capped read-only SELECT directly against live Oracle.",
        scope="sql",
        required_roles=("bank_reporting", "admin"),
        input_schema={"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]},
    ),
    # mcp-query-planner
    "plan_agent_squad": ToolSpec(
        name="plan_agent_squad",
        server="mcp-query-planner",
        description="Select complexity tier (light/medium/heavy) and assign 1-2 primary + 0-2 backing agents (max 4, RBAC-filtered).",
        scope="planner",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "allowed_desks": {"type": "array"},
                "has_cif": {"type": "boolean"},
                "recent_questions": {"type": "array"},
            },
            "required": ["prompt"],
        },
    ),
    "decompose_question": ToolSpec(
        name="decompose_question",
        server="mcp-query-planner",
        description="Split a multi-part or comparison prompt into 1 to 4 standalone sub-questions without losing entity context.",
        scope="planner",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "dashboard_id": {"type": "string"},
                "skill_context": {"type": "object"},
                "recent_questions": {"type": "array"},
            },
            "required": ["prompt", "dashboard_id"],
        },
    ),
    "build_retrieval_brief": ToolSpec(
        name="build_retrieval_brief",
        server="mcp-query-planner",
        description="Prompt-Builder Agent: converts raw question + skill context + recent turns into a structured retrieval brief.",
        scope="planner",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "dashboard_id": {"type": "string"},
                "as_of_date": {"type": "string"},
                "skill_context": {"type": "object"},
                "recent_questions": {"type": "array"},
            },
            "required": ["prompt", "dashboard_id", "as_of_date"],
        },
    ),
    "draft_oracle_sql": ToolSpec(
        name="draft_oracle_sql",
        server="mcp-query-planner",
        description="Query-Planner Agent: drafts one read-only Oracle SELECT strictly grounded on verified live schema.",
        scope="planner",
        required_roles=("bank_reporting", "admin"),
        input_schema={
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "schema_tables": {"type": "object"},
                "as_of_date": {"type": "string"},
                "skill_context": {"type": "object"},
            },
            "required": ["question", "schema_tables", "as_of_date"],
        },
    ),
    # mcp-retrieval
    "get_skill_context": ToolSpec(
        name="get_skill_context",
        server="mcp-retrieval",
        description="Return an agent's complete skill definition, MCP server bindings, authorized tools, catalog reports, and latest live Oracle date.",
        scope="retrieval",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {"dashboard_id": {"type": "string"}},
            "required": ["dashboard_id"],
        },
    ),
    "hybrid_catalog_retrieve": ToolSpec(
        name="hybrid_catalog_retrieve",
        server="mcp-retrieval",
        description="Run specialist lexical + pgvector (BGE-M3) reciprocal rank fusion retrieval against the report catalog.",
        scope="retrieval",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "dashboard_id": {"type": "string"},
                "top_k": {"type": "integer"},
            },
            "required": ["prompt", "dashboard_id"],
        },
    ),
    "retrieve_live_context": ToolSpec(
        name="retrieve_live_context",
        server="mcp-retrieval",
        description="Assemble a full grounded live-Oracle context bundle (skill, tools, latest date, catalog hits, customer/RM/branch candidates).",
        scope="retrieval",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "dashboard_id": {"type": "string"},
                "as_of_date": {"type": "string"},
                "cif": {"type": "string"},
            },
            "required": ["prompt", "dashboard_id"],
        },
    ),
    "retrieve_latest_oracle_date": ToolSpec(
        name="retrieve_latest_oracle_date",
        server="mcp-retrieval",
        description="Query live Oracle for the authoritative latest full reporting date.",
        scope="retrieval",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    # mcp-verification
    "verify_sql_safety": ToolSpec(
        name="verify_sql_safety",
        server="mcp-verification",
        description="Independent sqlglot AST safety gate verifying single SELECT, allowlisted tables, no PII, and row cap.",
        scope="verifier",
        required_roles=("bank_reporting", "admin"),
        input_schema={"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]},
    ),
    "verify_numeric_grounding": ToolSpec(
        name="verify_numeric_grounding",
        server="mcp-verification",
        description="Deterministically verify every significant number in draft_answer matches evidence_summary and check for PII leaks.",
        scope="verifier",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {"draft_answer": {"type": "string"}, "evidence_summary": {"type": "string"}},
            "required": ["draft_answer", "evidence_summary"],
        },
    ),
    "verify_context_integrity": ToolSpec(
        name="verify_context_integrity",
        server="mcp-verification",
        description="Verify skill binding, live Oracle connector, reporting date alignment, and RBAC scope integrity.",
        scope="verifier",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "dashboard_id": {"type": "string"},
                "skill_id": {"type": "string"},
                "as_of_date": {"type": "string"},
                "latest_oracle_date": {"type": "string"},
                "connector_mode": {"type": "string"},
                "row_count": {"type": "integer"},
                "has_cif": {"type": "boolean"},
            },
            "required": ["dashboard_id", "skill_id"],
        },
    ),
    "verify_answer_gate": ToolSpec(
        name="verify_answer_gate",
        server="mcp-verification",
        description="Independent Verification-Gate Agent checking live Oracle source, rows, numeric grounding, PII, context integrity, and LLM verdict.",
        scope="verifier",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "brief": {"type": "object"},
                "connector_mode": {"type": "string"},
                "row_count": {"type": "integer"},
                "evidence_summary": {"type": "string"},
                "draft_answer": {"type": "string"},
                "dashboard_id": {"type": "string"},
                "as_of_date": {"type": "string"},
                "latest_oracle_date": {"type": "string"},
            },
            "required": ["question", "connector_mode", "row_count", "draft_answer"],
        },
    ),
    "email_status": ToolSpec(
        name="email_status",
        server="mcp-email",
        description="Check whether external SMTP is configured or emails save to the audited local outbox.",
        scope="system",
        required_roles=(),
        input_schema={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    "generate_customer_report_pdf": ToolSpec(
        name="generate_customer_report_pdf",
        server="mcp-email",
        description="Build a live Oracle Customer 360 PDF report and pre-filled email draft for explicit staff review.",
        scope="customer",
        required_roles=("customer_360_all", "analyst", "admin"),
        input_schema={
            "type": "object",
            "properties": {"cif": {"type": "string"}, "as_of_date": {"type": "string"}},
            "required": ["cif", "as_of_date"],
        },
    ),
    "generate_custom_report_pdf": ToolSpec(
        name="generate_custom_report_pdf",
        server="mcp-email",
        description="Build a formatted PDF report from a Banking Tools situation-to-query live Oracle analysis.",
        scope="report",
        required_roles=("bank_reporting", "admin", "customer_360_all"),
        input_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "situation": {"type": "string"},
                "sql": {"type": "string"},
                "rows": {"type": "array"},
                "narrative": {"type": "string"},
                "as_of_date": {"type": "string"},
            },
            "required": ["title", "situation", "as_of_date"],
        },
    ),
    "generate_bundle_report_pdf": ToolSpec(
        name="generate_bundle_report_pdf",
        server="mcp-email",
        description="Build one multi-section formatted PDF bundling any combination of live Oracle reports.",
        scope="email",
        required_roles=("admin", "bank_reporting", "customer_360_all"),
        input_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "bundles": {"type": "array"},
                "as_of_date": {"type": "string"},
                "cif": {"type": "string"},
                "prompt_note": {"type": "string"},
            },
            "required": ["title", "bundles"],
        },
    ),
    "select_email_reports": ToolSpec(
        name="select_email_reports",
        server="mcp-email-writer",
        description="Analyze any email request and select zero, one, or multiple live Oracle reports to attach.",
        scope="email",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "allowed_desks": {"type": "array"},
                "cif": {"type": "string"},
                "has_last_situation": {"type": "boolean"},
                "last_situation_title": {"type": "string"},
                "recent_questions": {"type": "array"},
            },
            "required": ["prompt"],
        },
    ),
    "draft_email_content": ToolSpec(
        name="draft_email_content",
        server="mcp-email-writer",
        description="Draft a grounded, professional banking email subject and body tailored to any topic and attached live Oracle reports.",
        scope="email",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "topic": {"type": "string"},
                "recipient": {"type": "string"},
                "as_of_date": {"type": "string"},
                "report_bundles": {"type": "array"},
                "cif": {"type": "string"},
                "tone": {"type": "string"},
            },
            "required": ["prompt"],
        },
    ),
    "verify_email_draft": ToolSpec(
        name="verify_email_draft",
        server="mcp-email-verifier",
        description="Independently audit drafted or outgoing emails for header safety, PII/secrets, numeric grounding, policy claims, and PDF attachment integrity.",
        scope="email",
        required_roles=(),
        input_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "recipient": {"type": "string"},
                "cc_emails": {"type": "string"},
                "report_bundles": {"type": "array"},
                "has_pdf": {"type": "boolean"},
                "pdf_filename": {"type": "string"},
                "pdf_size_bytes": {"type": "integer"},
                "require_recipient": {"type": "boolean"},
                "require_pdf": {"type": "boolean"},
            },
            "required": ["subject", "body"],
        },
    ),
    "send_prepared_email": ToolSpec(
        name="send_prepared_email",
        server="mcp-email",
        description="Send an explicitly confirmed report email with a verified PDF attachment via SMTP or local outbox.",
        scope="email",
        required_roles=("admin", "bank_reporting", "customer_360_all"),
        read_only=False,
        input_schema={
            "type": "object",
            "properties": {
                "to_email": {"type": "string"},
                "cc_emails": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
                "report_id": {"type": "string"},
                "confirmed": {"type": "boolean"},
                "uploaded_pdf_b64": {"type": "string"},
                "uploaded_filename": {"type": "string"},
            },
            "required": ["to_email", "subject", "body", "confirmed"],
        },
    ),
}

_CORE_SERVERS = (
    "mcp-retrieval",
    "mcp-reporting",
    "mcp-oracle-search",
    "mcp-query-planner",
    "mcp-workspace-ui",
    "mcp-verification",
    "mcp-email",
    "mcp-email-writer",
    "mcp-email-verifier",
)

_CORE_TOOLS = (
    "get_skill_context",
    "hybrid_catalog_retrieve",
    "retrieve_live_context",
    "retrieve_latest_oracle_date",
    "check_reporting_connector",
    "check_data_contracts",
    "run_approved_report",
    "search_rm_by_name",
    "get_rm_dossier",
    "search_branch_by_name",
    "describe_oracle_schema",
    "run_safe_readonly_sql",
    "plan_agent_squad",
    "decompose_question",
    "build_retrieval_brief",
    "draft_oracle_sql",
    "list_skills",
    "get_catalog_summary",
    "extract_ui_actions",
    "verify_sql_safety",
    "verify_numeric_grounding",
    "verify_context_integrity",
    "verify_answer_gate",
    "email_status",
    "generate_custom_report_pdf",
    "generate_bundle_report_pdf",
    "select_email_reports",
    "draft_email_content",
    "verify_email_draft",
    "send_prepared_email",
)

SKILL_REGISTRY: dict[str, SkillSpec] = {
    "all-scope": SkillSpec(
        id="all-scope",
        name="All Scope Supervisor Skill",
        mission="Cross-scope orchestrator deploying 1-2 primary + 0-2 backing specialist agents (up to 4 total) conjoined into one verified answer via mcp-gateway.",
        servers=(*_CORE_SERVERS, "mcp-credit-risk", "mcp-compliance-profile"),
        primary_tools=(
            *_CORE_TOOLS,
            "resolve_customer_context",
            "fetch_credit_evidence",
            "get_credit_policy",
            "assess_affordability",
            "simulate_loan_scenario",
            "audit_policy_status",
            "get_purpose_codes",
            "verify_private_access",
            "generate_customer_report_pdf",
        ),
        introspection_focus="Verify every deployed primary and backing agent respected its skill boundary, RBAC grant, live Oracle date, numeric grounding, and PII blocks.",
    ),
    "customer-360": SkillSpec(
        id="customer-360",
        name="Customer 360 Skill",
        mission="Account holdings, balances, loan position, repayments, live credit FOIR, and customer profile with strict CIF scope.",
        servers=(*_CORE_SERVERS, "mcp-credit-risk", "mcp-compliance-profile"),
        primary_tools=(
            *_CORE_TOOLS,
            "resolve_customer_context",
            "fetch_credit_evidence",
            "get_credit_policy",
            "assess_affordability",
            "simulate_loan_scenario",
            "audit_policy_status",
            "get_purpose_codes",
            "verify_private_access",
        ),
        introspection_focus="Verify CIF scope, deposit-vs-loan separation, live Oracle date, recorded income source, and no unverified PII exposure.",
    ),
    "rm": SkillSpec(
        id="rm",
        name="Relationship Manager Skill",
        mission="Live RM name/ID resolution, RM dossiers, portfolio deposits/loans/arrears, branch mappings, and manager rankings.",
        servers=(*_CORE_SERVERS, "mcp-credit-risk", "mcp-compliance-profile"),
        primary_tools=(
            *_CORE_TOOLS,
            "get_credit_policy",
            "audit_policy_status",
            "get_purpose_codes",
        ),
        introspection_focus="Verify RM name-to-ID grouping, live Oracle portfolio counts, primary branch, and zero customer PII leakage.",
    ),
    "ceo": SkillSpec(
        id="ceo",
        name="CEO Executive Skill",
        mission="YoY P&L, cost-to-income ratio, top/bottom branches, segment NPL, executive ad-hoc SQL queries, and large exposures.",
        servers=(*_CORE_SERVERS, "mcp-credit-risk"),
        primary_tools=(*_CORE_TOOLS, "get_credit_policy"),
        introspection_focus="Verify bank-wide scope, units (LCY vs %), comparison period consistency, and live Oracle grounding.",
    ),
    "cfo": SkillSpec(
        id="cfo",
        name="CFO Finance Skill",
        mission="MTD P&L, income mix, branch profitability, GL summary KPIs, and ad-hoc financial Oracle queries.",
        servers=_CORE_SERVERS,
        primary_tools=_CORE_TOOLS,
        introspection_focus="Verify GL sign conventions, LCY currency labels, date alignment, and numeric grounding.",
    ),
    "head-of-business": SkillSpec(
        id="head-of-business",
        name="Head of Business Skill",
        mission="Segment net interest, HNI deposit trends, active loan repayments, RM portfolios, and branch-level performance.",
        servers=(*_CORE_SERVERS, "mcp-credit-risk"),
        primary_tools=(*_CORE_TOOLS, "get_credit_policy"),
        introspection_focus="Verify active-loan filter, business segment boundary, and live Oracle date.",
    ),
    "marketing": SkillSpec(
        id="marketing",
        name="Marketing Retail Skill",
        mission="Retail customer growth, deposit mix, account status, dormancy by branch, and live count queries.",
        servers=_CORE_SERVERS,
        primary_tools=_CORE_TOOLS,
        introspection_focus="Verify retail segment scope, share percentages, dormancy counts, and live Oracle source.",
    ),
    "credit": SkillSpec(
        id="credit",
        name="Credit & Risk Skill",
        mission="NPL by branch, arrears breakdown, loans financed, live Oracle FOIR affordability, and risk reviews (never loan approval).",
        servers=(*_CORE_SERVERS, "mcp-credit-risk", "mcp-compliance-profile"),
        primary_tools=(
            *_CORE_TOOLS,
            "resolve_customer_context",
            "fetch_credit_evidence",
            "get_credit_policy",
            "assess_affordability",
            "simulate_loan_scenario",
            "audit_policy_status",
            "get_purpose_codes",
        ),
        introspection_focus="Verify configured live FOIR policy disclosures, no automatic lending approval, recorded vs verified income tags, and numeric grounding.",
    ),
    "agency-banking": SkillSpec(
        id="agency-banking",
        name="Branch & Agency Skill",
        mission="Branch deposit inflows, deposit balance rankings, branch lookup, and inflows by account currency.",
        servers=_CORE_SERVERS,
        primary_tools=_CORE_TOOLS,
        introspection_focus="Verify account currency vs LCY separation, branch code mapping, and customer-credit inflow filter.",
    ),
}


def tools_for_server(server_name: str) -> list[ToolSpec]:
    return [tool for tool in TOOL_REGISTRY.values() if tool.server == server_name]


def agent_skill_summary(dashboard_id: str) -> dict[str, Any]:
    skill = SKILL_REGISTRY.get(dashboard_id, SKILL_REGISTRY["customer-360"])
    return {
        "skill_id": skill.id,
        "skill_name": skill.name,
        "mission": skill.mission,
        "mcp_servers": list(skill.servers),
        "tools": list(skill.primary_tools),
        "introspection_focus": skill.introspection_focus,
    }


def route_request_to_mcp(
    *,
    dashboard_id: str,
    widget_ids: list[str],
    credit_intent: str,
    has_ui_actions: bool,
    has_customer: bool,
    prompt: str,
    caller_roles: list[str],
) -> dict[str, Any]:
    """Deterministically verify and route a turn through the MCP Gateway to owning servers and tools."""
    skill = SKILL_REGISTRY.get(dashboard_id, SKILL_REGISTRY["customer-360"])
    role_set = set(caller_roles or ())
    selected: list[tuple[str, str]] = []
    denied: list[dict[str, str]] = []
    lower = (prompt or "").lower()

    def queue(tool_name: str) -> None:
        spec = TOOL_REGISTRY[tool_name]
        if spec.server not in skill.servers:
            return
        if spec.required_roles and not role_set.intersection(spec.required_roles):
            denied.append({"server": spec.server, "tool": tool_name, "reason": "missing_role"})
            return
        pair = (spec.server, tool_name)
        if pair not in selected:
            selected.append(pair)

    # Always attach full skill context + live connector + context integrity verification
    queue("get_skill_context")
    queue("check_reporting_connector")
    if widget_ids:
        queue("run_approved_report")
    if has_customer and dashboard_id in {"customer-360", "credit"}:
        queue("resolve_customer_context")
    if credit_intent != "NONE" or any(
        tok in lower for tok in ("loan", "afford", "emi", "foir", "income", "simulate", "salary", "eligible")
    ):
        queue("get_credit_policy")
        if has_customer:
            queue("fetch_credit_evidence")
    if has_ui_actions or any(tok in lower for tok in ("chart", "widget", "color", "graph", "theme", "report")):
        queue("list_skills")
    if any(tok in lower for tok in ("private", "passport", "national id", "phone", "email", "dob", "address", "profile")):
        queue("audit_policy_status")
    queue("verify_context_integrity")

    servers = list(dict.fromkeys(server for server, _ in selected))
    return {
        "skill": skill.id,
        "skill_name": skill.name,
        "introspection_focus": skill.introspection_focus,
        "servers": servers,
        "calls": [{"server": s, "tool": t} for s, t in selected],
        "denied": denied,
    }
