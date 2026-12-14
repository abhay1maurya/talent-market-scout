from types import SimpleNamespace

from langgraph.types import Command

from dashboard_service import (
    new_thread_config,
    report_download_payloads,
    run_streamed_graph,
)


class MockGraph:
    def __init__(self):
        self.values_by_thread = {}
        self.configs = []
        self.resume_answers = None

    def stream(self, graph_input, config, stream_mode):
        assert stream_mode == "updates"
        thread_id = config["configurable"]["thread_id"]
        self.configs.append(config)

        if isinstance(graph_input, Command):
            self.resume_answers = graph_input.resume
            self.values_by_thread[thread_id] = {
                "role": graph_input.resume["role"],
                "clarification_answers": graph_input.resume,
                "final_report": {
                    "run_notes": {
                        "clarification_answers": graph_input.resume,
                    }
                },
                "json_report": '{"ok": true}',
                "markdown_report": "# Completed",
            }
            yield {"plan_search": {}}
            yield {"search_agent": {}}
            yield {"analyze": {}}
            yield {"generate_report": {}}
            return

        if graph_input.get("role") != "Engineer":
            self.values_by_thread[thread_id] = {
                "market_analysis": {"counts": {"direct": 1}},
                "salary_analysis": {"median": None},
                "skills_analysis": {"direct": {}, "adjacent": {}},
                "final_report": {"market_overview": {"retrieved_postings": 1}},
                "json_report": '{"market_overview": {"retrieved_postings": 1}}',
                "markdown_report": "# Completed",
            }
            yield {"intake": {}}
            yield {"plan_search": {}}
            yield {"search_agent": {}}
            yield {"execute_search": {}}
            yield {"process_results": {}}
            yield {"analyze": {}}
            yield {"generate_report": {}}
            return

        self.values_by_thread[thread_id] = {
            "original_request": graph_input["original_request"],
            "role": graph_input["role"],
            "clarification_questions": [
                "What type of Engineer?",
                "Which city in India?",
            ],
        }
        yield {"intake": {}}
        yield {"__interrupt__": []}

    def get_state(self, config):
        thread_id = config["configurable"]["thread_id"]
        return SimpleNamespace(
            values=self.values_by_thread[thread_id],
            config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_id": "test-checkpoint",
                }
            },
        )


def test_streamed_clear_request_reports_completed_graph_steps():
    graph = MockGraph()
    progress = []
    config = {"configurable": {"thread_id": "clear-test"}}

    state, interrupted, nodes = run_streamed_graph(
        graph,
        {"role": "Data Analyst"},
        config,
        on_progress=progress.append,
    )

    assert interrupted is False
    assert nodes == [
        "intake",
        "plan_search",
        "search_agent",
        "execute_search",
        "process_results",
        "analyze",
        "generate_report",
    ]
    assert progress == nodes
    assert state["final_report"]["market_overview"]["retrieved_postings"] == 1


def test_streamed_clarification_resume_keeps_same_thread_config():
    graph = MockGraph()
    config = {"configurable": {"thread_id": "clarification-test"}}
    paused_state, interrupted, _ = run_streamed_graph(
        graph,
        {
            "original_request": "Find engineering jobs in India.",
            "role": "Engineer",
        },
        config,
    )
    answers = {
        "role": "Data Engineer",
        "location": "Bengaluru, India",
        "seniority": "Entry-level",
        "work_mode": "Any",
    }
    completed_state, resumed_interrupt, nodes = run_streamed_graph(
        graph,
        Command(resume=answers),
        config,
    )

    assert interrupted is True
    assert paused_state["clarification_questions"]
    assert resumed_interrupt is False
    assert nodes == ["plan_search", "search_agent", "analyze", "generate_report"]
    assert graph.configs[0]["configurable"]["thread_id"] == (
        graph.configs[1]["configurable"]["thread_id"]
    )
    assert graph.resume_answers == answers
    assert completed_state["clarification_answers"] == answers


def test_download_payloads_use_existing_serialized_report_values():
    result = {
        "json_report": '{"market_overview": {"retrieved_postings": 0}}',
        "markdown_report": "# Talent Market Scout Report",
    }

    assert report_download_payloads(result) == (
        result["json_report"],
        result["markdown_report"],
    )
    assert report_download_payloads({}) == (None, None)


def test_new_research_requests_receive_distinct_graph_threads():
    first = new_thread_config()
    second = new_thread_config()

    assert first["configurable"]["thread_id"]
    assert second["configurable"]["thread_id"]
    assert first["configurable"]["thread_id"] != (
        second["configurable"]["thread_id"]
    )
