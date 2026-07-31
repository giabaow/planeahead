# ✈️ AeroOps AI

> An AI-powered airline operations platform built with **LangGraph, FastAPI, and React** that combines live flight tracking, weather analysis, and maintenance monitoring to support operational decision-making.

![Demo](demo/agent_demo.png)
![Demo](demo/flight_alert.png)

---

## ✨ Features

- 🛫 Live flight tracking using OpenSky Network
- 🌦️ Real-time aviation weather analysis using NOAA METAR
- 🔧 Aircraft maintenance monitoring
- 🤖 Multi-agent workflow built with LangGraph
- ⚠️ Safety-first architecture that prevents operational decisions from overriding safety findings
- 🔐 JWT authentication and role-based access control

---

## 📸 Screenshots

| AI Copilot | Flight Dashboard |
|------------|------------------|
| ![](demo/agent_demo.png) | ![](demo/flight_alert.png) |

---

## 🏗️ Architecture

```text
React + TypeScript
        │
FastAPI
        │
LangGraph
 ├── Weather Agent
 ├── Maintenance Agent
 └── Delay Prediction Agent
        │
 PostgreSQL
```

---

## 🚀 How it works

The system analyses every flight through multiple AI agents.

1. Fetch live flight data
2. Check weather conditions
3. Check maintenance status
4. Predict operational delay
5. Generate recommendations

If a flight fails a safety check, the workflow immediately stops the operational pipeline. This behavior is enforced in LangGraph instead of relying only on the LLM.

---

## 🛠️ Tech Stack

- FastAPI
- LangGraph
- Google Gemini
- React
- TypeScript
- PostgreSQL
- SQLModel
- Tailwind CSS
- React Leaflet

---

## 📂 Current Implementation

✅ Weather Agent

✅ Maintenance Agent

✅ Delay Prediction Agent

✅ LangGraph orchestration

✅ Live flight map

✅ JWT Authentication

✅ Audit logging

---

## 🔮 Roadmap

- Crew Assignment Agent
- Flight Scheduling Agent
- Customer Support Agent
- Gate Management Agent
- SAP HANA Cloud
- Docker
- CI/CD
- Automated Testing

---

## ⚡ Run locally

```bash
cd backend

uv sync

docker run ...

uv run uvicorn app.main:app --reload
```

```bash
cd frontend

npm install

npm run dev
```

Open

```
http://localhost:5173/login
```

---

## 📖 Documentation

- ADRs
- Data sources
- System design
- Setup guide

---

> **Note**
>
> AeroOps AI is a portfolio and research project demonstrating enterprise AI agent architecture. It is **not** a certified aviation safety system.
