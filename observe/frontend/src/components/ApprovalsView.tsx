import { useState } from "react"
import { CheckCircle2 } from "lucide-react"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { JobCard } from "./JobCard"
import { EmptyState } from "./EmptyState"
import { Skeleton } from "@/components/ui/skeleton"

export function ApprovalsView() {
  const { data, error } = usePolling(api.jobs)
  const [refreshKey, setRefreshKey] = useState(0)

  if (error) return <p className="text-sm text-destructive">Error loading approvals: {error}</p>
  if (!data) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4" aria-busy="true" aria-label="Loading approvals">
        {[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 w-full rounded-xl" />)}
      </div>
    )
  }

  const pending = data.jobs.filter((j) => j.stage !== "rejected" && j.stage !== "finalized")
  const unreviewed = pending.filter((j) => !data.reviewed[j.id])
  const reviewedOnes = pending.filter((j) => data.reviewed[j.id])

  if (!pending.length) {
    return (
      <EmptyState
        icon={CheckCircle2}
        title="Nothing in flight"
        description="Every posting has either been rejected or finalized. New items land here when scout sources something and it clears screening."
      />
    )
  }

  const onChanged = () => setRefreshKey((k) => k + 1)

  return (
    <div key={refreshKey} className="space-y-8">
      {unreviewed.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-baseline gap-2 px-1">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Needs a look</h2>
            <span className="text-xs text-muted-foreground tabular-nums">{unreviewed.length}</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {unreviewed.map((job) => (
              <JobCard key={job.id} job={job} reviewed={false} withActions onChanged={onChanged} />
            ))}
          </div>
        </section>
      )}
      {reviewedOnes.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-baseline gap-2 px-1">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Reviewed, still in flight</h2>
            <span className="text-xs text-muted-foreground tabular-nums">{reviewedOnes.length}</span>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {reviewedOnes.map((job) => (
              <JobCard key={job.id} job={job} reviewed withActions onChanged={onChanged} />
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
