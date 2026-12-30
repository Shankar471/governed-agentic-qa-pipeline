# Governed Agentic QA Pipeline (`governed-agentic-qa-pipeline`)

A vendor-neutral, open-source reference architecture for **AI Quality Engineering Leads**, **Principal QEs**, and **QA Managers** demonstrating how to orchestrate end-to-end agentic QA workflows (Jira/GitHub Issues → Test Plan → Execution & Triage → Automation Authoring → 5-Run Soak Gate → Nightly CI) with **deterministic "AI Auditor" guardrails**.

## Starter Repository Structure

```text
governed-agentic-qa-pipeline/
├── README.md
├── pyproject.toml
├── docker-compose.yml                    # Containerized demo web/API app + OTel Collector
├── Jenkinsfile                           # Enterprise Jenkins mirror of the soak & nightly pipelines
├── .github/
│   └── workflows/
│       ├── pr-governance-gate.yml        # Mutation check, OTel trace budget, MCP contract lints
│       ├── soak-gate.yml                 # 5-consecutive-pass quarantine-to-nightly promotion gate
│       └── nightly-regression.yml        # Scheduled @nightly suite + flake-rate telemetry upload
├── mcp_servers/
│   ├── __init__.py
│   ├── issue_tracker_mcp_server.py       # Stage 1 & 3: Ticket intake, ambiguity check, pass/fail updates
│   ├── test_runner_mcp_server.py         # Stage 3: Playwright/API runner + trace/screenshot capture
│   └── schemas/
│       └── mcp_contracts.snapshot.json   # Versioned MCP tool schemas for CI contract/poisoning lints
├── agents/
│   ├── __init__.py
│   ├── intake_planner_agent.py           # Stage 1: Reads ticket via MCP; classifies Small vs. Epic
│   ├── test_design_agent.py              # Stage 2: Generates risk-ranked Test Plan or Test Cases JSON
│   ├── execution_triage_agent.py         # Stage 3: Runs tests; auto-updates pass or escalates fail
│   └── automation_author_agent.py        # Stage 4: Scores candidates; opens draft PR (HITL required)
├── tests_playwright/
│   ├── conftest.py
│   ├── quarantine/                       # Newly merged AI-authored tests awaiting 5-run soak
│   │   └── test_checkout_validation.py
│   └── nightly/                          # Graduated, zero-flake regression tests
│       └── test_login_flow.py
├── tests_robot/
│   ├── resources/
│   │   └── common_keywords.resource      # Optional Robot Framework adapter for enterprise parity
│   └── suites/
│       └── smoke_suite.robot
├── governance/
│   ├── mutation_audit.py                 # Runs mutmut / assertion checks to catch shallow AI tests
│   ├── trace_budget_assertions.py        # Asserts OTel GenAI step caps, tool order & token ceilings
│   ├── prompt_injection_canaries.py      # Hidden-instruction ticket payloads testing tool allowlists
│   └── soak_tracker.py                   # Evaluates 5-consecutive-pass history & opens promotion PR
└── dashboard/
    ├── app.py                            # Live Streamlit/FastAPI progress & executive KPI dashboard
    └── metrics_store.sqlite              # Local dev store for agent runs, soak streaks & flake trends
```

## Module Responsibilities & Governance Gates

| Layer | Directory / File | Deterministic Guardrail Enforced |
| :--- | :--- | :--- |
| **MCP Tool Layer** | `mcp_servers/issue_tracker_mcp_server.py` | Strict tool allowlist, prompt-injection sanitization on ticket text, and requirement-ambiguity gate before planning. |
| **Agent Orchestration** | `agents/` | Structured JSON schemas between stages; OpenTelemetry GenAI spans emitted for every model and tool call. |
| **Human-in-the-Loop (HITL)** | `agents/automation_author_agent.py` | AI never commits directly to `main` or silently self-heals at runtime; every new test or fix opens a reviewable PR. |
| **Mutation & Trace CI** | `governance/` | Rejects AI-drafted tests that pass on broken/mutated code and fails CI if an agent exceeds step or token budgets. |
| **5-Run Soak Promotion** | `.github/workflows/soak-gate.yml` | Runs `@quarantine` tests across 5 isolated sequential iterations; promotes to `@nightly` only on 5/5 clean passes. |
| **Executive Telemetry** | `dashboard/app.py` | Surfaces live per-ticket agent status, soak streak progress, flaky-rate trends, mutation kill rate, and token cost per ticket. |

## Quickstart (Local Prototype)

1. **Create a virtual environment & install dependencies**:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install mcp playwright pytest pytest-html opentelemetry-api opentelemetry-sdk mutmut streamlit pyyaml
   playwright install chromium
   ```
2. **Start the Issue Tracker MCP Server (stdio transport)**:
   ```bash
   python3 mcp_servers/issue_tracker_mcp_server.py
   ```
3. **Run the quarantine suite locally to verify soak readiness**:
   ```bash
   pytest tests_playwright/quarantine -m quarantine --tb=short
   ```
4. **Trigger the 5-Run Soak Gate in GitHub Actions**:
   - Open a PR adding a new test under `tests_playwright/quarantine/` with `@pytest.mark.quarantine`, or run `workflow_dispatch` on `.github/workflows/soak-gate.yml` with the target test file path.
