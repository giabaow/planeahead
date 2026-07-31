// frontend/src/api/agents.ts
import { api } from './client'

export interface AgentFinding {
  agent_name: string
  severity_class: 'safety' | 'operational'
  hard_block: boolean
  summary: string
}

export async function checkWeather(icaoCode: string): Promise<AgentFinding> {
  const res = await api.get(`/api/agents/weather/${icaoCode}`)
  return res.data
}


export interface PipelineResult {
  blocked: boolean
  weather_finding: AgentFinding
  delay_finding: AgentFinding | null
}

export async function runPipeline(icaoCode: string): Promise<PipelineResult> {
  const res = await api.get(`/api/agents/pipeline/${icaoCode}`)
  return res.data
}

