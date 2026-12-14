# Talent Market Scout

Talent Market Scout is a Joveo AI Enablement Intern technical-assessment project. It explores how a hiring request can be turned into a small, evidence-traceable view of job postings for a role and location. It retrieves postings from Adzuna, classifies the retrieved sample, computes deterministic summaries, and presents a validated report in Streamlit. Results describe the retrieved sample, not the whole labor market.

## What it does

- Runs a LangGraph workflow for request intake, optional clarification, search, analysis, and report generation.
- Uses Gemini (default model: `gemini-2.5-flash`) to select the bound Adzuna search tool; Python code controls the query and calculates the analyses.
- Removes duplicate postings and separates direct, adjacent, and excluded results.
- Summarizes retrieved-market counts, explicitly comparable salary data, and taxonomy-matched skills.
- Presents findings, limitations, and JSON/Markdown report downloads in Streamlit.

## Architecture and workflow

```mermaid
flowchart TD
    U[Hiring request] --> UI[Streamlit]
    UI --> I[Intake node]
    I -->|Needs detail| C[Clarification interrupt]
    C -->|Human answers; resume same thread| P[Search planning]
    I -->|Sufficient detail| P
    P --> G[Gemini search agent]
    G -->|Bounded search_jobs tool call| T[Adzuna ToolNode]
    T --> R[Deduplicate and classify]
    R -->|More planned query or retry; max 3 attempts| G
    R -->|Search complete or exhausted| A[Market, salary, and skills analysis]
    A --> V[Pydantic report validation]
    V --> O[Streamlit report and downloads]
```

### LangGraph, state, and clarification

`graph/workflow.py` builds the graph from `intake`, `clarify`, `plan_search`, `search_agent`, `execute_search`, `process_results`, `analyze`, and `generate_report` nodes. Conditional routing sends broad or incomplete requests to clarification, and continues search only while a planned query or bounded retry remains. Once search finishes, analysis and report generation run, including when there are no relevant postings.

`AgentState` in `graph/agent_state.py` carries request fields, clarification questions and answers, the search plan, LangChain messages, raw and processed postings, attempt records, classifications, analysis results, errors, and serialized reports. The message field uses LangGraph's `add_messages` reducer.

The clarification node calls LangGraph `interrupt()`. The dashboard collects answers and resumes with `Command(resume=answers)` on the same thread and checkpoint. Each new dashboard request gets a separate thread ID. The graph uses `MemorySaver`, so checkpoints support in-process pause/resume but are lost when the process exits.

### Search, deduplication, and relevance

`graph/search_nodes.py` binds the `tools.adzuna.search_jobs` LangChain tool to Gemini. Gemini is asked for exactly one tool call per attempt. The application replaces the tool arguments with the planned role query, location, result limit, and 30-day age limit before execution. Search attempts are capped at three; Data Analyst requests have three configured query variants, while other roles currently use one. The Adzuna adapter requests page 1 only, with at most 50 results per page.

The adapter maps Adzuna IDs, title, company, location, description, salary bounds, date, URL, category, and contract fields. It does not map currency or pay period.

`tools/job_processing.py` first removes repeated non-empty job IDs, then compares normalized title/company/location fingerprints. Fingerprint matching can merge distinct vacancies with identical values. For Data Analyst, titles containing “Data Analyst” are direct matches and configured related analyst titles are adjacent; other titles are excluded. Other requested roles use a conservative title-token overlap rule. Adjacent matches are reported separately from direct matches.

### Analysis and report methodology

- **Market:** Counts retrieved and unique postings, duplicates, classifications, and direct/adjacent shares within the relevant sample.
- **Salary:** Reads only explicit salary values or complete minimum/maximum bounds. A range contributes its midpoint; a point salary contributes its value. Statistics are calculated only for at least two postings with valid amounts and explicit, supported currency and pay-period metadata, and are not combined across different metadata groups. Percentiles use linear interpolation. Missing salary or metadata is never inferred.
- **Skills:** Searches titles and descriptions using case-insensitive aliases in the configured taxonomy. A canonical skill counts at most once per posting. Direct and adjacent postings have separate denominators; coverage is limited to the taxonomy.
- **Report:** `report/report_generator.py` builds evidence-linked insights and recommendations from analyzer output. `schemas/market_report.py` defines the Pydantic models and validates count relationships, denominators, salary statistics, evidence, and report structure before JSON and Markdown serialization. Hiring outlook is always marked provisional and low-confidence: `Competitive` is a placeholder fallback, not a conclusion about hiring conditions.

## Setup on Windows

Use PowerShell from the project root. Python 3.11 is recommended.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
if (-not (Test-Path .\.env)) { Copy-Item .\.env.example .\.env }
```

Add your own credentials to the project-root `.env` file; do not commit or share it. The required values are shown as placeholders in [.env.example](./.env.example):

| Variable | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Gemini API key (`GOOGLE_API_KEY` is also accepted by the provider). |
| `GEMINI_MODEL` | Optional model name; defaults to `gemini-2.5-flash`. |
| `ADZUNA_APP_ID` | Adzuna application ID. |
| `ADZUNA_APP_KEY` | Adzuna application key. |
| `ADZUNA_COUNTRY` | Optional Adzuna country code; defaults to `in`. |

## Run the dashboard

```powershell
.\.venv\Scripts\python.exe -m streamlit run .\streamlit_app.py
```

Enter a role and location, then select seniority, work mode, currency preference, and result limit. Seniority and work mode are kept as request context; the current Adzuna request does not apply dedicated filters for them. If clarification is needed, answer in the dashboard to resume the paused run.

## Automated tests and live sample runs

The automated suite uses synthetic data, mocks, and Streamlit's app test; it does not establish that Gemini or Adzuna is reachable. Several `test_*.py` files are standalone live-provider demonstrations rather than pytest tests, so exclude them from collection:

```powershell
.\.venv\Scripts\python.exe -m pytest -q .\tests `
  --ignore=.\tests\test_adzuna.py `
  --ignore=.\tests\test_full_search.py `
  --ignore=.\tests\test_gemini.py `
  --ignore=.\tests\test_gemini_tool_call.py `
  --ignore=.\tests\test_graph.py
```

The following two sample runs are **live API runs** and require valid Gemini and Adzuna credentials in `.env`. They are runnable scripts, not saved sample-output files; the `samples/` folders currently contain no run artifacts.

1. **Clear request:** [`scripts/live_smoke_test.py`](./scripts/live_smoke_test.py) — searches Data Analyst postings in Bengaluru and validates the analyses and report.

   ```powershell
   .\.venv\Scripts\python.exe .\scripts\live_smoke_test.py --role "Data Analyst" --location "Bengaluru, India" --seniority Senior --work-mode "On-site" --currency INR --results-per-page 5
   ```

2. **Clarification and resume:** [`scripts/test_clarification_resume.py`](./scripts/test_clarification_resume.py) — pauses on an ambiguous request, resumes the same thread with clarified details, and validates the final report. It requests one result per attempt.

   ```powershell
   .\.venv\Scripts\python.exe .\scripts\test_clarification_resume.py
   ```

Running automated tests does not mean these live sample runs have been executed. Live outcomes depend on provider credentials, availability, and the postings returned at run time.

## Known limitations

- Adzuna results are a bounded page-1 sample, not a labor-market census; role queries may yield small or empty relevant samples.
- Adzuna salary bounds do not include the explicit currency and pay-period fields required by this analyzer. Salary statistics are therefore unavailable unless comparable metadata is supplied; missing values are not guessed.
- Skill detection covers only aliases in the configured taxonomy and descriptions returned by Adzuna; unmatched skills are not counted.
- The hiring outlook is provisional because postings alone do not measure candidate supply or hiring outcomes.
- The fingerprint fallback may merge distinct vacancies with identical normalized title, company, and location.
- Requirements are not pinned to exact dependency versions.

Demo Video drive link: https://drive.google.com/drive/folders/1c_gR8yxwVlGDg9ByOPHP9FpBMRZQm-DT?usp=sharing