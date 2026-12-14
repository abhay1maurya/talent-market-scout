"""Small adapters for streaming the LangGraph workflow into the dashboard."""

from collections.abc import Callable, Mapping
from typing import Any
from uuid import uuid4


ProgressCallback = Callable[[str], None]


def new_thread_config() -> dict[str, dict[str, str]]:
    """Create an isolated graph thread for a new research request."""

    return {"configurable": {"thread_id": uuid4().hex}}


def run_streamed_graph(
    graph: Any,
    graph_input: Any,
    config: Mapping[str, Any],
    on_progress: ProgressCallback | None = None,
) -> tuple[dict[str, Any], bool, list[str]]:
    """Stream graph progress and return its latest checkpoint state."""

    interrupted = False
    completed_nodes: list[str] = []

    for update in graph.stream(
        graph_input,
        config=dict(config),
        stream_mode="updates",
    ):
        if not isinstance(update, Mapping):
            raise TypeError("Graph progress update must be a mapping.")
        for node_name in update:
            if node_name == "__interrupt__":
                interrupted = True
                continue
            completed_nodes.append(node_name)
            if on_progress is not None:
                on_progress(node_name)

    snapshot = graph.get_state(dict(config))
    return dict(snapshot.values), interrupted, completed_nodes


def report_download_payloads(
    workflow_state: Mapping[str, Any],
) -> tuple[str | None, str | None]:
    """Return existing serialized reports without recalculating report data."""

    json_report = workflow_state.get("json_report")
    markdown_report = workflow_state.get("markdown_report")
    return (
        json_report if isinstance(json_report, str) and json_report else None,
        (
            markdown_report
            if isinstance(markdown_report, str) and markdown_report
            else None
        ),
    )
