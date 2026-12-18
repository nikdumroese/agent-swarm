import type { Analytics, EvalReport, Fanout, Job, RunsIndex, RunStatus, SwarmEvent, SwarmState, Trace } from "./types"

async function getJSON<T>(path: string): Promise<T> {
  const r = await fetch(path)
  if (!r.ok) throw new Error(`${path}: ${r.status}`)
  return r.json() as Promise<T>
}

export const api = {
  state: () => getJSON<SwarmState>("/api/state"),
  events: () => getJSON<SwarmEvent[]>("/api/events"),
  evals: () => getJSON<EvalReport>("/api/evals"),
  analytics: () => getJSON<Analytics>("/api/analytics"),
  jobs: () => getJSON<{ jobs: Job[]; reviewed: Record<string, string> }>("/api/jobs"),
  trace: (n: number) => getJSON<Trace>(`/api/trace/${n}`),
  reject: (proposal_id: string, reason: string) =>
    fetch("/api/reject", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ proposal_id, reason }),
    }).then((r) => r.json()),
  runs: () => getJSON<RunsIndex>("/api/runs"),
  fanout: () => getJSON<Fanout>("/api/fanout"),
  createRun: (body: { run_id: string; pack: string; target: string; objective: string }) =>
    fetch("/api/runs/create", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => r.json() as Promise<{ ok?: boolean; error?: string; run_dir?: string }>),
  createPack: (name: string, copy_from: string) =>
    fetch("/api/packs/create", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, copy_from }),
    }).then((r) => r.json() as Promise<{ ok?: boolean; error?: string; pack_dir?: string }>),
  withdrawObjection: (proposal_id: string, role: string, reason: string) =>
    fetch("/api/withdraw_objection", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ proposal_id, role, reason }),
    }).then((r) => r.json()),
  markReviewed: (job_id: string) =>
    fetch("/api/mark_reviewed", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ job_id }),
    }).then((r) => r.json()),
  runStatus: () => getJSON<RunStatus>("/api/run/status"),
  startRun: async (max_activations: number, roles: string[] | null) => {
    const r = await fetch("/api/run/start", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ max_activations, roles }),
    })
    const data = await r.json()
    if (!r.ok) throw new Error(data.error || `${r.status}`)
    return data
  },
  stopRun: async () => {
    const r = await fetch("/api/run/stop", { method: "POST" })
    const data = await r.json()
    if (!r.ok) throw new Error(data.error || `${r.status}`)
    return data
  },
  resolveTension: async (tension_id: string, note: string) => {
    const r = await fetch("/api/resolve_tension", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tension_id, note }),
    })
    const data = await r.json()
    if (!r.ok) throw new Error(data.error || `${r.status}`)
    return data
  },
}
