// frontend/src/api/crew.ts
import { api } from './client'

export interface CrewProposal {
  id: string
  crew_member_id: string
  reason: string
  status: string
  created_at: string
}

export async function getPendingProposals(): Promise<CrewProposal[]> {
  const res = await api.get('/api/crew/proposals')
  return res.data
}

export async function approveProposal(id: string) {
  await api.post(`/api/crew/proposals/${id}/approve`)
}

export async function rejectProposal(id: string) {
  await api.post(`/api/crew/proposals/${id}/reject`)
}