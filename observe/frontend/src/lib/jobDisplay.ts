import type { Job } from "./types"

export const STAGE_LABELS: Record<string, string> = {
  sourced: "Sourced", passed_screening: "Passed screening", drafting: "Drafting",
  draft_ready_to_finalize: "Ready to finalize", draft_needs_revision: "Needs revision",
  finalized: "Finalized", rejected: "Rejected",
}

// Emphasis follows "does this need me?", not "is this important in the
// abstract". A settled item (finalized, rejected) is quiet — it's done, and
// a terminal state shouting in solid black outranks the job title itself,
// which is backwards. The loud one is the state that's actually waiting on
// a person or is stuck.
export const STAGE_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  sourced: "outline", passed_screening: "outline", drafting: "secondary",
  draft_ready_to_finalize: "default", draft_needs_revision: "destructive",
  finalized: "outline", rejected: "outline",
}

function byMostRecent(a: Job, b: Job) {
  return (b.at ?? "").localeCompare(a.at ?? "")
}

// Finalized first (the outcome that matters most), rejected last (dead
// weight, worth seeing but not worth leading with), everything actually
// in-flight in between — most-recent-first within each group.
export function groupJobs(jobs: Job[]) {
  const finalized = jobs.filter((j) => j.stage === "finalized").sort(byMostRecent)
  const rejected = jobs.filter((j) => j.stage === "rejected").sort(byMostRecent)
  const inProgress = jobs
    .filter((j) => j.stage !== "finalized" && j.stage !== "rejected")
    .sort(byMostRecent)
  return { finalized, inProgress, rejected }
}
