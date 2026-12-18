import { Briefcase } from "lucide-react"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { groupJobs } from "@/lib/jobDisplay"
import type { Job } from "@/lib/types"
import { JobRow } from "./JobRow"
import { EmptyState } from "./EmptyState"
import { Skeleton } from "@/components/ui/skeleton"

// One bordered container per section, rows divided inside it — not a Card
// wrapping rows that carry their own borders, which was a box inside a box
// for no added meaning.
function Section({ title, jobs, reviewed, showStage = false }: {
  title: string
  jobs: Job[]
  reviewed: Record<string, string>
  showStage?: boolean
}) {
  if (!jobs.length) return null
  return (
    <section>
      <div className="flex items-baseline gap-2 mb-2 px-1">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{title}</h2>
        <span className="text-xs text-muted-foreground tabular-nums">{jobs.length}</span>
      </div>
      <div className="rounded-lg border bg-card overflow-hidden">
        {jobs.map((job) => (
          <JobRow key={job.id} job={job} reviewed={!!reviewed[job.id]} showStage={showStage} />
        ))}
      </div>
    </section>
  )
}

export function JobsView() {
  const { data, error } = usePolling(api.jobs)

  if (error) return <p className="text-sm text-destructive">Error loading jobs: {error}</p>
  if (!data) {
    return (
      <div className="rounded-lg border bg-card divide-y" aria-busy="true" aria-label="Loading jobs">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="px-3 py-3"><Skeleton className="h-5 w-full" /></div>
        ))}
      </div>
    )
  }
  if (!data.jobs.length) {
    return (
      <EmptyState
        icon={Briefcase}
        title="No postings sourced yet"
        description="Start a run from Home and scout will search for postings matching your criteria."
      />
    )
  }

  const { finalized, inProgress, rejected } = groupJobs(data.jobs)

  return (
    <div className="space-y-6">
      <Section title="Finalized" jobs={finalized} reviewed={data.reviewed} />
      {/* The only section where rows genuinely differ from each other — the
          stage badge earns its place here and nowhere else. */}
      <Section title="In progress" jobs={inProgress} reviewed={data.reviewed} showStage />
      <Section title="Rejected" jobs={rejected} reviewed={data.reviewed} />
    </div>
  )
}
