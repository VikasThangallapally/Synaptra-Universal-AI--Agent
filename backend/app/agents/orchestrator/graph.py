from langgraph.graph import END, StateGraph

from app.agents.orchestrator.nodes import route_request, understand_request
from app.agents.orchestrator.state import AgentState


def build_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("understand", understand_request)
    graph.add_node("execute", route_request)
    graph.set_entry_point("understand")
    graph.add_edge("understand", "execute")
    graph.add_edge("execute", END)
    return graph.compile()


agent_graph = build_agent_graph()
