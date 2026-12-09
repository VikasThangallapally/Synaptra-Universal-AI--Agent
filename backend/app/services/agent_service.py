from app.agents.orchestrator.graph import agent_graph
from app.core.observability import tracing_callbacks


class AgentService:
    async def run(
        self,
        message: str,
        mode: str = "auto",
        document_ids: list[str] | None = None,
        history: list[dict] | None = None,
    ) -> dict:
        return await agent_graph.ainvoke(
            {
                "message": message,
                "mode": mode,
                "document_ids": document_ids or [],
                "history": history or [],
            },
            config={"callbacks": tracing_callbacks()},
        )
