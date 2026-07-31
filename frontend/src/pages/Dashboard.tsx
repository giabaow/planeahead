// frontend/src/pages/Dashboard.tsx
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { checkWeather, runPipeline } from "../api/agents";
import type { AgentFinding, PipelineResult } from "../api/agents";
import FlightMap from "../components/FlightMap";

export default function Dashboard() {
  const [status, setStatus] = useState("checking...");
  const [weather, setWeather] = useState<AgentFinding | null>(null);
  const [pipeline, setPipeline] = useState<PipelineResult | null>(null);

  async function handleCheckWeather() {
    const result = await checkWeather("KJFK");
    setWeather(result);
  }

  async function handleRunPipeline() {
    const result = await runPipeline("KJFK");
    setPipeline(result);
  }



  useEffect(() => {
    api
      .get("/api/health")
      .then((res) => setStatus(res.data.status))
      .catch(() => setStatus("error"));
  }, []);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-8">
      <h1 className="text-2xl font-semibold mb-2">Ops Dashboard</h1>
      <p className="text-slate-400">
        Backend health: <span className="text-teal-400">{status}</span>
      </p>

      <div className="mb-6">
        <h2 className="text-lg font-semibold mb-2">Live Traffic</h2>
        <FlightMap />
      </div>

      <button
        onClick={handleCheckWeather}
        className="mt-4 bg-teal-600 px-4 py-2 rounded"
      >
        Check JFK Weather
      </button>

      <button
        onClick={handleRunPipeline}
        className="mt-4 ml-2 bg-indigo-600 px-4 py-2 rounded"
      >
        Run Full Pipeline
      </button>

      {weather && (
        <div
          className={`mt-4 p-4 rounded ${
            weather.severity_class === "safety"
              ? "bg-red-950 border border-red-500"
              : "bg-slate-900"
          }`}
        >
          <p className="font-semibold">
            {weather.agent_name} — {weather.severity_class}
          </p>
          <p className="text-sm text-slate-300">{weather.summary}</p>
        </div>
      )}

      {pipeline && (
        <div className="mt-4 space-y-2">
          {pipeline.blocked ? (
            <div className="p-4 rounded bg-red-950 border border-red-500 font-semibold">
              SAFETY HOLD — pipeline stopped, delay prediction skipped
            </div>
          ) : (
            pipeline.delay_finding && (
              <div className="p-4 rounded bg-slate-900">
                <p className="font-semibold">Delay Prediction</p>
                <p className="text-sm text-slate-300">
                  {pipeline.delay_finding.summary}
                </p>
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
