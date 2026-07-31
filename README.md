# AeroOps AI — Airline Operations Safety & Delay Intelligence

An agentic AI system for airline Operations Control Centers, built with **LangGraph**, **FastAPI**, and **React**, using **real live flight-tracking and weather data**. Designed as a portfolio project demonstrating enterprise agentic AI architecture for the SAP iXp Agentic AI Solutions Engineering internship.

## What it does

AeroOps AI runs a multi-agent pipeline that:
- Tracks live flights on a real-time radar map (OpenSky Network).
- Checks real weather conditions against safety operating minima (NOAA Aviation Weather API).
- Checks aircraft maintenance status against mandatory inspection windows.
- Fuses non-safety signals into a delay-risk prediction.
- **Architecturally guarantees safety findings are never diluted by efficiency scoring** — modeled on ICAO's Safety Management System framework (see `docs/adr/0007-safety-overrides-efficiency.md`).

## Core design principle

Every agent output is tagged `severity_class: "safety"` or `"operational"`. Safety findings never enter the delay-prediction fusion logic, and hard-block cases (e.g. an aircraft past its maintenance deadline) are enforced at the **LangGraph orchestration level** — a conditional edge that routes execution away from downstream scoring — not by asking the LLM nicely. This is deliberate: an LLM's instruction-following is not reliable enough to be the only thing standing between a safety hazard and a scheduling decision.

## Demo
![Architecture](demo/agent_demo.png)
![Architecture](demo/flight_alert.png)

## Architecture

```
React + TypeScript (live map, copilot UI)
        │
FastAPI backend (JWT auth, RBAC)
        │
LangGraph multi-agent pipeline
   ├── Weather Agent      → real METAR/TAF data
   ├── Maintenance Agent  → aircraft airworthiness checks
   └── Delay Prediction Agent → fuses operational signals only
        │
PostgreSQL (SAP HANA Cloud planned — see Roadmap)
```

Full architecture decisions are documented as ADRs in `docs/adr/`.

## What's implemented right now

- **Weather Agent** — real-time METAR data from NOAA, LLM-reasoned risk assessment against operating minima.
- **Maintenance Agent** — aircraft maintenance-window tracking with a hard-coded (non-LLM) safety rule for overdue checks, enforced in code.
- **Delay Prediction Agent** — fuses operational (non-safety) signals into a delay probability.
- **LangGraph pipeline** connecting all three, with conditional routing that skips delay prediction entirely when a safety hard-block fires.
- **Live flight radar map** using real OpenSky Network data, with hazard-aware marker styling.
- **JWT auth + role-based access control.**
- **Audit trail**: safety findings are written to an append-only `hazard_reports` table.

## What's designed but not yet built (honest scope)

This is a 3-agent implementation of a 7-agent architecture. The remaining agents (Crew Assignment with human-in-the-loop approval, Flight Scheduling, Customer Support, Gate Management) follow the exact same base-agent pattern already proven by the three built agents — see `docs/` for the full 7-agent design and the reasoning behind the build order. Also not yet implemented: SAP HANA Cloud (currently PostgreSQL locally, with a swap path documented), Docker/CI-CD, and automated test coverage. These are next steps, not oversights — see the project planning docs for the reasoning behind this build order.

## Running it locally

```bash
# Backend
cd backend
uv sync
docker run --name aeroops-postgres -e POSTGRES_USER=aeroops -e POSTGRES_PASSWORD=aeroops \
  -e POSTGRES_DB=aeroops -p 5432:5432 -d postgres:16
uv run uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev
```

Visit `http://localhost:5173/login`. See `docs/setup.md` for full environment setup.

## Tech stack

FastAPI, LangGraph, Google Gemini, SQLModel, PostgreSQL (SAP HANA Cloud planned), React, TypeScript, Vite, React-Leaflet, Tailwind CSS.

## Documentation

- `docs/adr/` — Architecture Decision Records (7 decisions, including the safety-first design principle)
- `docs/data-sources.md` — real vs. synthetic data, sources and licenses

---

Built by [Your Name] as a portfolio project. Not a certified aviation safety system — a decision-support and architecture demonstration.
