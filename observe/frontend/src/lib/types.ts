export type Frontmatter = Record<string, unknown> & { id?: string; title?: string; filed_by?: string; at?: string; body: string }

export interface SwarmState {
  run_id: string
  objective: string | null
  roles: string[]
  activatable: Record<string, string[]>
  proposals: { open: Frontmatter[]; integrated: Frontmatter[]; done: Frontmatter[] }
  tensions: { open: Frontmatter[]; resolved: Frontmatter[] }
  inbox_depths: Record<string, number>
}

export interface SwarmEvent {
  ts: string
  role: string
  status: "ok" | "ok_with_warnings" | "error"
  log_summary: string
  cost_usd?: number | null
  num_turns?: number | null
  trace?: number | null
  warnings?: string[]
}

export interface PostingDigest {
  /** Facts scout led with: location, company one-liner. May be empty. */
  context: string
  /** The posting text scout quoted when filing. */
  description: string
  /** Scout's verification narration, split out so it doesn't lead the card. */
  sourcing: string
  /** Scout's own note on why this looked worth screening. */
  why: string
  /** A salary band found in the text, or null. Never inferred. */
  comp_hint: string | null
}

export interface Objection {
  role: string | null
  at: string | null
  reason: string
  proposal_id: string
}

export interface ApplicationFiles {
  company: string | null
  role: string | null
  draft_proposal_id: string | null
  path: string
  files: Record<string, string>
}

export type JobStage =
  | "sourced" | "passed_screening" | "drafting" | "draft_ready_to_finalize"
  | "draft_needs_revision" | "finalized" | "rejected"

export interface Job {
  id: string
  company: string
  role: string
  source_url: string | null
  stage: JobStage
  objections: Objection[]
  draft_id: string | null
  draft_objections: Objection[]
  at: string | null
  application: ApplicationFiles | null
  /** screener's own real reasoning about this posting (hard-criteria pass/fail,
   *  comp/location caveats) — the exact sentence it wrote, not a derived score.
   *  Null if screener hasn't looked at this posting yet. */
  screener_assessment: string | null
  posting: PostingDigest
}

export interface EvalReport {
  run_id: string
  total_activations: number
  total_cost_usd: number | null
  per_role: Record<string, {
    activations: number; ok: number; ok_with_warnings: number; error: number
    cost_usd_total: number; cost_usd_count: number
    tensions_filed: number; proposals_filed: number; objections_filed: number
  }>
  proposal_lifecycle: { open: number; integrated: number; done: number }
  proposals_blocked_by_open_objection: string[]
  duplicate_items_dropped: number
  objection_matrix: { objector: string; proposal_id: string; proposal_owner: string | null; reason_excerpt: string }[]
  cost_per_done_proposal_usd: number | null
}

export interface Trace {
  input: string
  output?: { raw_stdout: string; raw_stderr: string; returncode: number; result: Record<string, unknown> }
}

export interface Analytics {
  funnel: Record<string, number>
  rejections: { company: string; role: string; reason: string | null; at: string | null }[]
  sourced_by_day: Record<string, number>
  finalized_by_day: Record<string, number>
}

export interface RunStatus {
  running: boolean
  /** Found running on the machine rather than started by this dashboard —
   *  e.g. launched from a terminal, or it outlived a dashboard restart. */
  adopted: boolean
  started_at: string | null
  max_activations: number | null
  roles: string[] | null
  returncode: number | null
  recent_output: string[]
  rate_limited: { ts: string; role: string; log_summary: string } | null
  /** Activations finished since this run started. */
  completed: number | null
  /** Dispatched but not yet returned — the roles actually working right now. */
  in_flight: { n: number | null; role: string; started_at: string }[]
  /** Swarm runs active on this machine against OTHER run directories. They
   *  share one session quota with this run, so they're worth seeing. */
  other_runs: { pid: number; run: string; started_at: string | null }[]
}

export interface RunSummary {
  id: string
  path: string
  pack: string | null
  target: string | null
  goal: string
  running: boolean
  activations: number
  open_tensions: number
  proposals: Record<string, number>
  last_activity: string
}

export interface PackSummary {
  name: string
  roles: string[]
  runs: string[]
}

export interface RunsIndex {
  runs: RunSummary[]
  packs: PackSummary[]
  /** Absolute path of the run this server instance is serving. */
  current: string
}

export interface FanoutActivation {
  role: string
  trace: number
  status: string
  cost_usd: number | null
  summary: string
  proposals_filed: number | null
  objections_filed: number | null
}

export interface FanoutTick {
  index: number
  at: string
  /** How many roles the router dispatched in parallel on this tick. */
  width: number
  activations: FanoutActivation[]
}

export interface Fanout {
  ticks: FanoutTick[]
  /** Pack role order, so lanes read the same as the pack definition. */
  roles: string[]
}
