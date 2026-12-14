
from typing import Any, TypedDict, Annotated
from langgraph.graph.message import add_messages


class AgentState(TypedDict, total=False):
    original_request: str
    role: str
    location: str
    seniority: str
    work_mode: str
    currency: str
    additional_details: str
    results_per_page: int

    needs_clarification: bool
    clarification_questions: list[str]
    clarification_answers: dict[str, Any]
    assumptions: list[str]

    search_plan: dict[str, Any]
    messages: Annotated[list[Any], add_messages]

    raw_job_postings: list[dict[str, Any]]
    job_postings: list[dict[str, Any]]
    search_runs: list[dict[str, Any]]

    total_jobs_found: int
    retry_count: int
    search_attempts: int

    market_analysis: dict[str, Any]
    salary_analysis: dict[str, Any] | None
    skills_analysis: dict[str, Any] | None
    final_report: dict[str, Any] | None
    json_report: str | None
    markdown_report: str | None
    analysis_errors: list[str]
    report_errors: list[str]
    errors: list[str]

    direct_job_postings: list[dict[str, Any]]
    adjacent_job_postings: list[dict[str, Any]]
    excluded_job_postings: list[dict[str, Any]]
    excluded_job_count: int