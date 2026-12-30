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


# Governed Agentic QA Pipeline

A vendor-neutral, open-source reference architecture demonstrating how to orchestrate end-to-end agentic QA workflows (**Ticket Intake → Risk-Ranked Test Design → Execution & Triage → HITL Automation Authoring → 5-Run Soak Promotion → Nightly CI**) with deterministic **"AI Auditor"** guardrails.

Built for **AI Quality Engineering Leads**, **Principal QEs**, and **QA Managers** who want to move beyond unverified prompt-to-script generation and enforce human-in-the-loop governance, prompt-injection defense, and trace/token budget accountability.

---

## Architecture Overview

```text
  [ Jira / GitHub Issues / Mock MCP ]
                   │
                   ▼
  ┌─────────────────────────────────┐
  │ Stage 1: Intake & Planner Agent │  agents/intake_planner_agent.py
  │  • Prompt-injection scan        │  (MCP stdio + local Python 3.15 fallback)
  │  • Ambiguity gate               │
  │  • Scope (SMALL/EPIC) & Risk    │
  └────────────────┬────────────────┘
                   ▼  artifacts/intake/<TICKET>_intake.json
  ┌─────────────────────────────────┐
  │ Stage 2: Test Design Agent      │  agents/test_design_agent.py
  │  • Risk-ranked TEST_CASES /     │
  │    TEST_PLAN generation         │
  │  • Playwright / Robot scoring   │
  └────────────────┬────────────────┘
                   ▼  artifacts/test_design/<TICKET>_design.json
  ┌─────────────────────────────────┐
  │ Stage 3: Execution & Triage     │  agents/execution_triage_agent.py
  │  • Root-cause failure triage    │
  │    (DEFECT / ENV / FLAKY)       │
  │  • Queues score >= 0.85 passes  │
  └────────────────┬────────────────┘
                   ▼  artifacts/triage/<TICKET>_triage.json
  ┌─────────────────────────────────┐
  │ Stage 4: Automation Author      │  agents/automation_author_agent.py
  │  • Drafts @pytest.mark.quarantine│  (HITL PR required; never commits to main)
  │  • Writes PR authoring manifest │
  └────────────────┬────────────────┘
                   ▼  tests_playwright/quarantine/test_*.py
  ┌─────────────────────────────────┐
  │ CI Gates & Executive Telemetry  │
  │  • pr-governance-gate.yml       │  Canaries + Trace Budget + Pytest
  │  • soak-gate.yml (5x, 0 retries)│  Promotes @quarantine -> @nightly via PR
  │  • dashboard/app.py             │  Streamlit KPI & readiness view
  └─────────────────────────────────┘
  

https://github.com/user-attachments/assets/e7548db6-b231-440a-8a0b-06e28fe6de9d



  Implemented Modules & Governance GuardrailsLayerFileGuardrail EnforcedMCP Tool Layermcp_servers/issue_tracker_mcp_server.pyStrict tool allowlist and structured ticket contractStage 1: Intakeagents/intake_planner_agent.pyBlocks poisoned/ambiguous tickets before design beginsStage 2: Designagents/test_design_agent.pyDeterministic priority (P0–P2) and runner scoringStage 3: Triageagents/execution_triage_agent.pySeparates product defects, env issues, and flaky noiseStage 4: Authoragents/automation_author_agent.pyGenerates @quarantine drafts + PR manifest (no direct main push)Security Canarygovernance/prompt_injection_canaries.pyVerifies adversarial ticket payloads trigger BLOCKED_SECURITYTrace Budgetsgovernance/trace_budget_assertions.pyEnforces step caps, token ceilings, tool order & forbidden toolsTest Suitetests/test_governance_gates.pyAutomated pytest verification of governance guardrailsPR CI Gate.github/workflows/pr-governance-gate.ymlRuns canaries, trace budgets, smoke pipeline & pytest on every PR5-Run Soak Gate.github/workflows/soak-gate.ymlRuns 5 consecutive zero-retry passes; opens @nightly promotion PRKPI Dashboarddashboard/app.pyStreamlit view for intake status, risk tiers, canaries & token spendQuickstart (End-to-End Local Run)Run the full Stage 1 → Stage 4 pipeline and governance audits locally (works on Python 3.11–3.15):Bash# 1. Stage 1: Intake & Security Gate
python -m agents.intake_planner_agent QA-101

# 2. Stage 2: Risk-Ranked Test Design
python -m agents.test_design_agent artifacts/intake/QA-101_intake.json

# 3. Stage 3: Execution & Root-Cause Triage
python -m agents.execution_triage_agent artifacts/test_design/QA-101_design.json

# 4. Stage 4: HITL Automation Authoring (@quarantine drafts + PR manifest)
python -m agents.automation_author_agent artifacts/triage/QA-101_triage.json

# 5. Governance Audits & Pytest Suite
python -m governance.prompt_injection_canaries
python -m governance.trace_budget_assertions
python -m pytest tests/test_governance_gates.py -v

# 6. Optional: Executive KPI Dashboard
python -m streamlit run dashboard/app.py
3-Minute Live Demo Script (Interviews)0:00–0:45 — Problem & Governance Frame:Explain why prompt-to-script AI testing creates flaky bloat and security blind spots, then show the 4-stage pipeline diagram and state the core rule: AI drafts and triages; deterministic gates and humans approve.0:45–1:30 — Run Stage 1 → Stage 4 Live:Run the four python -m agents.* commands on QA-101. Point out that QA-101 is flagged HIGH risk, QA-101-TC-03 (0.80) is held back from auto-authoring, and Stage 4 writes @pytest.mark.quarantine files with "commit_directly_to_main": false.1:30–2:15 — Prove the "AI Auditor" Guardrails:Run python -m governance.prompt_injection_canaries (3/3 poisoned tickets blocked, 1/1 clean ticket passed) and python -m governance.trace_budget_assertions (2,050 tokens / 3 steps within budget).2:15–3:00 — CI Promotion & Executive View:Open GitHub Actions to show pr-governance-gate.yml (checks on every PR) and soak-gate.yml (5 consecutive zero-retry passes required to open a @nightly promotion PR), closing on dashboard/app.py for leadership visibility.
