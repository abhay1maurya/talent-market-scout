"""Run a bounded live smoke test against Gemini, Adzuna, and the graph."""

import argparse
import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MAX_SMOKE_RESULTS_PER_PAGE = 10


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run a real, bounded Talent Market Scout workflow. "
            "This command contacts Gemini and Adzuna."
        )
    )
    parser.add_argument(
        "--role",
        default="Data Analyst",
        help="Requested role (default: Data Analyst).",
    )
    parser.add_argument(
        "--location",
        default="Bengaluru, India",
        help="Target city or region (default: Bengaluru, India).",
    )
    parser.add_argument(
        "--seniority",
        default="Any",
        help="Requested seniority (default: Any).",
    )
    parser.add_argument(
        "--work-mode",
        default="Any",
        help="Requested work mode (default: Any).",
    )
    parser.add_argument(
        "--currency",
        default="INR",
        help="Salary currency preference (default: INR).",
    )
    parser.add_argument(
        "--results-per-page",
        type=int,
        choices=range(1, MAX_SMOKE_RESULTS_PER_PAGE + 1),
        default=5,
        help="Maximum Adzuna results per search attempt (1-10, default: 5).",
    )
    parser.add_argument(
        "--with-clarification",
        action="store_true",
        help="Also test an interrupt and resume on the same thread.",
    )
    return parser.parse_args()


def _check_credentials() -> list[str]:
    missing = []
    if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
        missing.append("GOOGLE_API_KEY or GEMINI_API_KEY")
    for name in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        if not os.getenv(name):
            missing.append(name)
    return missing


def _redact_credentials(message: str) -> str:
    redacted = message
    for name in (
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "ADZUNA_APP_ID",
        "ADZUNA_APP_KEY",
    ):
        secret = os.getenv(name)
        if secret:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


def _validate_result(result: dict, label: str) -> bool:
    from schemas.market_report import MarketReport

    required_outputs = (
        "market_analysis",
        "salary_analysis",
        "skills_analysis",
        "final_report",
        "json_report",
        "markdown_report",
    )
    missing = [
        key for key in required_outputs
        if result.get(key) is None
    ]
    if missing:
        raise RuntimeError(
            f"{label} run is missing required state outputs: "
            + ", ".join(missing)
        )

    report = MarketReport.model_validate(result["final_report"])
    decoded_json = json.loads(result["json_report"])
    MarketReport.model_validate(decoded_json)
    if not result["markdown_report"].strip():
        raise RuntimeError(f"{label} run generated empty Markdown.")

    market = report.market_overview
    salary = report.salary_analysis
    print(f"\n{label} run completed:")
    print(f"  Search attempts: {result.get('search_attempts', 0)}")
    print(f"  Retrieved postings: {market.retrieved_postings}")
    print(f"  Unique postings: {market.unique_postings}")
    print(
        f"  Direct / adjacent / excluded: "
        f"{market.direct_postings} / {market.adjacent_postings} / "
        f"{market.excluded_postings}"
    )
    disclosure_rate = (
        "N/A"
        if salary.total_postings == 0
        or salary.salary_disclosure_percentage is None
        else f"{salary.salary_disclosure_percentage:.2f}%"
    )
    print(f"  Salary postings analyzed: {salary.total_postings}")
    print(f"  Salary disclosures: {salary.disclosed_salary_count}")
    print(f"  Salary usable postings: {salary.usable_salary_count}")
    print(f"  Salary disclosure rate: {disclosure_rate}")
    if salary.total_postings == 0:
        print(
            "  No relevant postings were available for salary analysis; "
            "zero postings analyzed is distinct from zero salary disclosures."
        )
    if salary.median is None:
        print("  Salary statistics: unavailable (see report limitations).")
    else:
        print(
            f"  Salary median: {salary.median} "
            f"{salary.currency} per {salary.pay_period}"
        )
    print("  Final report: Pydantic validation passed")
    print(f"  JSON characters: {len(result['json_report'])}")
    print(f"  Markdown characters: {len(result['markdown_report'])}")

    search_errors = result.get("errors", [])
    pipeline_errors = (
        result.get("analysis_errors", [])
        + result.get("report_errors", [])
    )
    if search_errors:
        print("  Search errors:")
        for error in search_errors:
            print(f"    - {_redact_credentials(str(error))}")
    if pipeline_errors:
        print("  Analysis/report errors:")
        for error in pipeline_errors:
            print(f"    - {_redact_credentials(str(error))}")
    if market.retrieved_postings == 0:
        print("  Note: the completed search returned no postings.")

    return not search_errors and not pipeline_errors


def main() -> int:
    args = _parse_args()
    load_dotenv(PROJECT_ROOT / ".env")

    missing = _check_credentials()
    if missing:
        print(
            "Missing required credentials: " + ", ".join(missing),
            file=sys.stderr,
        )
        print(
            "Add them to the project-root .env file; values are never "
            "displayed.",
            file=sys.stderr,
        )
        return 2

    sys.path.insert(0, str(PROJECT_ROOT))
    from graph.workflow import build_graph

    app = build_graph()
    thread_id = f"live-smoke-{uuid4().hex}"
    config = {"configurable": {"thread_id": thread_id}}
    initial_state = {
        "original_request": (
            f"Find {args.role} job postings in {args.location}. "
            f"Seniority: {args.seniority}. Work mode: {args.work_mode}. "
            f"Salary currency preference: {args.currency}."
        ),
        "role": args.role,
        "location": args.location,
        "seniority": args.seniority,
        "work_mode": args.work_mode,
        "currency": args.currency,
        "results_per_page": args.results_per_page,
    }

    try:
        result = app.invoke(initial_state, config=config)
        smoke_ok = _validate_result(result, "Clear request")

        if args.with_clarification:
            clarification_thread = f"live-clarification-{uuid4().hex}"
            clarification_config = {
                "configurable": {"thread_id": clarification_thread}
            }
            paused = app.invoke(
                {
                    "original_request": (
                        f"Find Analyst postings somewhere in Texas; "
                        f"target {args.location}."
                    ),
                    "role": "Analyst",
                    "location": "Texas",
                    "currency": "INR",
                    "results_per_page": args.results_per_page,
                },
                config=clarification_config,
            )
            if not paused.get("__interrupt__"):
                raise RuntimeError(
                    "The ambiguous request did not pause for clarification."
                )
            print("\nClarification request paused as expected.")

            from langgraph.types import Command

            resumed = app.invoke(
                Command(resume={
                    "role": "Data Analyst",
                    "location": args.location,
                    "currency": "INR",
                }),
                config=clarification_config,
            )
            smoke_ok = (
                _validate_result(resumed, "Clarification/resume")
                and smoke_ok
            )

        if not smoke_ok:
            print(
                "\nSmoke test completed with provider or pipeline errors.",
                file=sys.stderr,
            )
            return 1
        print("\nLive smoke test passed.")
        return 0
    except Exception as error:
        print(
            f"Live smoke test failed: {type(error).__name__}. "
            "Exception details are omitted to avoid exposing sensitive data.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
