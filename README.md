# AeroOps AI — Airline Operations Safety & Delay Intelligence

An agentic AI system for airline Operations Control Centers, built with **LangGraph**, **FastAPI**, and **React**, using **real live flight-tracking and weather data**. 

## Demo

![Demo](demo/agent_demo.png)
![Demo](demo/flight_alert.png)

## The problem

Airline Operations Controllers must track weather, aircraft maintenance status, and crew legal limits simultaneously, but in most real operations these live in separate systems, cross-referenced manually, under time pressure. AeroOps AI runs a team of specialized AI agents that watch these signals continuously and flag risk before it becomes a disruption, while treating safety-critical findings as strictly higher priority than efficiency/delay optimization.

## Why this architecture — the key decisions, and why

**Why multi-agent orchestration (LangGraph), not a single LLM call or a simple agent loop.**
Each domain (weather, maintenance, crew) requires different data sources, different rules, and different failure behavior. Modeling this as a graph, with explicit nodes, edges, and state, means the control flow is visible and testable, not buried inside one long prompt. It also gives native support for conditional routing and human-in-the-loop pausing, both needed for real, not decorative, reasons (see below).

**Why safety findings are structurally separated from delay-risk scoring, not blended into one score.**
This is the single most important design decision in the project. Every agent output is tagged `severity_class: "safety"` or `"operational"`. Safety-tagged findings never enter the Delay Prediction Agent's fusion logic, and cases like an aircraft past its mandatory maintenance deadline are enforced as a hard block at the LangGraph conditional-edge level. The graph physically routes execution away from downstream scoring, rather than the system asking the LLM nicely to prioritize safety. This choice exists because a single blended risk score allows a severe safety issue to be visually and numerically averaged out by otherwise-good operational metrics, a real, documented failure pattern in aviation incident analysis where relevant safety information existed in a system but wasn't surfaced with appropriate priority. Full reasoning: `docs/adr/0007-safety-overrides-efficiency.md`.

**Why real external data (OpenSky Network, NOAA Aviation Weather API) instead of mocked data.**
A fully mocked demo proves the AI logic works against fabricated inputs, a weaker claim than proving it against live, occasionally messy, real-world data: real timeouts, real missing fields, real edge cases. Crew and maintenance data stay synthetic because no public airline dataset exists for them, but they're anchored to real identifiers (real aircraft ICAO24 addresses from OpenSky) so the system stays internally consistent rather than obviously fabricated.

**Why human-in-the-loop for crew reassignment specifically, and not for weather/maintenance flags.**
Weather and maintenance findings are factual observations: the agent reports a real condition against a real threshold. Crew reassignment is a decision with direct people impact, it changes someone's schedule. Agents can observe and flag autonomously, but any action with direct human consequence requires explicit approval from a Scheduler-role user, enforced server-side via role-based access control, not just hidden in the UI. A Controller-role user calling the approval endpoint directly is rejected with a 403, regardless of what the frontend shows.

**Why a tiered build strategy instead of building all 7 planned agents shallowly.**
The original design calls for 7 agents (Flight Scheduling, Crew Assignment, Weather, Maintenance, Customer Support, Delay Prediction, Gate Management). Rather than build all seven at reduced depth, a shared base-agent pattern was built once, then four agents were implemented fully, including the two hardest architectural pieces: real multi-agent signal fusion, and human-in-the-loop with RBAC. The remaining three were left undone, explicitly, rather than shipped shallow. This was a deliberate scope decision, not an oversight; see "What's not built yet" below.

## Architecture


![AeroOps AI Architecture](docs/aeroops_architecture.png)

Every architecture decision above is also documented formally as an ADR in `docs/adr/`.

## What's implemented

- **Weather Agent**: real-time METAR data, LLM-reasoned risk assessment against real operating minima (visibility, wind gust, ceiling).
- **Maintenance Agent**: aircraft maintenance-window tracking; the safety/hard-block decision is computed in code (a date comparison), not left to the LLM. The LLM only writes the human-readable explanation.
- **Crew Assignment Agent**: detects duty-hour breaches, auto-drafts a replacement proposal, requires explicit Scheduler-role approval before taking effect. RBAC enforced server-side.
- **Delay Prediction Agent**: fuses operational (non-safety) signals from the other agents into a delay probability.
- **LangGraph pipeline** connecting the above with conditional routing: a safety hard-block skips delay prediction entirely, by construction.
- **Automated background monitoring** (APScheduler): proactively sweeps aircraft, watched airports, and crew every 15 minutes without manual triggering, writing safety hazards automatically.
- **Live flight radar map** using real OpenSky Network data, heading-accurate markers, hazard-aware styling.
- **JWT auth + role-based access control**, enforced server-side on every state-changing endpoint.
- **Audit trail**: safety findings written to an append-only `hazard_reports` table.
- **Dockerized**: `docker compose up --build` runs the full stack with no local Python/Node setup required.
- **Unit-tested core safety logic**: the maintenance overdue check, duty-hour breach check, and ADR-7 routing decision are covered by tests that mock external dependencies (LLM, database), isolating the deterministic safety logic from the AI-reasoning layer.

## What's not built yet (deliberate scope decision, not an oversight)

Three of the seven originally-planned agents, **Flight Scheduling, Customer Support, Gate Management**, are not implemented. They would follow the exact same base-agent pattern already proven by the four built agents; the pattern was the hard part, and it's done. Also not yet implemented: SAP HANA Cloud (currently PostgreSQL locally, with a documented swap path) and CI/CD.

**Known limitation**: the background crew-check sweep does not yet deduplicate proposals across multiple runs for the same crew member, documented as a next step rather than hidden.

## Roadmap

Next steps, in priority order, each extending the existing architecture rather than replacing it:

1. ~~**Test-driven development**~~ — done. Unit tests for the safety-critical decision logic (maintenance overdue check, duty-hour breach, ADR-7 routing) that is deliberately implemented as plain code, not LLM reasoning, making it directly testable without mocking an LLM response.
2. **Apache Airflow** — a daily batch DAG that aggregates `hazard_reports` into reporting summaries with anomaly detection, complementing (not replacing) the real-time APScheduler sweeps. APScheduler stays for short, repeated, real-time checks; Airflow is for dependency-ordered, retryable, monitorable batch pipelines.
3. **Kubernetes** — manifests for backend, frontend, and PostgreSQL, deployable locally via minikube and cloud-ready for GKE.
4. **Kafka (Redpanda locally)** — a producer streaming live aircraft positions and a consumer triggering checks on state changes, decoupling ingestion from processing.
5. **GCP** — deployment to GKE with Cloud SQL, verified and documented.

See `ROADMAP_ADDITIONS.md` for the exact folders and files each of these adds.

## Running it

**Docker (recommended):**
```bash
cp .env.example .env
docker compose up --build
```

**Manual (for development):**
```bash
cd backend && uv sync
docker run --name aeroops-postgres -e POSTGRES_USER=aeroops -e POSTGRES_PASSWORD=aeroops \
  -e POSTGRES_DB=aeroops -p 5432:5432 -d postgres:16
uv run uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev
```

Visit `http://localhost:5173/login`.

## Testing

```bash
cd backend && uv run pytest tests/ -v
```

Core safety-decision logic (maintenance overdue, duty-hour breach, ADR-7 routing) is unit-tested, with LLM calls and database access mocked so tests are fast and don't require external services.

## Tech stack

Python, FastAPI, LangGraph, Google Gemini API, SQLModel, PostgreSQL (SAP HANA Cloud planned), React, TypeScript, Vite, React-Leaflet, Tailwind CSS, JWT/RBAC, APScheduler, Docker, structlog, pytest.

**Planned**: Apache Airflow, Kafka, Kubernetes, GCP.

## Documentation

- `docs/adr/` — Architecture Decision Records (7 decisions, including the safety-first design principle)
- `docs/data-sources.md` — real vs. synthetic data, sources and licenses
- `ROADMAP_ADDITIONS.md` — exact folders/files for planned additions

---

Built by Bao Nguyen. Not a certified aviation safety system, a decision-support and architecture demonstration.
