// frontend/src/pages/CrewApprovals.tsx
import { useEffect, useState, useCallback } from 'react'
import { getPendingProposals, approveProposal, rejectProposal } from '../api/crew'
import type { CrewProposal } from '../api/crew'

export default function CrewApprovals() {
  const [proposals, setProposals] = useState<CrewProposal[]>([])
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    try {
      const data = await getPendingProposals()
      setProposals(data)
      setError('')
    } catch {
      setError('You do not have permission to view crew proposals (Scheduler/Admin only).')
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    async function run() {
      try {
        const data = await getPendingProposals()
        if (!cancelled) {
          setProposals(data)
          setError('')
        }
      } catch {
        if (!cancelled) {
          setError('You do not have permission to view crew proposals (Scheduler/Admin only).')
        }
      }
    }

    run()
    return () => { cancelled = true }
  }, [])

  async function handleApprove(id: string) {
    await approveProposal(id)
    load()
  }

  async function handleReject(id: string) {
    await rejectProposal(id)
    load()
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 p-8">
      <h1 className="text-2xl font-semibold mb-4">Crew Reassignment Approvals</h1>
      {error && <p className="text-red-400">{error}</p>}
      {proposals.length === 0 && !error && <p className="text-slate-400">No pending proposals.</p>}
      <div className="space-y-3">
        {proposals.map((p) => (
          <div key={p.id} className="bg-slate-900 p-4 rounded border border-amber-600">
            <p className="text-sm text-slate-300">{p.reason}</p>
            <div className="mt-2 space-x-2">
              <button onClick={() => handleApprove(p.id)} className="bg-teal-600 px-3 py-1 rounded text-sm">
                Approve
              </button>
              <button onClick={() => handleReject(p.id)} className="bg-red-700 px-3 py-1 rounded text-sm">
                Reject
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}