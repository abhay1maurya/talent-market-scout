import json

from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.types import Command

import graph.workflow as workflow
from schemas.market_report import MarketReport
from graph.search_nodes import process_search_results_node


def make_jobs(direct_count=18, adjacent_count=2):
    jobs = []
    for index in range(direct_count + adjacent_count):
        if index < direct_count:
            title = "Data Analyst"
        else:
            title = "Reporting Analyst"
        jobs.append({
            "job_id": str(index + 1),
            "title": title,
            "company": f"Company {index + 1}",
            "location": "Austin, Texas",
            "description": "Python, SQL, and Tableau.",
            "salary_min": 80000 + index * 1000,
            "salary_max": 100000 + index * 1000,
            "currency": "INR",
            "pay_period": "annual",
        })
    return jobs


def make_test_app(monkeypatch, jobs=None, error=None, on_analyze=None):
    response_jobs = jobs or []
    calls = []

    @tool
    def search_jobs(
        role: str,
        location: str,
        results_per_page: int = 50,
        max_days_old: int = 30,
    ) -> str:
        """Return synthetic job search data for graph integration tests."""
        query_jobs = (
            response_jobs.get(role, [])
            if isinstance(response_jobs, dict)
            else response_jobs
        )
        calls.append({
            "role": role,
            "location": location,
            "results_per_page": results_per_page,
            "max_days_old": max_days_old,
        })
        data = {
            "role": role,
            "location": location,
            "total_matches": len(query_jobs),
            "retrieved_count": len(query_jobs),
            "jobs": query_jobs,
        }
        if error:
            data["error"] = error
            data["jobs"] = []
            data["retrieved_count"] = 0
        return json.dumps(data)

    def fake_search_agent(state):
        attempt = state.get("search_attempts", 0)
        planned_titles = state.get("search_plan", {}).get("job_titles", [])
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
                            "location": state.get("location", ""),
                            "results_per_page": 50,
                            "max_days_old": 30,
                        },
                        "id": f"test-search-{attempt}",
                        "type": "tool_call",
                    }],
                )
            ]
        }

    if on_analyze is not None:
        original_analysis_node = workflow.analysis_node

        def recording_analysis_node(state):
            on_analyze(state)
            return original_analysis_node(state)

        monkeypatch.setattr(
            workflow,
            "analysis_node",
            recording_analysis_node,
        )

    monkeypatch.setattr(workflow, "search_jobs", search_jobs)
    monkeypatch.setattr(workflow, "search_agent_node", fake_search_agent)
    return workflow.build_graph(), calls


def invoke_clear_request(app, thread_id="graph-clear"):
    return app.invoke(
        {
            "original_request": "Hire data analysts in Austin, Texas.",
            "role": "Data Analyst",
            "location": "Austin, Texas",
            "currency": "INR",
        },
        config={"configurable": {"thread_id": thread_id}},
    )


def test_clear_request_runs_search_analysis_and_report_without_interrupt(
    monkeypatch,
):
    app, calls = make_test_app(monkeypatch, make_jobs())

    result = invoke_clear_request(app)

    assert "__interrupt__" not in result
    assert len(calls) == 3
    assert result["market_analysis"]["counts"]["direct"] == 18
    assert result["market_analysis"]["counts"]["adjacent"] == 2
    assert result["market_analysis"]["counts"]["unclassified"] == 0
    assert [call["role"] for call in calls] == [
        "Data Analyst",
        "Business Intelligence Analyst",
        "Reporting Analyst",
    ]
    assert [run["new_unique_count"] for run in result["search_runs"]] == [
        20,
        0,
        0,
    ]
    assert [run["duplicate_job_id_count"] for run in result["search_runs"]] == [
        0,
        20,
        20,
    ]
    report_runs = json.loads(result["json_report"])["run_notes"]["search_runs"]
    assert report_runs[1]["retrieved_job_ids"] == [
        str(index + 1) for index in range(20)
    ]
    assert report_runs[1]["new_unique_job_ids"] == []
    assert result["raw_job_postings"][0]["search_provenance"] == {
        "attempt": 1,
        "query": "Data Analyst",
    }
    assert result["salary_analysis"]["usable_salary_count"] == 20
    assert result["skills_analysis"]["direct"]["total_postings_analyzed"] == 18
    assert isinstance(MarketReport.model_validate(result["final_report"]), MarketReport)
    assert json.loads(result["json_report"])["market_overview"]["direct_postings"] == 18
    assert "## Skills Analysis" in result["markdown_report"]


def test_ambiguous_request_pauses_and_resumes_on_same_thread(monkeypatch):
    app, calls = make_test_app(monkeypatch, make_jobs())
    config = {"configurable": {"thread_id": "graph-ambiguous-resume"}}

    paused = app.invoke(
        {
            "role": "Analyst",
            "location": "Texas",
            "currency": "USD",
        },
        config=config,
    )

    assert paused.get("__interrupt__")
    assert calls == []

    completed = app.invoke(
        Command(resume={
            "role": "Data Analyst",
            "location": "Austin, Texas",
            "currency": "USD",
        }),
        config=config,
    )

    assert "__interrupt__" not in completed
    assert completed["clarification_answers"]["location"] == "Austin, Texas"
    assert completed["final_report"]["run_notes"]["original_request"].startswith(
        "role: Analyst; location: Texas"
    )
    assert len(calls) == 3
    assert [call["role"] for call in calls] == [
        "Data Analyst",
        "Business Intelligence Analyst",
        "Reporting Analyst",
    ]


def test_successful_search_expands_queries_and_deduplicates_overlapping_results(
    monkeypatch,
):
    analysis_attempts = []
    app, calls = make_test_app(
        monkeypatch,
        jobs=[{
            "job_id": "excluded",
            "title": "Software Engineer",
            "company": "Example",
            "location": "Austin",
        }],
        on_analyze=lambda state: analysis_attempts.append(
            state.get("search_attempts")
        ),
    )

    result = invoke_clear_request(app, "graph-zero-results")

    assert len(calls) == 3
    assert [call["role"] for call in calls] == [
        "Data Analyst",
        "Business Intelligence Analyst",
        "Reporting Analyst",
    ]
    assert result["search_attempts"] == 3
    assert result["retry_count"] == 2
    assert analysis_attempts == [3]
    assert len(result["raw_job_postings"]) == 3
    assert result["market_analysis"]["counts"]["unique"] == 1
    assert result["market_analysis"]["counts"]["duplicate_count"] == 2
    assert result["market_analysis"]["counts"]["direct"] == 0
    assert result["market_analysis"]["counts"]["adjacent"] == 0
    assert result["final_report"]["market_overview"]["retrieved_postings"] == 3
    assert isinstance(MarketReport.model_validate(result["final_report"]), MarketReport)


def test_search_failures_are_reported_after_maximum_attempts(monkeypatch):
    app, calls = make_test_app(
        monkeypatch,
        error="Mocked Adzuna timeout.",
    )

    result = invoke_clear_request(app, "graph-search-errors")

    assert len(calls) == 3
    assert result["search_attempts"] == 3
    assert len(result["final_report"]["run_notes"]["errors"]) == 3
    assert all(
        "Mocked Adzuna timeout." in error_message
        for error_message in result["final_report"]["run_notes"]["errors"]
    )
    assert all(
        search_run["error"] == "Mocked Adzuna timeout."
        for search_run in result["final_report"]["run_notes"]["search_runs"]
    )


def test_search_attempt_reports_fingerprint_overlap_and_source_ids():
    first_job = {
        "job_id": "source-1",
        "title": "Data Analyst",
        "company": "Example",
        "location": "Bengaluru",
        "description": "Python and SQL",
    }
    second_job = {
        **first_job,
        "job_id": "source-2",
    }
    base_state = {
        "role": "Data Analyst",
        "search_plan": {
            "job_titles": ["Data Analyst", "Reporting Analyst"],
        },
        "search_attempts": 0,
        "retry_count": 0,
        "search_runs": [],
        "raw_job_postings": [],
        "errors": [],
    }
    first_result = process_search_results_node({
        **base_state,
        "messages": [ToolMessage(
            content=json.dumps({
                "role": "Data Analyst",
                "location": "Bengaluru",
                "retrieved_count": 1,
                "jobs": [first_job],
            }),
            tool_call_id="first",
        )],
    })
    second_result = process_search_results_node({
        **base_state,
        **first_result,
        "messages": [ToolMessage(
            content=json.dumps({
                "role": "Reporting Analyst",
                "location": "Bengaluru",
                "retrieved_count": 1,
                "jobs": [second_job],
            }),
            tool_call_id="second",
        )],
    })

    second_run = second_result["search_runs"][1]
    assert second_run["retrieved_job_ids"] == ["source-2"]
    assert second_run["new_unique_job_ids"] == []
    assert second_run["new_unique_count"] == 0
    assert second_run["duplicate_count"] == 1
    assert second_run["duplicate_job_id_count"] == 0
    assert second_run["duplicate_fingerprint_count"] == 1
    assert second_result["raw_job_postings"][1]["search_provenance"] == {
        "attempt": 2,
        "query": "Reporting Analyst",
    }


def test_consecutive_requests_use_isolated_threads_and_fresh_state(
    monkeypatch,
):
    jobs_by_query = {
        "Data Analyst": [{
            "job_id": "analyst-1",
            "title": "Data Analyst",
            "company": "Analyst Co",
            "location": "Bengaluru",
            "description": "Python and SQL",
        }],
        "Business Intelligence Analyst": [{
            "job_id": "bi-1",
            "title": "Business Intelligence Analyst",
            "company": "BI Co",
            "location": "Bengaluru",
            "description": "SQL and Tableau",
        }],
        "Reporting Analyst": [{
            "job_id": "reporting-1",
            "title": "Reporting Analyst",
            "company": "Reporting Co",
            "location": "Bengaluru",
            "description": "Excel and Tableau",
        }],
        "Civil Engineer": [{
            "job_id": "civil-1",
            "title": "Civil Engineer",
            "company": "Civil Co",
            "location": "Chennai",
            "description": "Structural design",
        }],
    }
    app, calls = make_test_app(monkeypatch, jobs=jobs_by_query)
    analyst_config = {"configurable": {"thread_id": "isolation-analyst"}}
    civil_config = {"configurable": {"thread_id": "isolation-civil"}}

    paused = app.invoke(
        {
            "original_request": "Find engineering jobs in India.",
            "role": "Engineer",
            "location": "India",
        },
        config=analyst_config,
    )
    analyst_result = app.invoke(
        Command(resume={
            "role": "Data Analyst",
            "location": "Bengaluru",
        }),
        config=analyst_config,
    )
    civil_result = app.invoke(
        {
            "original_request": "Find Civil Engineer jobs in Chennai.",
            "role": "Civil Engineer",
            "location": "Chennai",
        },
        config=civil_config,
    )

    assert paused.get("__interrupt__")
    assert [call["role"] for call in calls] == [
        "Data Analyst",
        "Business Intelligence Analyst",
        "Reporting Analyst",
        "Civil Engineer",
    ]
    assert {job["job_id"] for job in analyst_result["raw_job_postings"]} == {
        "analyst-1",
        "bi-1",
        "reporting-1",
    }
    assert {job["job_id"] for job in civil_result["raw_job_postings"]} == {
        "civil-1",
    }
    assert civil_result["role"] == "Civil Engineer"
    assert civil_result["location"] == "Chennai"
    assert civil_result.get("clarification_answers", {}) == {}
    assert civil_result["final_report"]["run_notes"]["clarification_answers"] == {}
    assert analyst_result["final_report"]["run_notes"]["clarification_answers"] == {
        "role": "Data Analyst",
        "location": "Bengaluru",
    }
    assert app.get_state(analyst_config).values["role"] == "Data Analyst"
    assert app.get_state(civil_config).values["role"] == "Civil Engineer"


def test_missing_tool_response_is_counted_and_still_reaches_report():
    from graph.search_nodes import process_search_results_node

    state = {
        "search_attempts": 2,
        "retry_count": 1,
        "search_runs": [],
        "errors": [],
        "messages": [],
    }

    result = process_search_results_node(state)

    assert result["search_attempts"] == 3
    assert result["retry_count"] == 2
    assert result["search_runs"][0]["error"] == (
        "No Adzuna tool response was found."
    )
