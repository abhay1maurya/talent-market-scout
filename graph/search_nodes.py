
import os
import json

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage

from graph.agent_state import AgentState
from tools.adzuna import search_jobs
from tools.job_processing import process_jobs

load_dotenv()

llm = ChatGoogleGenerativeAI(
    model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
)

llm_with_tools = llm.bind_tools([search_jobs])

def search_agent_node(state: AgentState) -> dict:
    """Ask Gemini to call Adzuna using the query for this attempt."""

    plan = state.get("search_plan", {})
    attempt = state.get("search_attempts", 0)
    planned_titles = plan.get("job_titles", [])
    if not isinstance(planned_titles, list):
        raise TypeError("search_plan.job_titles must be a list.")
    search_role = (
        planned_titles[min(attempt, len(planned_titles) - 1)]
        if planned_titles
        else state.get("role", "")
    )
    if not isinstance(search_role, str) or not search_role.strip():
        raise ValueError("A job role is required for the search.")

    location = plan.get("location", state.get("location", ""))
    seniority = plan.get("seniority", "Any")
    results_per_page = plan.get("results_per_page", 50)
    if not isinstance(results_per_page, int) or isinstance(results_per_page, bool):
        raise ValueError("search_plan.results_per_page must be an integer.")
    results_per_page = max(1, min(results_per_page, 50))

    system_prompt = """
You are a talent market research agent.

You must call the search_jobs tool exactly once.
Do not answer with a normal text response.
Do not invent job postings.

Use the planned search query and exact location provided in the search plan.
Use the requested posting age and result limit.
Do not replace the planned search query with another term.
"""

    human_prompt = f"""
Search for job postings using these exact parameters:

Planned search query: {search_role}
Location: {location}
Results per page: {results_per_page}
Maximum posting age: 30 days

Original hiring role: {state.get("role", "")}
Requested seniority: {seniority}

Original hiring role: {state.get("role", "")}
This is planned search query {min(attempt + 1, len(planned_titles))} of
{max(1, len(planned_titles))}, and total attempt {attempt + 1} of 3.
"""

    # Deliberately use a fresh model conversation for each search.
    # Previous tool-call messages remain in graph state but are not
    # passed back to Gemini.
    response = llm_with_tools.invoke([
        SystemMessage(content=system_prompt),
        HumanMessage(content=human_prompt)
    ])

    if not response.tool_calls:
        raise RuntimeError(
            "Gemini did not call the required search_jobs tool."
        )

    if len(response.tool_calls) != 1:
        raise RuntimeError(
            "Gemini must call the search_jobs tool exactly once per attempt."
        )

    tool_call = response.tool_calls[0]
    if tool_call.get("name") != "search_jobs":
        raise RuntimeError(
            "Gemini selected an unexpected tool for the job search."
        )
    arguments = tool_call.get("args")
    if not isinstance(arguments, dict):
        raise RuntimeError(
            "Gemini returned invalid arguments for the search_jobs tool."
        )

    bounded_tool_call = {
        **tool_call,
        "args": {
            **arguments,
            "role": search_role,
            "location": location,
            "results_per_page": results_per_page,
            "max_days_old": 30,
        },
    }
    response = response.model_copy(
        update={"tool_calls": [bounded_tool_call]}
    )

    return {"messages": [response]}


def process_search_results_node(state: AgentState) -> dict:
    """Process the latest Adzuna tool response."""

    messages = state.get("messages", [])

    tool_message = next(
        (
            message for message in reversed(messages)
            if isinstance(message, ToolMessage)
        ),
        None
    )

    if tool_message is None:
        search_attempts = state.get("search_attempts", 0) + 1
        error = "No Adzuna tool response was found."
        return {
            "search_attempts": search_attempts,
            "retry_count": max(0, search_attempts - 1),
            "search_runs": state.get("search_runs", []) + [{
                "attempt": search_attempts,
                "role_searched": None,
                "location_searched": None,
                "api_total_matches": 0,
                "retrieved_count": 0,
                "error": error,
            }],
            "errors": state.get("errors", []) + [error],
        }

    try:
        data = json.loads(tool_message.content)
    except (TypeError, ValueError):
        data = {
            "error": "Could not parse Adzuna tool response.",
            "jobs": []
        }

    search_attempts = state.get("search_attempts", 0) + 1
    new_jobs = data.get("jobs", [])
    search_query = data.get("role")
    tagged_new_jobs = [
        {
            **job,
            "search_provenance": {
                "attempt": search_attempts,
                "query": search_query,
            },
        }
        for job in new_jobs
    ]
    previous_raw_jobs = state.get("raw_job_postings", [])
    raw_jobs = previous_raw_jobs + tagged_new_jobs

    previous_processed = process_jobs(
        previous_raw_jobs,
        state.get("role", ""),
    )
    processed = process_jobs(raw_jobs, state.get("role", ""))
    new_unique_jobs = processed["unique_jobs"][
        previous_processed["unique_count"]:
    ]
    previous_duplicate_counts = {
        name: previous_processed[name]
        for name in (
            "duplicate_count",
            "duplicate_job_id_count",
            "duplicate_fingerprint_count",
        )
    }

    search_run = {
        "attempt": search_attempts,
        "role_searched": search_query,
        "location_searched": data.get("location"),
        "api_total_matches": data.get("total_matches", 0),
        "retrieved_count": len(new_jobs),
        "new_unique_count": len(new_unique_jobs),
        "duplicate_count": (
            processed["duplicate_count"]
            - previous_duplicate_counts["duplicate_count"]
        ),
        "duplicate_job_id_count": (
            processed["duplicate_job_id_count"]
            - previous_duplicate_counts["duplicate_job_id_count"]
        ),
        "duplicate_fingerprint_count": (
            processed["duplicate_fingerprint_count"]
            - previous_duplicate_counts["duplicate_fingerprint_count"]
        ),
        "retrieved_job_ids": [
            str(job["job_id"])
            for job in new_jobs
            if job.get("job_id") not in (None, "")
        ],
        "new_unique_job_ids": [
            str(job["job_id"])
            for job in new_unique_jobs
            if job.get("job_id") not in (None, "")
        ],
        "error": data.get("error")
    }

    errors = state.get("errors", [])

    if data.get("error"):
        errors = errors + [data["error"]]

    return {
        "raw_job_postings": raw_jobs,
        "job_postings": processed["jobs"],
        "direct_job_postings": processed["direct_jobs"],
        "adjacent_job_postings": processed["adjacent_jobs"],
        "excluded_job_postings": processed["excluded_jobs"],
        "excluded_job_count": processed["excluded_count"],
        "search_attempts": search_attempts,
        "retry_count": max(0, search_attempts - 1),
        "search_runs": state.get("search_runs", []) + [search_run],
        "total_jobs_found": processed["direct_count"],
        "errors": errors
    }


def route_after_search_agent(state: AgentState) -> str:
    messages = state.get("messages", [])

    if messages and getattr(messages[-1], "tool_calls", None):
        return "execute_search"

    return "finish"


def route_after_processing(state: AgentState) -> str:
    attempts = state.get("search_attempts", 0)
    search_runs = state.get("search_runs", [])
    latest_run = search_runs[-1] if search_runs else {}
    planned_titles = state.get("search_plan", {}).get("job_titles", [])

    if attempts < min(len(planned_titles), 3):
        return "retry"
    if latest_run.get("error") and attempts < 3:
        return "retry"

    return "finish"
