
# from langchain_anthropic import ChatAnthropic
# from app.core.config import settings
# from app.core.logging import log
# from app.models.schemas import AgentFinding

# _llm = ChatAnthropic(model=settings.llm_model, api_key=settings.anthropic_api_key)

# backend/app/agents/base/base_agent.py
from langchain_google_genai import ChatGoogleGenerativeAI
from app.core.config import settings
from app.core.logging import log
from app.models.schemas import AgentFinding

_llm = ChatGoogleGenerativeAI(model=settings.llm_model, google_api_key=settings.google_api_key)

async def reason_to_finding(
    agent_name: str,
    system_prompt: str,
    context_text: str,
    flight_id: str | None = None,
    aircraft_id: str | None = None,
) -> AgentFinding:
    """Every agent calls this. It sends the real data (context_text) to
    the LLM, forces the reply into the AgentFinding schema, and retries
    once on failure (NFR-5: resilience) instead of crashing the pipeline."""

    structured_llm = _llm.with_structured_output(AgentFinding)

    for attempt in range(2):  # simple retry: try twice, then give up gracefully
        try:
            finding = await structured_llm.ainvoke(
                [
                    ("system", system_prompt),
                    ("human", context_text),
                ]
            )
            finding.agent_name = agent_name
            finding.flight_id = flight_id
            finding.aircraft_id = aircraft_id
            log.info("agent_finding", agent=agent_name, severity=finding.severity_class)
            return finding
        except Exception as e:
            log.warning("agent_retry", agent=agent_name, attempt=attempt, error=str(e))
            if attempt == 1:
                raise
    raise RuntimeError("unreachable")