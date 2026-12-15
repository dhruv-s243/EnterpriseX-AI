import uuid

from langgraph.graph import END, StateGraph

from .nodes import make_agent_nodes
from .state import EnterpriseAgentState


def _route_after_intent(state: EnterpriseAgentState) -> str:
    intent = state.get("intent", "GENERAL_COPILOT")
    if intent == "KNOWLEDGE_QA":
        return "rag_only"
    return "sap_first"


def _route_after_rag(state: EnterpriseAgentState) -> str:
    intent = state.get("intent", "GENERAL_COPILOT")
    if intent == "KNOWLEDGE_QA":
        return "to_validation"
    if intent == "INVENTORY_CHECK":
        return "to_analytics"
    return "to_ml"


def _route_after_analytics(state: EnterpriseAgentState) -> str:
    intent = state.get("intent", "GENERAL_COPILOT")
    if intent == "INVENTORY_CHECK":
        return "to_validation"
    return "to_maintenance"


def build_enterprise_graph(user):
    """Compile the LangGraph multi-agent StateGraph with typed state and conditional routing."""
    nodes = make_agent_nodes(user)
    graph = StateGraph(EnterpriseAgentState)

    for name, fn in nodes.items():
        graph.add_node(name, fn)

    graph.set_entry_point("intent_router")

    graph.add_conditional_edges(
        "intent_router",
        _route_after_intent,
        {
            "rag_only": "rag_agent",
            "sap_first": "sap_agent",
        },
    )
    graph.add_edge("sap_agent", "rag_agent")
    graph.add_conditional_edges(
        "rag_agent",
        _route_after_rag,
        {
            "to_validation": "validation_agent",
            "to_analytics": "analytics_agent",
            "to_ml": "ml_agent",
        },
    )
    graph.add_edge("ml_agent", "analytics_agent")
    graph.add_conditional_edges(
        "analytics_agent",
        _route_after_analytics,
        {
            "to_validation": "validation_agent",
            "to_maintenance": "maintenance_agent",
        },
    )
    graph.add_edge("maintenance_agent", "validation_agent")
    graph.add_edge("validation_agent", "reporting_agent")
    graph.add_edge("reporting_agent", END)

    return graph.compile()


def run_enterprise_agent_graph(
    *,
    user,
    query: str,
    conversation_id: str = "",
) -> EnterpriseAgentState:
    """Execute the compiled LangGraph multi-agent pipeline for a user query."""
    compiled = build_enterprise_graph(user)
    initial_state: EnterpriseAgentState = {
        "request_id": str(uuid.uuid4()),
        "conversation_id": conversation_id,
        "user_id": str(user.id),
        "user_email": user.email,
        "user_role": user.role,
        "user_query": query,
        "execution_trace": [],
        "retry_counts": {},
        "errors": [],
        "citations": [],
        "approval_required": False,
        "status": "RUNNING",
    }
    return compiled.invoke(initial_state)
