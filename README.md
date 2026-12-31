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
```

https://github.com/user-attachments/assets/e7548db6-b231-440a-8a0b-06e28fe6de9d

---

## Repository Structure

```text
governed-agentic-qa-pipeline/
├── README.md
├── pyproject.toml
├── .github/workflows/
│   ├── pr-governance-gate.yml        # Canaries, trace budget, Stage 1->2 smoke & pytest
│   └── soak-gate.yml                 # 5-consecutive-pass @quarantine -> @nightly PR gate
├── agents/
│   ├── intake_planner_agent.py       # Stage 1: Ticket intake, security & ambiguity scan
│   ├── test_design_agent.py          # Stage 2: Risk-ranked TEST_CASES / TEST_PLAN JSON
│   ├── execution_triage_agent.py     # Stage 3: Root-cause triage & candidate scoring
│   └── automation_author_agent.py    # Stage 4: @quarantine test drafts + PR manifest
├── governance/
│   ├── prompt_injection_canaries.py  # Adversarial ticket payload audit
│   ├── trace_budget_assertions.py    # Step caps, token ceilings, tool order & allowlists
│   └── mutation_audit.py             # Stub for future mutmut / assertion-strength checks
├── mcp_servers/
│   └── issue_tracker_mcp_server.py   # Mock MCP server (stdio transport)
├── tests/
│   └── test_governance_gates.py      # Pytest suite verifying governance guardrails
├── tests_playwright/
│   ├── conftest.py
│   ├── quarantine/                   # Newly drafted tests awaiting 5-run soak
│   └── nightly/                      # Promoted regression tests (post-soak)
├── tests_robot/                      # Reserved for optional Robot Framework parity
├── dashboard/
│   └── app.py                        # Streamlit executive KPI & readiness dashboard
└── docs/assets/
    └── pipeline-demo.mp4             # Architecture walkthrough video
```

---

## Implemented Modules & Governance Guardrails

| Layer | File | Guardrail Enforced |
| :--- | :--- | :--- |
| **MCP Tool Layer** | `mcp_servers/issue_tracker_mcp_server.py` | Strict tool allowlist and structured ticket contract |
| **Stage 1: Intake** | `agents/intake_planner_agent.py` | Blocks poisoned/ambiguous tickets before design begins |
| **Stage 2: Design** | `agents/test_design_agent.py` | Deterministic priority (`P0–P2`) and runner scoring |
| **Stage 3: Triage** | `agents/execution_triage_agent.py` | Separates product defects, env issues, and flaky noise |
| **Stage 4: Author** | `agents/automation_author_agent.py` | Generates `@quarantine` drafts + PR manifest (no direct `main` push) |
| **Security Canary** | `governance/prompt_injection_canaries.py` | Verifies adversarial ticket payloads trigger `BLOCKED_SECURITY` |
| **Trace Budgets** | `governance/trace_budget_assertions.py` | Enforces step caps, token ceilings, tool order & forbidden tools |
| **Test Suite** | `tests/test_governance_gates.py` | Automated pytest verification of governance guardrails |
| **PR CI Gate** | `.github/workflows/pr-governance-gate.yml` | Runs canaries, trace budgets, smoke pipeline & pytest on every PR |
| **5-Run Soak Gate** | `.github/workflows/soak-gate.yml` | Runs 5 consecutive zero-retry passes; opens `@nightly` promotion PR |
| **KPI Dashboard** | `dashboard/app.py` | Streamlit view for intake status, risk tiers, canaries & token spend |

---

## Quickstart (End-to-End Local Run)

Run the full **Stage 1 → Stage 4** pipeline and governance audits locally (works on Python 3.11–3.15):

```bash
# 1. Stage 1: Intake & Security Gate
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
```

---

## 3-Minute Live Demo Script (Interviews)

1. **0:00–0:45 — Problem & Governance Frame:** Explain why prompt-to-script AI testing creates flaky bloat and security blind spots, then show the 4-stage pipeline diagram and state the core rule: *AI drafts and triages; deterministic gates and humans approve.*
2. **0:45–1:30 — Run Stage 1 → Stage 4 Live:** Run the four `python -m agents.*` commands on `QA-101`. Point out that `QA-101` is flagged `HIGH` risk, `QA-101-TC-03` (`0.80`) is held back from auto-authoring, and Stage 4 writes `@pytest.mark.quarantine` files with `"commit_directly_to_main": false`.
3. **1:30–2:15 — Prove the "AI Auditor" Guardrails:** Run `python -m governance.prompt_injection_canaries` (3/3 poisoned tickets blocked, 1/1 clean ticket passed) and `python -m governance.trace_budget_assertions` (2,050 tokens / 3 steps within budget).
4. **2:15–3:00 — CI Promotion & Executive View:** Open GitHub Actions to show `pr-governance-gate.yml` (checks on every PR) and `soak-gate.yml` (5 consecutive zero-retry passes required to open a `@nightly` promotion PR), closing on `dashboard/app.py` for leadership visibility.
## Quickstart & Usage

### 1. Clone & Set Up Environment
```bash
git clone [https://github.com/Shankar471/governed-agentic-qa-pipeline.git](https://github.com/Shankar471/governed-agentic-qa-pipeline.git)
cd governed-agentic-qa-pipeline

# Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell):
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

# Install project dependencies
pip install -e .
```

### 2. Run the 4-Stage Agentic QA Pipeline
Execute each stage sequentially to take a ticket from intake through quarantined Playwright automation and triage:

```bash
# Stage 1: Intake & test planning (uses MCP issue tracker or local fallback)
python -m agents.intake_planner_agent

# Stage 2: Structured test case design
python -m agents.test_design_agent

# Stage 3: Playwright test authoring into tests_playwright/quarantine/
python -m agents.automation_author_agent

# Stage 4: Execution & failure triage
python -m agents.execution_triage_agent
```

### 3. Run Governance Gates Locally
Validate prompt-injection defenses, trace/token budgets, and assertion quality before opening a PR:

```bash
python -m governance.prompt_injection_canaries
python -m governance.trace_budget_assertions
python governance/mutation_audit.py
```

### 4. Execute Test Suites
```bash
# Governance unit & gate tests
python -m pytest tests/test_governance_gates.py -v

# Newly generated Playwright tests (quarantine lane)
python -m pytest tests_playwright/quarantine/ -v
```

### 5. Launch the Monitoring Dashboard
```bash
python -m streamlit run dashboard/app.py
```
*(If running without Streamlit, start with `python dashboard/app.py`.)*

### 6. CI/CD Promotion Flow
1. **PR Governance Gate (`.github/workflows/pr-governance-gate.yml`):** Blocks weak assertions, prompt-injection regressions, and budget overruns on every pull request.
2. **Quarantine Soak Gate (`.github/workflows/soak-gate.yml`):** Repeatedly runs tests in `tests_playwright/quarantine/` to verify stability before graduating them to `tests_playwright/nightly/`.
