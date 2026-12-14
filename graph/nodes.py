
from langgraph.types import interrupt

from graph.agent_state import AgentState
from tools.job_processing import search_terms_for_role


# Roles that need more specific information
AMBIGUOUS_ROLES = {
    "engineer",
    "developer",
    "analyst",
    "designer",
    "manager",
}


def intake_node(state: AgentState) -> dict:

    role = state.get("role", "").strip()
    location = state.get("location", "").strip()
    original_request = state.get("original_request", "").strip()
    if not original_request:
        request_fields = (
            ("role", role),
            ("location", location),
            ("seniority", state.get("seniority", "")),
            ("work mode", state.get("work_mode", "")),
            ("currency", state.get("currency", "")),
            ("additional details", state.get("additional_details", "")),
        )
        original_request = "; ".join(
            f"{name}: {value}"
            for name, value in request_fields
            if value
        ) or "No structured hiring request was supplied."

    questions = []

    # Check role
    if not role:
        questions.append(
            "What job role are you hiring for?"
        )
    elif role.lower() in AMBIGUOUS_ROLES:
        questions.append(
            f"What type of {role} are you hiring? "
            "For example, Software Engineer, "
            "Civil Engineer or Mechanical Engineer."
        )

    # Check location
    if not location:
        questions.append(
            "Which city or region should we target?"
        )
    elif location.lower() in {
        "texas",
        "california",
        "uttar pradesh",
        "india",
    }:
        questions.append(
            f"Should we search across all of {location}, "
            "or focus on a particular city?"
        )

    return {
        "original_request": original_request,
        "needs_clarification": bool(questions),
        "clarification_questions": questions,
    }


def clarification_node(state: AgentState) -> dict:

    # Pause execution and wait for user input.
    answers = interrupt({
        "message": "Please clarify your hiring request.",
        "questions": state.get(
            "clarification_questions", []
        ),
    })

    if not isinstance(answers, dict):
        raise ValueError(
            "Clarification answers must be a dictionary."
        )

    # Merge human answers into the existing state.
    updates = {}

    for field in (
        "role",
        "location",
        "seniority",
        "work_mode",
        "currency",
        "additional_details",
    ):
        if answers.get(field):
            updates[field] = answers[field]

    return {
        **updates,
        "clarification_answers": answers,
        "needs_clarification": False,
    }


def search_planning_node(state: AgentState) -> dict:

    role = state.get("role", "")
    location = state.get("location", "")
    results_per_page = state.get("results_per_page", 50)
    if not isinstance(results_per_page, int) or isinstance(results_per_page, bool):
        raise ValueError("results_per_page must be an integer.")
    results_per_page = max(1, min(results_per_page, 50))

    plan = {
        "job_titles": search_terms_for_role(role),
        "location": location,
        "seniority": state.get("seniority", "Any"),
        "work_mode": state.get("work_mode", "Any"),
        "currency": state.get("currency", "INR"),
        "target_postings": 50,
        "results_per_page": results_per_page,
        "date_range": "Last 30 days",
    }

    print("\nSEARCH PLAN CREATED")
    print(plan)

    return {
        "search_plan": plan,
        "retry_count": 0,
        "search_attempts": 0,
        "raw_job_postings": [],
        "job_postings": [],
        "direct_job_postings": [],
        "adjacent_job_postings": [],
        "excluded_job_postings": [],
        "excluded_job_count": 0,
        "search_runs": [],
        "market_analysis": {},
        "salary_analysis": None,
        "skills_analysis": None,
        "final_report": None,
        "json_report": None,
        "markdown_report": None,
        "analysis_errors": [],
        "report_errors": [],
        "errors": [],
        "messages": []
    }