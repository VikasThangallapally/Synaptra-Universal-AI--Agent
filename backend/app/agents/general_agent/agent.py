from langchain_core.messages import HumanMessage, SystemMessage

from app.agents.general_agent.prompts import GENERAL_SYSTEM_PROMPT
from app.llm.model_factory import invoke_chat_model


class GeneralAgent:
    async def run(self, message: str, history: list[dict] | None = None) -> str:
        messages = [SystemMessage(content=GENERAL_SYSTEM_PROMPT)]
        for item in (history or [])[-10:]:
            role = item.get("role")
            content = item.get("content", "")
            if role == "assistant":
                from langchain_core.messages import AIMessage

                messages.append(AIMessage(content=content))
            elif role == "user":
                messages.append(HumanMessage(content=content))
        messages.append(HumanMessage(content=message))
        response = await invoke_chat_model(messages)
        return str(response.content)
