import { FileCheck } from "lucide-react"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { groupJobs } from "@/lib/jobDisplay"
import { JobRow } from "./JobRow"
import { EmptyState } from "./EmptyState"
import { Skeleton } from "@/components/ui/skeleton"

export function ApplicationsView() {
  const { data, error } = usePolling(api.jobs)

  if (error) return <p className="text-sm text-destructive">Error loading applications: {error}</p>
  if (!data) {
    return (
      <div className="rounded-lg border bg-card divide-y" aria-busy="true" aria-label="Loading applications">
        {[0, 1].map((i) => (
          <div key={i} className="px-3 py-3"><Skeleton className="h-5 w-full" /></div>
        ))}
      </div>
    )
  }

  const { finalized } = groupJobs(data.jobs)

  if (!finalized.length) {
    return (
      <EmptyState
        icon={FileCheck}
        title="Nothing finalized yet"
        description="Once a draft clears fact-checking, preparer writes the final resume and cover letter. They show up here, ready to send."
      />
    )
  }

  return (
    <div className="rounded-lg border bg-card overflow-hidden">
      {/* Everything here is finalized by definition — the badge would say the
          same word on every row. */}
      {finalized.map((job) => (
        <JobRow key={job.id} job={job} reviewed={!!data.reviewed[job.id]} defaultOpen showStage={false} />
      ))}
    </div>
  )
}
