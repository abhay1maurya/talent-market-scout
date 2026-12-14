"""Streamlit dashboard for Talent Market Scout Agent."""

import os
import sys
from pathlib import Path
from typing import Any

import streamlit as st
from dotenv import load_dotenv
from langgraph.types import Command
from pydantic import ValidationError


PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(PROJECT_ROOT / ".env")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dashboard_service import (
    new_thread_config,
    report_download_payloads,
    run_streamed_graph,
)


st.set_page_config(
    page_title="Talent Market Scout",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

NODE_LABELS = {
    "intake": "Reviewing your request",
    "clarify": "Preparing clarification questions",
    "plan_search": "Planning the job search",
    "search_agent": "Preparing a search attempt",
    "execute_search": "Retrieving job postings",
    "process_results": "Classifying retrieved postings",
    "analyze": "Analyzing the retrieved sample",
    "generate_report": "Validating and preparing the report",
}
SMALL_SAMPLE_WARNING_THRESHOLD = 10

st.markdown(
    """
    <style>
    :root {
        --scout-ink: #172b4d;
        --scout-muted: #52657f;
        --scout-border: #d7e0ec;
        --scout-surface: #ffffff;
        --scout-background: #f5f7fb;
    }
    .stApp,
    [data-testid="stAppViewContainer"] {
        background: var(--scout-background);
        color: var(--scout-ink);
    }
    [data-testid="stSidebar"] {
        background: #edf2f8;
        border-right: 1px solid var(--scout-border);
    }
    [data-testid="stHeader"] {
        background: var(--scout-background);
    }
    h1, h2, h3, h4, p, label,
    [data-testid="stMarkdownContainer"] {
        color: var(--scout-ink);
    }
    [data-testid="stCaptionContainer"],
    [data-testid="stWidgetLabel"] p {
        color: var(--scout-muted);
    }
    div[data-baseweb="input"] > div,
    div[data-baseweb="textarea"] > div,
    div[data-baseweb="select"] > div {
        background: var(--scout-surface) !important;
        border-color: #b9c7d8 !important;
    }
    div[data-baseweb="input"] input,
    div[data-baseweb="textarea"] textarea,
    div[data-baseweb="select"] *,
    div[data-baseweb="popover"] * {
        color: var(--scout-ink) !important;
    }
    div[data-baseweb="input"] input::placeholder,
    div[data-baseweb="textarea"] textarea::placeholder {
        color: #718198 !important;
        opacity: 1;
    }
    div[data-baseweb="input"] > div:focus-within,
    div[data-baseweb="textarea"] > div:focus-within,
    div[data-baseweb="select"] > div:focus-within {
        border-color: #2563eb !important;
        box-shadow: 0 0 0 1px #2563eb;
    }
    button[kind="primary"] {
        background: #2563eb;
        color: #ffffff;
        border: 1px solid #2563eb;
    }
    [data-testid="stMetric"] {
        background: var(--scout-surface);
        border: 1px solid var(--scout-border);
        border-radius: 12px;
        padding: 14px 16px;
    }
    div.block-container { padding-top: 1.8rem; }
    .scout-eyebrow {
        color: #36577f;
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        margin-bottom: 0.35rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner=False)
def get_graph():
    from graph.workflow import build_graph

    return build_graph()


def _redact_secrets(message: str) -> str:
    safe_message = message
    for name in (
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "ADZUNA_APP_ID",
        "ADZUNA_APP_KEY",
    ):
        secret = os.getenv(name)
        if secret:
            safe_message = safe_message.replace(secret, "[REDACTED]")
    return safe_message


def _format_count(value: int | None) -> str:
    return f"{value:,}" if value is not None else "—"


def _format_percent(value: float | None) -> str:
    return f"{value:.2f}%" if value is not None else "—"


def _format_fraction(count: int | None, total: int | None) -> str:
    if count is None or total is None:
        return "—"
    return f"{count:,} / {total:,}"


def _format_salary(value: float | None) -> str:
    return f"{value:,.2f}" if value is not None else "Unavailable"


def _build_original_request(
    role: str,
    location: str,
    seniority: str,
    work_mode: str,
    currency: str,
    additional_details: str,
) -> str:
    parts = [
        f"Find {role.strip() or 'job'} postings in "
        f"{location.strip() or 'the requested location'}.",
        f"Seniority: {seniority}.",
        f"Work mode: {work_mode}.",
        f"Salary currency preference: {currency}.",
    ]
    if additional_details.strip():
        parts.append(f"Additional details: {additional_details.strip()}")
    return " ".join(parts)


def _run_with_status(graph_input: Any, config: dict[str, Any]) -> tuple[
    dict[str, Any], bool
]:
    graph = get_graph()
    with st.status("Research workflow running", expanded=True) as status:
        def update_progress(node_name: str) -> None:
            status.write(NODE_LABELS.get(node_name, "Workflow step complete"))

        try:
            state, interrupted, _ = run_streamed_graph(
                graph,
                graph_input,
                config,
                on_progress=update_progress,
            )
        except Exception as error:
            status.update(
                label="Research workflow failed",
                state="error",
                expanded=True,
            )
            st.session_state["workflow_error"] = (
                "The workflow could not complete "
                f"({type(error).__name__}). Check configuration and retry."
            )
            return {}, False

        status.update(
            label=(
                "Waiting for clarification"
                if interrupted
                else "Research workflow complete"
            ),
            state="complete",
            expanded=interrupted,
        )
    return state, interrupted


def _initialize_session() -> None:
    defaults = {
        "workflow_state": {},
        "workflow_result": None,
        "workflow_error": None,
        "clarification_pending": False,
        "clarification_questions": [],
        "run_config": None,
        "request_values": {},
    }
    for name, value in defaults.items():
        if name not in st.session_state:
            st.session_state[name] = value


def _render_research_form() -> None:
    st.sidebar.header("Research request")
    with st.sidebar.form("research_request_form"):
        role = st.text_input("Job role", value="Data Analyst")
        location = st.text_input("Location", value="Bengaluru, India")
        seniority = st.selectbox(
            "Seniority",
            ["Any", "Internship", "Entry-level", "Mid-level", "Senior", "Lead"],
        )
        work_mode = st.selectbox(
            "Work mode",
            ["Any", "On-site", "Hybrid", "Remote"],
        )
        currency = st.selectbox(
            "Currency preference",
            ["INR", "USD", "GBP", "EUR", "CAD", "AUD", "SGD"],
        )
        additional_details = st.text_area(
            "Additional details",
            placeholder="Optional hiring context, domain, or experience needs",
            height=90,
        )
        results_per_page = st.slider(
            "Results per search attempt",
            min_value=1,
            max_value=20,
            value=5,
            help="The search workflow may make up to three attempts.",
        )
        submitted = st.form_submit_button(
            "Run market research",
            type="primary",
            width="stretch",
        )

    if not submitted:
        return

    request_values = {
        "role": role.strip(),
        "location": location.strip(),
        "seniority": seniority,
        "work_mode": work_mode,
        "currency": currency,
        "additional_details": additional_details.strip(),
    }
    config = new_thread_config()
    thread_id = config["configurable"]["thread_id"]
    initial_state = {
        **request_values,
        "original_request": _build_original_request(**request_values),
        "results_per_page": results_per_page,
    }

    st.session_state["workflow_state"] = {}
    st.session_state["workflow_result"] = None
    st.session_state["workflow_error"] = None
    st.session_state["clarification_pending"] = False
    st.session_state["clarification_questions"] = []
    st.session_state["request_values"] = request_values
    st.session_state["run_config"] = config
    state, interrupted = _run_with_status(initial_state, config)
    if state:
        st.session_state["workflow_state"] = state
        if interrupted:
            st.session_state["clarification_pending"] = True
            st.session_state["clarification_questions"] = state.get(
                "clarification_questions",
                [],
            )
        else:
            st.session_state["workflow_result"] = state


def _clarification_selectbox(
    label: str,
    options: list[str],
    default: str,
    key: str,
) -> str:
    if default not in options:
        options = [*options, default]
    return st.selectbox(label, options, index=options.index(default), key=key)


def _render_clarification_form() -> None:
    state = st.session_state["workflow_state"]
    config = st.session_state.get("run_config")
    if not config:
        st.error("Clarification state is unavailable. Start a new request.")
        return

    st.subheader("A little more detail is needed")
    st.info("The agent paused before searching. Answer the questions below to continue.")
    for question in st.session_state["clarification_questions"]:
        st.markdown(f"- {question}")

    defaults = st.session_state.get("request_values", {})
    thread_id = config["configurable"]["thread_id"]
    with st.form(f"clarification_form_{thread_id}"):
        role = st.text_input(
            "Specific job role",
            value=state.get("role", defaults.get("role", "")),
            key=f"clarify_role_{thread_id}",
        )
        location = st.text_input(
            "Target city or region",
            value=state.get("location", defaults.get("location", "")),
            key=f"clarify_location_{thread_id}",
        )
        seniority = _clarification_selectbox(
            "Seniority",
            ["Any", "Internship", "Entry-level", "Mid-level", "Senior", "Lead"],
            state.get("seniority", defaults.get("seniority", "Any")),
            f"clarify_seniority_{thread_id}",
        )
        work_mode = _clarification_selectbox(
            "Work mode",
            ["Any", "On-site", "Hybrid", "Remote"],
            state.get("work_mode", defaults.get("work_mode", "Any")),
            f"clarify_work_mode_{thread_id}",
        )
        currency = st.text_input(
            "Currency preference",
            value=state.get("currency", defaults.get("currency", "INR")),
            key=f"clarify_currency_{thread_id}",
        )
        additional_details = st.text_area(
            "Additional details",
            value=state.get(
                "additional_details",
                defaults.get("additional_details", ""),
            ),
            key=f"clarify_details_{thread_id}",
        )
        submitted = st.form_submit_button(
            "Continue research",
            type="primary",
            width="stretch",
        )

    if not submitted:
        return
    if not role.strip() or not location.strip():
        st.error("Please provide both a job role and a target location.")
        return

    answers = {
        "role": role.strip(),
        "location": location.strip(),
        "seniority": seniority,
        "work_mode": work_mode,
        "currency": currency.strip(),
        "additional_details": additional_details.strip(),
    }
    st.session_state["workflow_error"] = None
    resumed_state, interrupted = _run_with_status(
        Command(resume=answers),
        config,
    )
    if resumed_state:
        st.session_state["workflow_state"] = resumed_state
        if interrupted:
            st.session_state["clarification_questions"] = resumed_state.get(
                "clarification_questions",
                [],
            )
            st.session_state["clarification_pending"] = True
        else:
            st.session_state["clarification_pending"] = False
            st.session_state["workflow_result"] = resumed_state


def _render_market_overview(report: Any) -> None:
    market = report.market_overview
    st.subheader("Market overview")
    st.caption(
        "Retrieved-sample statistics. Direct and adjacent percentages use "
        "the relevant retrieved postings as their denominator."
    )
    columns = st.columns(6)
    metrics = (
        ("Retrieved", market.retrieved_postings),
        ("Unique", market.unique_postings),
        ("Direct", market.direct_postings),
        ("Adjacent", market.adjacent_postings),
        ("Excluded", market.excluded_postings),
        ("Unclassified", market.unclassified_postings),
    )
    for column, (label, value) in zip(columns, metrics):
        column.metric(label, _format_count(value))

    if market.unique_postings == 0:
        st.warning(
            "No unique postings were available. Market percentages and "
            "posting-based conclusions are unavailable."
        )
    elif (
        market.relevant_postings is not None
        and market.relevant_postings < SMALL_SAMPLE_WARNING_THRESHOLD
    ):
        st.warning(
            f"Small retrieved sample: {market.relevant_postings} relevant "
            "posting(s) (fewer than 10). Treat findings as sample-specific, "
            "not market-wide."
        )

    share_columns = st.columns(2)
    share_columns[0].metric(
        "Direct share of relevant sample",
        _format_percent(market.direct_percentage),
    )
    share_columns[1].metric(
        "Adjacent share of relevant sample",
        _format_percent(market.adjacent_percentage),
    )
    if market.duplicate_postings is not None:
        duplicate_columns = st.columns(3)
        duplicate_columns[0].metric(
            "Duplicates removed",
            _format_count(market.duplicate_postings),
        )
        duplicate_columns[1].metric(
            "Duplicate job IDs",
            _format_count(market.duplicate_job_id_count),
        )
        duplicate_columns[2].metric(
            "Duplicate fingerprints",
            _format_count(market.duplicate_fingerprint_count),
        )
    if market.deduplication_methodology:
        st.caption(f"Deduplication: {market.deduplication_methodology}")


def _render_salary_insights(report: Any) -> None:
    salary = report.salary_analysis
    st.subheader("Salary insights")
    has_statistics = all(
        value is not None for value in (salary.median, salary.p25, salary.p75)
    )
    if has_statistics:
        st.caption(f"{salary.currency} per {salary.pay_period}")
        columns = st.columns(3)
        columns[0].metric("Median", _format_salary(salary.median))
        columns[1].metric("P25", _format_salary(salary.p25))
        columns[2].metric("P75", _format_salary(salary.p75))
    else:
        st.info("Comparable salary statistics are unavailable for this sample.")
        columns = st.columns(3)
        columns[0].metric("Median", "Unavailable")
        columns[1].metric("P25", "Unavailable")
        columns[2].metric("P75", "Unavailable")

    st.caption(
        "Salary counts use the direct and adjacent postings analyzed, not "
        "excluded postings."
    )
    salary_columns = st.columns(6)
    salary_columns[0].metric(
        "Total analyzed",
        _format_count(salary.total_postings),
    )
    salary_columns[1].metric(
        "Salary disclosed",
        _format_fraction(
            salary.disclosed_salary_count,
            salary.total_postings,
        ),
    )
    salary_columns[2].metric(
        "Valid salary amounts",
        _format_fraction(
            salary.valid_salary_amount_count,
            salary.total_postings,
        ),
    )
    salary_columns[3].metric(
        "Comparable metadata",
        _format_fraction(
            salary.usable_salary_count,
            salary.total_postings,
        ),
        help=(
            "Postings with valid amounts and explicit supported currency "
            "and pay period."
        ),
    )
    salary_columns[4].metric(
        "Excluded / incomparable",
        _format_fraction(
            salary.excluded_salary_count,
            salary.disclosed_salary_count,
        ),
    )
    salary_columns[5].metric(
        "Without salary disclosure",
        _format_fraction(
            salary.undisclosed_salary_count,
            salary.total_postings,
        ),
    )
    if salary.total_postings == 0:
        st.metric("Salary disclosure rate", "N/A")
        st.info(
            "No relevant postings were available for salary analysis. "
            "The disclosure rate is N/A because the denominator is zero; "
            "zero postings analyzed is different from postings with no "
            "salary disclosure."
        )
    elif salary.salary_disclosure_percentage is not None:
        st.metric(
            "Salary disclosure rate",
            _format_percent(salary.salary_disclosure_percentage),
            help=(
                f"Disclosed salaries divided by all {salary.total_postings} "
                "postings analyzed."
            ),
        )
    else:
        st.metric("Salary disclosure rate", "N/A")
        st.info(
            "The salary disclosure rate is unavailable because the analyzed "
            "posting denominator is not known."
        )
    if salary.undisclosed_salary_count is not None:
        st.caption(
            f"Postings without a salary disclosure: "
            f"{salary.undisclosed_salary_count} of "
            f"{_format_count(salary.total_postings)} analyzed."
        )
    for limitation in salary.limitations:
        st.warning(limitation)


def _skill_rows(skills: list[Any]) -> list[dict[str, Any]]:
    return [
        {
            "Skill": skill.skill_name,
            "Category": skill.skill_category,
            "Postings": skill.posting_count,
            "Frequency": f"{skill.frequency_percentage:.2f}%",
            "Evidence": skill.evidence_count,
        }
        for skill in skills
    ]


def _render_skill_group(label: str, group: Any) -> None:
    st.markdown(f"**{label}** — {group.total_postings_analyzed} postings analyzed")
    technical_skills = [
        skill
        for skill in group.skills
        if skill.skill_category.casefold() != "soft skills"
    ]
    if technical_skills:
        st.caption("Top technical skills in this retrieved sample")
        st.dataframe(
            _skill_rows(technical_skills[:5]),
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("No configured technical skills were identified.")

    for category, skills in group.top_skills_by_category.items():
        if skills:
            with st.expander(category):
                st.dataframe(
                    _skill_rows(skills),
                    hide_index=True,
                    width="stretch",
                )


def _render_skills(report: Any) -> None:
    st.subheader("Skills insights")
    skills_analysis = report.skills_analysis
    if skills_analysis is None:
        st.info("Skills analysis was not available.")
        return

    direct_tab, adjacent_tab = st.tabs(["Direct roles", "Adjacent roles"])
    with direct_tab:
        _render_skill_group("Direct roles", skills_analysis.direct)
    with adjacent_tab:
        _render_skill_group("Adjacent roles", skills_analysis.adjacent)

    for limitation in skills_analysis.limitations:
        st.caption(f"Limitation: {limitation}")


def _render_insights_and_recommendations(report: Any) -> None:
    st.subheader("Evidence-backed insights")
    if not report.insights:
        st.info("No evidence-backed insights were available.")
    for insight in report.insights:
        with st.container(border=True):
            st.markdown(
                f"**{insight.confidence.value} confidence** · "
                f"{insight.evidence_count} evidence postings"
            )
            st.write(insight.description)
            for evidence in insight.supporting_evidence:
                st.caption(
                    f"{evidence.metric}: {evidence.value} "
                    f"(evidence: {evidence.evidence_count})"
                )

    st.subheader("Recommendations")
    recommendations = report.recommendations
    recommendation_groups = (
        ("Recommended job titles", recommendations.recommended_job_titles),
        ("Skills to prioritize", recommendations.skills_to_prioritize),
    )
    has_recommendations = False
    for label, items in recommendation_groups:
        if items:
            has_recommendations = True
            st.markdown(f"**{label}**")
            for item in items:
                st.markdown(
                    f"- **{item.recommendation}** — {item.reason} "
                    f"(evidence: {item.evidence_count})"
                )

    positioning = recommendations.salary_positioning
    if positioning is not None:
        has_recommendations = True
        st.markdown(
            f"**Salary positioning:** {positioning.currency} "
            f"{positioning.lower_bound:,.2f}–{positioning.upper_bound:,.2f} "
            f"per {positioning.pay_period}. {positioning.rationale} "
            f"(evidence: {positioning.evidence_count})"
        )
    if not has_recommendations:
        st.info("No evidence-backed recommendations were available.")


def _render_run_notes(report: Any) -> None:
    notes = report.run_notes
    with st.expander("Run notes, assumptions, and limitations"):
        st.markdown("**Original request**")
        st.write(notes.original_request or "Not supplied")
        if notes.clarification_questions:
            st.markdown("**Clarification questions**")
            for question in notes.clarification_questions:
                st.write(f"- {question}")
        if notes.clarification_answers:
            st.markdown("**Clarification answers**")
            st.json(notes.clarification_answers)
        st.markdown(f"**Search attempts:** {notes.search_attempts or 0}")
        if notes.search_runs:
            st.markdown("**Search runs**")
            st.dataframe(
                [
                    {
                        "Attempt": run.attempt,
                        "Role": run.role_searched or "—",
                        "Location": run.location_searched or "—",
                        "Retrieved": run.retrieved_count,
                        "New unique": run.new_unique_count,
                        "Duplicates": run.duplicate_count,
                        "Duplicate IDs": run.duplicate_job_id_count,
                        "Duplicate fingerprints": (
                            run.duplicate_fingerprint_count
                        ),
                        "Retrieved job IDs": ", ".join(
                            run.retrieved_job_ids
                        ),
                        "Error": _redact_secrets(run.error or ""),
                    }
                    for run in notes.search_runs
                ],
                hide_index=True,
                width="stretch",
            )
        for label, values in (
            ("Assumptions", notes.assumptions),
            ("Limitations", notes.limitations),
            ("Errors", notes.errors),
        ):
            if values:
                st.markdown(f"**{label}**")
                for value in values:
                    safe_value = _redact_secrets(value)
                    if label == "Errors":
                        st.error(safe_value)
                    else:
                        st.write(f"- {safe_value}")


def _render_completed_report(workflow_state: dict[str, Any]) -> None:
    report_data = workflow_state.get("final_report")
    if not report_data:
        st.warning("No validated final report was produced for this run.")
        report_errors = workflow_state.get("report_errors", [])
        if report_errors:
            for error in report_errors:
                st.error(_redact_secrets(str(error)))
        for error in workflow_state.get("errors", []):
            st.error(_redact_secrets(str(error)))
        return

    from schemas.market_report import MarketReport

    try:
        report = MarketReport.model_validate(report_data)
    except ValidationError:
        st.error("The final report failed schema validation and cannot be shown.")
        return

    st.subheader("Executive summary")
    st.markdown(report.executive_summary)
    _render_market_overview(report)
    st.divider()
    _render_salary_insights(report)
    st.divider()
    _render_skills(report)
    st.divider()
    _render_insights_and_recommendations(report)

    st.subheader("Hiring outlook")
    outlook = report.hiring_outlook
    st.markdown(
        f"**{outlook.status.value}** · {outlook.confidence.value} confidence"
        + (" · Provisional" if outlook.provisional else "")
    )
    st.write(outlook.reason)
    for evidence in outlook.supporting_evidence:
        st.caption(
            f"{evidence.metric}: {evidence.value} "
            f"(evidence: {evidence.evidence_count})"
        )

    _render_run_notes(report)

    json_payload, markdown_payload = report_download_payloads(workflow_state)
    download_columns = st.columns(2)
    if json_payload:
        download_columns[0].download_button(
            "Download JSON report",
            data=json_payload,
            file_name="talent-market-report.json",
            mime="application/json",
            width="stretch",
        )
    if markdown_payload:
        download_columns[1].download_button(
            "Download Markdown report",
            data=markdown_payload,
            file_name="talent-market-report.md",
            mime="text/markdown",
            width="stretch",
        )

    search_errors = workflow_state.get("errors", [])
    for error in search_errors:
        st.warning(_redact_secrets(str(error)))


def main() -> None:
    _initialize_session()
    st.markdown('<div class="scout-eyebrow">Joveo · Talent intelligence</div>',
                unsafe_allow_html=True)
    st.title("Talent Market Scout")
    st.caption(
        "Evidence-led market research from retrieved job postings. "
        "Sample statistics are not estimates of the entire labor market."
    )

    _render_research_form()
    if st.session_state.get("workflow_error"):
        st.error(st.session_state["workflow_error"])

    if st.session_state.get("clarification_pending"):
        _render_clarification_form()

    workflow_result = st.session_state.get("workflow_result")
    if workflow_result:
        _render_completed_report(workflow_result)
    elif (
        not st.session_state.get("clarification_pending")
        and not st.session_state.get("workflow_error")
    ):
        st.info(
            "Enter a role and location in the Research request panel to begin."
        )


main()
