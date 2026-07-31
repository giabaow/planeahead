# backend/app/agents/delay_prediction_agent.py
from app.agents.base.base_agent import reason_to_finding
from app.models.schemas import AgentFinding, SeverityClass

SYSTEM_PROMPT = """You are the Delay Prediction Agent. You receive \
OPERATIONAL (non-safety) signals from other agents about a flight — \
weather conditions, schedule status — and a historical baseline delay \
rate for context. Combine these into a single delay probability between \
0.0 and 1.0. Explain your reasoning in the summary field. You must \
always set severity_class to "operational" — this agent never produces \
safety findings, only delay-risk estimates."""


async def run_delay_prediction_agent(
    weather_finding: AgentFinding,
    flight_id: str | None = None,
    historical_baseline_rate: float = 0.18,  # placeholder until Phase 8's Kaggle seed exists
) -> AgentFinding:
    context_text = (
        f"Historical baseline delay rate for this route/season: "
        f"{historical_baseline_rate:.0%} (from historical data)\n\n"
        f"Weather Agent finding:\n"
        f"- severity_class: {weather_finding.severity_class}\n"
        f"- summary: {weather_finding.summary}\n"
        f"- factors: {weather_finding.factors}\n"
    )

    finding = await reason_to_finding(
        agent_name="delay_prediction_agent",
        system_prompt=SYSTEM_PROMPT,
        context_text=context_text,
        flight_id=flight_id,
    )
    # Belt-and-suspenders: even if the LLM ignores the instruction,
    # force this agent's output to always be operational. This is the
    # code-level enforcement of ADR-7 — never trust a prompt alone for
    # a rule this important.
    finding.severity_class = SeverityClass.OPERATIONAL
    return finding