from fastapi import APIRouter, HTTPException, status

router = APIRouter(prefix="/api/v1/agents", tags=["agents"])

AGENTS = {
    "general-agent": {
        "id": "general-agent",
        "name": "General Assistant Agent",
        "description": "Answers general, technical, and programming questions.",
        "mode": "general",
    },
    "document-agent": {
        "id": "document-agent",
        "name": "Document Assistant Agent",
        "description": "Answers questions grounded in selected uploaded documents.",
        "mode": "document",
    },
}


@router.get("")
def list_agents():
    return list(AGENTS.values())


@router.get("/{agent_id}")
def get_agent(agent_id: str):
    if agent_id not in AGENTS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
    return AGENTS[agent_id]
