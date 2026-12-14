from typing import Any, Callable

from graph.agent_state import AgentState
from analysis.market_analyzer import analyze_market
from analysis.salary_analyzer import analyze_salaries
from analysis.skills_analyzer import analyze_skills
from pydantic import ValidationError

from report.report_generator import (
    generate_report,
    report_to_json,
    report_to_markdown,
)
from schemas.market_report import MarketReport


Analyzer = Callable[..., dict[str, Any]]
ANALYZER_EXCEPTIONS = (
    ArithmeticError,
    AttributeError,
    KeyError,
    TypeError,
    ValueError,
)


def analysis_node(state: AgentState) -> dict[str, Any]:
    """Run each deterministic analyzer once after search is complete."""

    raw_postings = state.get("raw_job_postings", [])
    direct_postings = state.get("direct_job_postings", [])
    adjacent_postings = state.get("adjacent_job_postings", [])
    excluded_postings = state.get("excluded_job_postings", [])
    relevant_postings = direct_postings + adjacent_postings
    errors = list(state.get("analysis_errors", []))

    def run_analyzer(
        name: str,
        analyzer: Analyzer,
        *args: Any,
    ) -> dict[str, Any] | None:
        try:
            return analyzer(*args)
        except ANALYZER_EXCEPTIONS as error:
            errors.append(
                f"{name} analyzer failed: {type(error).__name__}: {error}"
            )
            return None

    market_analysis = run_analyzer(
        "Market",
        analyze_market,
        raw_postings,
        direct_postings,
        adjacent_postings,
        excluded_postings,
    )
    salary_analysis = run_analyzer(
        "Salary",
        analyze_salaries,
        relevant_postings,
    )
    skills_analysis = run_analyzer(
        "Skills",
        analyze_skills,
        direct_postings,
        adjacent_postings,
    )

    return {
        "market_analysis": market_analysis,
        "salary_analysis": salary_analysis,
        "skills_analysis": skills_analysis,
        "analysis_errors": errors,
    }


def report_generation_node(state: AgentState) -> dict[str, Any]:
    """Create and serialize the final report from completed analysis state."""

    errors = list(state.get("errors", []))
    errors.extend(state.get("analysis_errors", []))
    report_errors = list(state.get("report_errors", []))
    run_context = {
        "original_request": state.get("original_request"),
        "role": state.get("role"),
        "location": state.get("location"),
        "clarification_questions": state.get(
            "clarification_questions",
            [],
        ),
        "clarification_answers": state.get("clarification_answers", {}),
        "search_attempts": state.get("search_attempts"),
        "search_runs": state.get("search_runs", []),
        "raw_job_postings": state.get("raw_job_postings", []),
        "direct_job_postings": state.get("direct_job_postings", []),
        "assumptions": state.get("assumptions", []),
        "errors": errors,
    }

    try:
        generated_report = generate_report(
            state.get("market_analysis"),
            state.get("salary_analysis"),
            state.get("skills_analysis"),
            run_context,
        )
        validated_report = MarketReport.model_validate(
            generated_report.model_dump()
        )
        return {
            "final_report": validated_report.model_dump(mode="json"),
            "json_report": report_to_json(validated_report),
            "markdown_report": report_to_markdown(validated_report),
            "report_errors": report_errors,
        }
    except (
        ArithmeticError,
        TypeError,
        ValidationError,
        ValueError,
    ) as error:
        report_errors.append(
            f"Report generation failed: {type(error).__name__}: {error}"
        )
        return {
            "final_report": None,
            "json_report": None,
            "markdown_report": None,
            "report_errors": report_errors,
        }
