import json

from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.types import Command

import graph.workflow as workflow
from dashboard_service import run_streamed_graph
from schemas.market_report import MarketReport


def _build_mocked_graph(monkeypatch):
    search_calls = []

    @tool
    def search_jobs(
        role: str,
        location: str,
        results_per_page: int = 50,
        max_days_old: int = 30,
    ) -> str:
        """Return empty synthetic results without contacting an API."""
        search_calls.append((role, location))
        return json.dumps({
            "role": role,
            "location": location,
            "total_matches": 0,
            "retrieved_count": 0,
            "jobs": [],
        })

    def fake_search_agent(state):
        attempt = state.get("search_attempts", 0)
        plan = state.get("search_plan", {})
        planned_titles = plan.get("job_titles", [])
        role = (
            planned_titles[min(attempt, len(planned_titles) - 1)]
            if planned_titles
            else state.get("role", "")
        )
        return {
            "messages": [
                AIMessage(
                    content="",
                    tool_calls=[{
                        "name": "search_jobs",
                        "args": {
                            "role": role,
                            "location": plan.get("location", ""),
                            "results_per_page": plan.get(
                                "results_per_page",
                                50,
                            ),
                            "max_days_old": 30,
                        },
                        "id": f"dashboard-test-search-{attempt}",
                        "type": "tool_call",
                    }],
                )
            ]
        }

    monkeypatch.setattr(workflow, "search_jobs", search_jobs)
    monkeypatch.setattr(workflow, "search_agent_node", fake_search_agent)
    return workflow.build_graph(), search_calls


def test_dashboard_stream_completes_clear_request_with_mocked_search(
    monkeypatch,
):
    graph, search_calls = _build_mocked_graph(monkeypatch)
    config = {"configurable": {"thread_id": "dashboard-clear-stream"}}

    state, interrupted, nodes = run_streamed_graph(
        graph,
        {
            "original_request": "Find Data Analyst jobs in Bengaluru.",
            "role": "Data Analyst",
            "location": "Bengaluru",
            "results_per_page": 1,
        },
        config,
    )

    assert interrupted is False
    assert "analyze" in nodes
    assert "generate_report" in nodes
    assert len(search_calls) == 3
    assert [role for role, _ in search_calls] == [
        "Data Analyst",
        "Business Intelligence Analyst",
        "Reporting Analyst",
    ]
    assert state["market_analysis"]["counts"]["retrieved"] == 0
    assert state["salary_analysis"]["median"] is None
    assert isinstance(
        MarketReport.model_validate(state["final_report"]),
        MarketReport,
    )
    assert state["json_report"]
    assert state["markdown_report"]


def test_dashboard_stream_resumes_clarification_on_same_thread(
    monkeypatch,
):
    graph, search_calls = _build_mocked_graph(monkeypatch)
    config = {"configurable": {"thread_id": "dashboard-resume-stream"}}
    paused_state, interrupted, _ = run_streamed_graph(
        graph,
        {
            "original_request": "Find engineering jobs in India.",
            "role": "Engineer",
            "location": "India",
            "results_per_page": 1,
        },
        config,
    )

    answers = {
        "role": "Data Engineer",
        "location": "Bengaluru, India",
        "seniority": "Entry-level",
        "work_mode": "Any",
        "currency": "INR",
    }
    completed, resumed_interrupt, nodes = run_streamed_graph(
        graph,
        Command(resume=answers),
        config,
    )
    report = MarketReport.model_validate(completed["final_report"])

    assert interrupted is True
    assert paused_state["clarification_questions"]
    assert resumed_interrupt is False
    assert "generate_report" in nodes
    assert len(search_calls) == 1
    assert report.run_notes.original_request == (
        "Find engineering jobs in India."
    )
    assert report.run_notes.clarification_answers == answers
    assert all(role == "Data Engineer" for role, _ in search_calls)
