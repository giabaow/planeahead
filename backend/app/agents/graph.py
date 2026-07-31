# backend/app/agents/graph.py
from langgraph.graph import StateGraph, END
from app.agents.state import PipelineState
from app.agents.weather_agent import run_weather_agent
from app.agents.delay_prediction_agent import run_delay_prediction_agent
from app.models.schemas import SeverityClass
from app.core.logging import log


async def weather_node(state: PipelineState) -> PipelineState:
    """Node 1: call the Weather Agent, store its finding in state."""
    finding = await run_weather_agent(state["icao_code"], flight_id=state.get("flight_id"))
    return {**state, "weather_finding": finding}


def route_after_weather(state: PipelineState) -> str:
    """This is the conditional edge — the actual ADR-7 enforcement point.
    If weather is a safety hard-block, we do NOT proceed to delay
    prediction at all — we go straight to the blocked/terminal path.
    Otherwise we continue to fuse signals into a delay estimate."""
    finding = state["weather_finding"]
    if finding and finding.severity_class == SeverityClass.SAFETY and finding.hard_block:
        return "blocked"
    return "continue"


async def blocked_node(state: PipelineState) -> PipelineState:
    """Terminal node for the safety hard-block path. In Phase 8b this
    is where we'll actually write a HazardReport row to the database.
    For now it just logs and marks the state, since HazardReport
    writing needs the full DB session wiring we'll add then."""
    log.warning("pipeline_blocked", icao=state["icao_code"], reason="weather_hard_block")
    return {**state, "blocked": True}


async def delay_prediction_node(state: PipelineState) -> PipelineState:
    """Node 2: only reached if weather was NOT a safety hard-block.
    Fuses the weather finding into a delay probability."""
    finding = await run_delay_prediction_agent(
        weather_finding=state["weather_finding"],
        flight_id=state.get("flight_id"),
    )
    return {**state, "delay_finding": finding, "blocked": False}


def build_pipeline_graph():
    graph = StateGraph(PipelineState)

    graph.add_node("weather", weather_node)
    graph.add_node("blocked", blocked_node)
    graph.add_node("delay_prediction", delay_prediction_node)

    graph.set_entry_point("weather")

    # This is the actual rendering of the diagram from the v3 plan (Section 3):
    # there is no arrow from a safety finding into delay prediction.
    graph.add_conditional_edges(
        "weather",
        route_after_weather,
        {"blocked": "blocked", "continue": "delay_prediction"},
    )

    graph.add_edge("blocked", END)
    graph.add_edge("delay_prediction", END)

    return graph.compile()


pipeline_graph = build_pipeline_graph()