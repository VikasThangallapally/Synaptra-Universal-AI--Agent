from app.agents.general_agent.agent import GeneralAgent
from app.agents.orchestrator.routing import determine_intent
from app.config import get_settings
from app.rag.generation import generate_web_answer
from app.tools.calculator import calculate_expression
from app.tools.web_search import web_search


general_agent = GeneralAgent()


async def understand_request(state: dict) -> dict:
    settings = get_settings()
    intent = determine_intent(
        state["message"],
        state.get("mode", "auto"),
        state.get("document_ids"),
        settings.web_search_enabled,
    )
    return {**state, "intent": intent}


async def route_request(state: dict) -> dict:
    intent = state["intent"]
    if intent == "general":
        response = await general_agent.run(state["message"], state.get("history"))
        sources = []
        execution_status = "completed"
    elif intent == "calculation":
        result = calculate_expression(state["message"])
        response = result if isinstance(result, str) else str(result)
        sources = []
        execution_status = "completed"
    elif intent == "web_search":
        search_result = web_search(state["message"])
        if "error" in search_result:
            response = "Web search could not be completed. Please try again later."
            sources = []
            execution_status = "failed"
        else:
            sources = search_result["results"]
            response = await generate_web_answer(state["message"], sources)
            execution_status = "completed"
    elif intent == "web_search_disabled":
        response = "Web search is disabled, so I cannot verify current information."
        sources = []
        execution_status = "failed"
    else:
        response = "Document-specific analysis is not yet available for the selected documents."
        sources = []
        execution_status = "failed"
    return {
        **state,
        "response": response,
        "sources": sources,
        "execution_status": execution_status,
    }
