from fastapi import APIRouter, Depends
from pymongo.database import Database

from app.core.authentication import get_current_user
from app.database.mongo import get_db
from app.database.records import User

router = APIRouter(prefix="/api/v1/usage", tags=["usage"])


@router.get("")
def get_usage(
    current_user: User = Depends(get_current_user),
    db: Database = Depends(get_db),
):
    usage = next(
        db["usage_logs"].aggregate(
            [
                {"$match": {"user_id": str(current_user.id)}},
                {
                    "$group": {
                        "_id": None,
                        "input_tokens": {"$sum": "$input_tokens"},
                        "output_tokens": {"$sum": "$output_tokens"},
                        "estimated_cost": {"$sum": "$estimated_cost"},
                    }
                },
            ]
        ),
        {},
    )
    agent_count = db["agent_tasks"].count_documents(
        {"user_id": str(current_user.id)}
    )
    tool_count = db["tool_executions"].count_documents(
        {"user_id": str(current_user.id)}
    )
    return {
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
        "estimated_cost": float(usage.get("estimated_cost", 0)),
        "agent_execution_count": int(agent_count),
        "tool_usage_count": int(tool_count),
    }
