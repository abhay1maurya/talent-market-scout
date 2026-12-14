# Talent Market Scout Architecture

## System architecture

```mermaid
flowchart LR
    U[User] --> UI[Streamlit dashboard]
    UI -->|initial state / resume command| G[LangGraph workflow]
    G --> I[Intake]
    I -->|broad or missing request| C[Clarification interrupt]
    C -->|same thread: Command resume| P[Search planning]
    I -->|clear request| P
    P --> S[Search agent: Gemini 2.5 Flash]
    S --> T[Adzuna search tool]
    T --> R[Process, deduplicate, classify]
    R -->|retry while bounded| S
    R -->|search complete or exhausted| A[Analysis node]
    A --> M[Market analyzer]
    A --> SA[Salary analyzer]
    A --> SK[Skills analyzer]
    M --> Q[Report generation and Pydantic validation]
    SA --> Q
    SK --> Q
    Q -->|validated report, JSON, Markdown| UI
```

The Streamlit layer collects input and renders results; analyzer calculations
and report construction remain in Python modules. Gemini is used for the search
tool call, not for deterministic market, salary, or skill calculations.

## LangGraph workflow

`graph/workflow.py` builds a `StateGraph[AgentState]` with these edges:

1. `START` → `intake`.
2. `intake` routes to `clarify` when the request needs more detail, otherwise
   to `plan_search`.
3. `clarify` interrupts execution and, when resumed, continues to
   `plan_search`.
4. `plan_search` → `search_agent` → `execute_search` (`ToolNode`) →
   `process_results`.
5. `process_results` routes back to `search_agent` when another planned query
   or an error retry is allowed; otherwise it routes to `analyze`.
6. `search_agent` routes to `execute_search` only when Gemini returns the
   required tool call; otherwise the graph proceeds to analysis.
7. `analyze` → `generate_report` → `END`.

The analysis node therefore runs after the retry loop, including when no
relevant postings were found. The report node still receives empty analysis
results and can produce a valid report.

## Agent state and data flow

`graph/agent_state.py` defines optional `AgentState` fields. The LangGraph
message list uses the `add_messages` reducer. Relevant state groups are:

- **Request:** original request, role, location, seniority, work mode,
  currency, and additional details.
- **Clarification:** required questions, answers, and assumptions.
- **Search:** plan, messages, raw and processed postings, attempt/retry counts,
  per-attempt provenance, and errors.
- **Classification:** direct, adjacent, excluded, and excluded count.
- **Analysis/report:** market, salary, and skills outputs; validated report;
  serialized JSON and Markdown; analysis/report errors.

The dashboard initializes every request with a fresh UUID thread ID and clears
previous display state. Clarification answers are submitted to that same
thread. Separate thread IDs isolate checkpointed state.

## Search and retry strategy

`search_terms_for_role` supplies the original role as the first query. Data
Analyst also uses configured Business Intelligence Analyst and Reporting
Analyst query variants; other roles currently use one query. Search planning
caps results per page at 50 and records a 30-day age limit.

For each attempt, `search_agent_node` asks Gemini to invoke `search_jobs`
exactly once and overwrites tool arguments with the planned query, location,
page limit, and posting-age cap. `tools/adzuna.py` calls page 1 of the Adzuna
API. It maps provider IDs, titles, company/location, description, salary
bounds, date, URL, category, and contract fields.

The processing node appends each response and records source IDs and query
provenance. `process_jobs` removes repeated non-empty job IDs, then duplicate
normalized title/company/location fingerprints, and classifies unique jobs
against the original requested role. The fingerprint rule can merge distinct
vacancies with identical titles, companies, and locations; reports disclose
this limitation.

There are at most three search attempts. Planned query count and retry errors
determine whether another attempt is available. Search errors and missing tool
responses are retained in run state and report notes. Adzuna calls use a
30-second timeout, and the adapter returns generic error details rather than
printing credentials.

## Analysis pipeline

`graph/analysis_nodes.py` calls the existing analyzer functions once after
search completion:

- `analysis/market_analyzer.py` counts retrieved/unique and classified
  postings, reports duplicates and unclassified postings, and computes
  direct/adjacent shares with evidence counts.
- `analysis/salary_analyzer.py` counts disclosures and valid amounts, requires
  supported explicit currency and pay-period values, and only calculates
  percentiles when the comparable sample meets its minimum size. Missing
  metadata is not inferred.
- `analysis/skills_analyzer.py` searches posting titles/descriptions using
  case-insensitive aliases from a maintainable taxonomy. Each canonical skill
  counts at most once per posting; direct and adjacent results remain separate.

The calculations are deterministic Python. These statistics describe the
retrieved sample and are not market-wide estimates.

## Report generation

`report/report_generator.py` maps analyzer outputs and run context into
`schemas/market_report.py`. The `MarketReport` Pydantic model validates market
count invariants, salary count/metadata consistency, skill denominators,
evidence-backed insights, recommendations, run notes, and hiring outlook.
`graph/analysis_nodes.py` validates the generated object and stores its model
dump, JSON, and Markdown forms in state.

Hiring outlook uses only the allowed `Favourable`, `Competitive`, and
`Hard to fill` values. Because these inputs do not establish candidate supply
or hiring outcomes, the current generator uses `Competitive` as an explicitly
provisional, low-confidence fallback and documents that limitation.

## Errors and checkpointing

- Adzuna missing credentials, timeouts, HTTP errors, and invalid responses
  produce error-shaped tool output that the graph records.
- Missing tool responses and failed search attempts are added to search runs
  and report run notes.
- Analyzer and report nodes record their caught validation/data errors and do
  not fabricate analysis values.
- The dashboard presents a generic workflow failure message; live scripts
  omit exception details to avoid exposing provider request metadata.
- `build_graph()` compiles with LangGraph `MemorySaver`. This supports
  interrupt/resume during the running process, but checkpoint data is
  in-memory and is lost when that process exits. Each new dashboard request
  uses a fresh thread ID; a clarification resume reuses its existing thread
  and checkpoint.
