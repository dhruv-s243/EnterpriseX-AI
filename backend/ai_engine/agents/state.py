from typing import Any, TypedDict


class EnterpriseAgentState(TypedDict, total=False):
    """Typed shared state passed across LangGraph specialized enterprise agents."""

    request_id: str
    conversation_id: str
    user_id: str
    user_email: str
    user_role: str
    user_query: str

    intent: str
    route_plan: list[str]

    sap_data: dict[str, Any]
    rag_results: dict[str, Any]
    ml_results: dict[str, Any]
    analytics_results: dict[str, Any]
    maintenance_recommendation: dict[str, Any]
    validation_result: dict[str, Any]
    report_artifact: dict[str, Any]

    approval_required: bool
    approval_request_payload: dict[str, Any]

    execution_trace: list[dict[str, Any]]
    retry_counts: dict[str, int]
    errors: list[str]

    llm_provider: str
    llm_model: str
    final_answer: str
    citations: list[dict[str, Any]]
    status: str
