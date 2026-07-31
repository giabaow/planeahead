# backend/app/agents/graph.py — thay thế toàn bộ file bằng bản này
from langgraph.graph import StateGraph, END
from app.agents.state import PipelineState
from app.agents.weather_agent import run_weather_agent
from app.agents.maintenance_agent import run_maintenance_agent
from app.agents.delay_prediction_agent import run_delay_prediction_agent
from app.agents.hazard_writer import write_hazard_report
from app.models.schemas import SeverityClass
from app.core.logging import log


async def weather_node(state: PipelineState) -> PipelineState:
    finding = await run_weather_agent(state["icao_code"], flight_id=state.get("flight_id"))
    return {**state, "weather_finding": finding}


async def maintenance_node(state: PipelineState) -> PipelineState:
    aircraft_id = state.get("aircraft_id")
    if not aircraft_id:
        return {**state, "maintenance_finding": None}
    finding = await run_maintenance_agent(aircraft_id)
    return {**state, "maintenance_finding": finding}


def route_after_checks(state: PipelineState) -> str:
    weather = state.get("weather_finding")
    maintenance = state.get("maintenance_finding")

    weather_blocked = weather and weather.severity_class == SeverityClass.SAFETY and weather.hard_block
    maintenance_blocked = maintenance and maintenance.severity_class == SeverityClass.SAFETY and maintenance.hard_block

    if weather_blocked or maintenance_blocked:
        return "blocked"
    return "continue"


async def blocked_node(state: PipelineState) -> PipelineState:
    weather = state.get("weather_finding")
    maintenance = state.get("maintenance_finding")

    if weather and weather.severity_class == SeverityClass.SAFETY and weather.hard_block:
        write_hazard_report(weather)
        log.warning("hazard_written", source="weather", icao=state["icao_code"])

    if maintenance and maintenance.severity_class == SeverityClass.SAFETY and maintenance.hard_block:
        write_hazard_report(maintenance)
        log.warning("hazard_written", source="maintenance", aircraft=state.get("aircraft_id"))

    return {**state, "blocked": True}


async def delay_prediction_node(state: PipelineState) -> PipelineState:
    finding = await run_delay_prediction_agent(
        weather_finding=state["weather_finding"],
        flight_id=state.get("flight_id"),
    )
    return {**state, "delay_finding": finding, "blocked": False}


def build_pipeline_graph():
    graph = StateGraph(PipelineState)

    graph.add_node("weather", weather_node)
    graph.add_node("maintenance", maintenance_node)
    graph.add_node("blocked", blocked_node)
    graph.add_node("delay_prediction", delay_prediction_node)

    graph.set_entry_point("weather")
    graph.add_edge("weather", "maintenance")

    graph.add_conditional_edges(
        "maintenance",
        route_after_checks,
        {"blocked": "blocked", "continue": "delay_prediction"},
    )

    graph.add_edge("blocked", END)
    graph.add_edge("delay_prediction", END)

    return graph.compile()


pipeline_graph = build_pipeline_graph()