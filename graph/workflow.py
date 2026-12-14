
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode

from graph.agent_state import AgentState
from graph.nodes import (
    intake_node,
    clarification_node,
    search_planning_node
)
from graph.analysis_nodes import analysis_node, report_generation_node
from graph.search_nodes import (
    search_agent_node,
    process_search_results_node,
    route_after_search_agent,
    route_after_processing
)
from tools.adzuna import search_jobs


def route_after_intake(state: AgentState) -> str:
    if state.get("needs_clarification", False):
        return "clarify"
    return "plan"


def build_graph():
    builder = StateGraph(AgentState)

    builder.add_node("intake", intake_node)
    builder.add_node("clarify", clarification_node)
    builder.add_node("plan_search", search_planning_node)

    builder.add_node("search_agent", search_agent_node)
    builder.add_node("execute_search", ToolNode([search_jobs]))
    builder.add_node("process_results", process_search_results_node)
    builder.add_node("analyze", analysis_node)
    builder.add_node("generate_report", report_generation_node)

    builder.add_edge(START, "intake")

    builder.add_conditional_edges(
        "intake",
        route_after_intake,
        {
            "clarify": "clarify",
            "plan": "plan_search"
        }
    )

    builder.add_edge("clarify", "plan_search")
    builder.add_edge("plan_search", "search_agent")

    builder.add_conditional_edges(
        "search_agent",
        route_after_search_agent,
        {
            "execute_search": "execute_search",
            "finish": "analyze"
        }
    )

    builder.add_edge("execute_search", "process_results")

    builder.add_conditional_edges(
        "process_results",
        route_after_processing,
        {
            "retry": "search_agent",
            "finish": "analyze"
        }
    )

    builder.add_edge("analyze", "generate_report")
    builder.add_edge("generate_report", END)

    checkpointer = MemorySaver()

    return builder.compile(checkpointer=checkpointer)
