import pytest
from langchain_core.messages import AIMessage

from graph import search_nodes
from graph.nodes import search_planning_node
from graph.search_nodes import search_agent_node


class MockToolCallingModel:
    def __init__(self, tool_calls):
        self.response = AIMessage(content="", tool_calls=tool_calls)
        self.messages = None

    def invoke(self, messages):
        self.messages = messages
        return self.response


def tool_call(name="search_jobs", args=None, call_id="search-1"):
    return {
        "name": name,
        "args": args or {
            "role": "Data Analyst",
            "location": "Bangalore",
            "results_per_page": 50,
            "max_days_old": 365,
        },
        "id": call_id,
        "type": "tool_call",
    }


def test_search_agent_bounds_tool_arguments_to_search_plan(monkeypatch):
    model = MockToolCallingModel([tool_call()])
    monkeypatch.setattr(search_nodes, "llm_with_tools", model)

    result = search_agent_node({
        "role": "Data Analyst",
        "search_attempts": 0,
        "search_plan": {
            "location": "Bangalore",
            "seniority": "Any",
            "results_per_page": 4,
        },
    })

    bounded_call = result["messages"][0].tool_calls[0]
    assert bounded_call["args"] == {
        "role": "Data Analyst",
        "location": "Bangalore",
        "results_per_page": 4,
        "max_days_old": 30,
    }
    assert "Results per page: 4" in model.messages[1].content


@pytest.mark.parametrize("attempt", [0, 1, 2])
def test_search_agent_uses_role_from_clarified_request(monkeypatch, attempt):
    model = MockToolCallingModel([tool_call()])
    monkeypatch.setattr(search_nodes, "llm_with_tools", model)

    result = search_agent_node({
        "role": "Data Engineer",
        "search_attempts": attempt,
        "search_plan": {
            "job_titles": ["Data Engineer"],
            "location": "Bengaluru, India",
            "seniority": "Entry-level",
            "results_per_page": 1,
        },
    })

    assert result["messages"][0].tool_calls[0]["args"]["role"] == (
        "Data Engineer"
    )


def test_search_agent_preserves_default_limit_of_50(monkeypatch):
    model = MockToolCallingModel([tool_call()])
    monkeypatch.setattr(search_nodes, "llm_with_tools", model)

    result = search_agent_node({
        "role": "Data Analyst",
        "search_plan": {"location": "Bangalore"},
    })

    assert result["messages"][0].tool_calls[0]["args"]["results_per_page"] == 50


def test_search_agent_rejects_multiple_tool_calls_before_execution(monkeypatch):
    model = MockToolCallingModel([
        tool_call(call_id="search-1"),
        tool_call(call_id="search-2"),
    ])
    monkeypatch.setattr(search_nodes, "llm_with_tools", model)

    with pytest.raises(RuntimeError, match="exactly once"):
        search_agent_node({
            "role": "Data Analyst",
            "search_plan": {
                "location": "Bangalore",
                "results_per_page": 3,
            },
        })


def test_search_agent_rejects_invalid_page_limit(monkeypatch):
    model = MockToolCallingModel([tool_call()])
    monkeypatch.setattr(search_nodes, "llm_with_tools", model)

    with pytest.raises(ValueError, match="must be an integer"):
        search_agent_node({
            "role": "Data Analyst",
            "search_plan": {
                "location": "Bangalore",
                "results_per_page": "5",
            },
        })


@pytest.mark.parametrize(
    ("provided_limit", "expected_limit"),
    [(None, 50), (3, 3), (75, 50), (0, 1)],
)
def test_search_plan_bounds_page_limit(provided_limit, expected_limit):
    state = {"role": "Data Analyst", "location": "Bengaluru"}
    if provided_limit is not None:
        state["results_per_page"] = provided_limit

    plan = search_planning_node(state)["search_plan"]

    assert plan["results_per_page"] == expected_limit


def test_data_analyst_search_plan_uses_distinct_supported_queries():
    plan = search_planning_node({
        "role": "Data Analyst",
        "location": "Bengaluru",
        "results_per_page": 5,
    })["search_plan"]

    assert plan["job_titles"] == [
        "Data Analyst",
        "Business Intelligence Analyst",
        "Reporting Analyst",
    ]


def test_civil_engineer_plan_does_not_inherit_data_analyst_queries():
    plan = search_planning_node({
        "role": "Civil Engineer",
        "location": "Bengaluru",
        "results_per_page": 5,
    })["search_plan"]

    assert plan["job_titles"] == ["Civil Engineer"]


@pytest.mark.parametrize(
    ("attempt", "expected_query"),
    [
        (0, "Data Analyst"),
        (1, "Business Intelligence Analyst"),
        (2, "Reporting Analyst"),
    ],
)
def test_search_agent_selects_planned_query_for_each_attempt(
    monkeypatch,
    attempt,
    expected_query,
):
    model = MockToolCallingModel([tool_call()])
    monkeypatch.setattr(search_nodes, "llm_with_tools", model)

    result = search_agent_node({
        "role": "Data Analyst",
        "search_attempts": attempt,
        "search_plan": {
            "job_titles": [
                "Data Analyst",
                "Business Intelligence Analyst",
                "Reporting Analyst",
            ],
            "location": "Bengaluru",
            "results_per_page": 5,
        },
    })

    assert result["messages"][0].tool_calls[0]["args"]["role"] == (
        expected_query
    )
    assert f"Planned search query: {expected_query}" in (
        model.messages[1].content
    )


def test_search_plan_rejects_non_integer_page_limit():
    with pytest.raises(ValueError, match="must be an integer"):
        search_planning_node({
            "role": "Data Analyst",
            "location": "Bengaluru",
            "results_per_page": "5",
        })
