"""Live validation of LangGraph clarification and same-thread resume."""

import json
import os
import sys
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RESULTS_PER_PAGE = 1
ORIGINAL_REQUEST = "Find engineering jobs in India."
CLARIFICATION_ANSWERS = {
    "role": "Data Engineer",
    "location": "Bengaluru, India",
    "seniority": "Entry-level",
    "work_mode": "Any",
    "currency": "INR",
}


def _missing_credentials() -> list[str]:
    missing = []
    if not (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")):
        missing.append("GOOGLE_API_KEY or GEMINI_API_KEY")
    for name in ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"):
        if not os.getenv(name):
            missing.append(name)
    return missing


def _validate_completed_state(result: dict) -> None:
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
            "Resumed state is missing required outputs: "
            + ", ".join(missing)
        )

    report = MarketReport.model_validate(result["final_report"])
    MarketReport.model_validate(json.loads(result["json_report"]))
    if not result["markdown_report"].strip():
        raise RuntimeError("Resumed state contains empty Markdown.")

    run_notes = report.run_notes
    if run_notes.original_request != ORIGINAL_REQUEST:
        raise RuntimeError(
            "Final report did not preserve the original user request."
        )
    for field in ("role", "location", "seniority", "work_mode"):
        if (
            run_notes.clarification_answers.get(field)
            != CLARIFICATION_ANSWERS[field]
        ):
            raise RuntimeError(
                f"Final report did not preserve clarification answer: {field}."
            )
    if not result.get("search_runs"):
        raise RuntimeError("Resumed workflow did not complete a search.")
    if result.get("search_attempts", 0) < 1:
        raise RuntimeError("Resumed workflow has no recorded search attempt.")
    searched_roles = {
        search_run.get("role_searched")
        for search_run in result["search_runs"]
    }
    if searched_roles != {CLARIFICATION_ANSWERS["role"]}:
        raise RuntimeError(
            "Search attempts did not use the clarified job role."
        )
    if result.get("errors"):
        raise RuntimeError(
            "Search completed with reported API/tool errors; inspect the "
            "final report run notes."
        )

    print("\nClarification/resume workflow completed:")
    print(f"  Search attempts: {result['search_attempts']}")
    print(f"  Retrieved postings: {report.market_overview.retrieved_postings}")
    print(f"  Direct postings: {report.market_overview.direct_postings}")
    print(f"  Adjacent postings: {report.market_overview.adjacent_postings}")
    print("  All three analyses: populated")
    print("  Final report: Pydantic validation passed")
    print("  Original request and clarification answers: preserved in run notes")
    print(f"  JSON characters: {len(result['json_report'])}")
    print(f"  Markdown characters: {len(result['markdown_report'])}")


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    missing = _missing_credentials()
    if missing:
        print(
            "Missing required credentials: " + ", ".join(missing),
            file=sys.stderr,
        )
        print(
            "Configure them in the project-root .env file. Values are not "
            "displayed.",
            file=sys.stderr,
        )
        return 2

    sys.path.insert(0, str(PROJECT_ROOT))
    from graph.workflow import build_graph
    from langgraph.types import Command

    app = build_graph()
    thread_id = f"clarification-resume-{uuid4().hex}"
    config = {"configurable": {"thread_id": thread_id}}

    print("Submitting an intentionally ambiguous request.")
    print(f"  Thread ID: {thread_id}")
    print(f"  Results per search attempt: {RESULTS_PER_PAGE}")

    try:
        paused = app.invoke(
            {
                "original_request": ORIGINAL_REQUEST,
                "role": "Engineer",
                "location": "India",
                "currency": "INR",
                "results_per_page": RESULTS_PER_PAGE,
            },
            config=config,
        )
        interrupts = paused.get("__interrupt__", [])
        if not interrupts:
            raise RuntimeError(
                "Graph did not pause for the ambiguous request."
            )

        interrupt_value = getattr(interrupts[0], "value", None)
        if not isinstance(interrupt_value, dict):
            raise RuntimeError(
                "Graph pause did not include structured clarification data."
            )
        questions = interrupt_value.get("questions")
        if not isinstance(questions, list) or not questions:
            raise RuntimeError(
                "Graph pause returned no clarification questions."
            )

        snapshot = app.get_state(config)
        checkpoint_config = snapshot.config.get("configurable", {})
        if checkpoint_config.get("thread_id") != thread_id:
            raise RuntimeError(
                "Paused checkpoint does not match the invocation thread."
            )
        if not checkpoint_config.get("checkpoint_id"):
            raise RuntimeError(
                "Paused workflow did not expose a checkpoint identifier."
            )
        if "clarify" not in snapshot.next:
            raise RuntimeError(
                "Paused checkpoint is not waiting at the clarification node."
            )

        print("Graph paused and returned clarification questions:")
        for question in questions:
            print(f"  - {question}")
        print(
            "  Checkpoint ID: "
            f"{checkpoint_config['checkpoint_id']}"
        )
        print("Resuming with Command(resume=...) on the same thread.")

        # Reuse the same graph/checkpointer and thread configuration. The
        # checkpoint ID is captured above for verification; LangGraph resumes
        # the latest paused checkpoint when invoked with this thread config.
        completed = app.invoke(
            Command(resume=CLARIFICATION_ANSWERS),
            config=config,
        )
        if completed.get("__interrupt__"):
            raise RuntimeError(
                "Graph interrupted again instead of completing the workflow."
            )
        _validate_completed_state(completed)
        print("\nLive clarification/resume validation passed.")
        return 0
    except Exception as error:
        # Do not print exception details: model/provider exceptions can contain
        # request metadata. The type identifies the failure without secrets.
        print(
            "Clarification/resume validation failed: "
            f"{type(error).__name__}. Details omitted.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
