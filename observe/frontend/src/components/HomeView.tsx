import { useState } from "react"
import { AlertTriangle, CheckCircle2, FileCheck, Inbox } from "lucide-react"
import { Button } from "@/components/ui/button"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { RunPanel } from "./RunPanel"
import { TensionCard } from "./TensionCard"
import { EmptyState } from "./EmptyState"
import { Skeleton } from "@/components/ui/skeleton"
import type { LucideIcon } from "lucide-react"

// Every item in the queue reads the same way regardless of what kind of
// thing it is: icon, what it is, what you can do about it. Previously each
// kind invented its own layout inside its own nested box.
function AttentionRow({ icon: Icon, title, detail, action, tone = "default" }: {
  icon: LucideIcon
  title: React.ReactNode
  detail?: React.ReactNode
  action?: { label: string; onClick: () => void }
  tone?: "default" | "warning"
}) {
  return (
    <div className="flex items-start gap-3 px-4 py-3">
      <Icon className={`size-4 shrink-0 mt-0.5 ${tone === "warning" ? "text-destructive" : "text-muted-foreground"}`} />
      <div className="min-w-0 flex-1">
        <p className="text-sm">{title}</p>
        {detail && <p className="text-sm text-muted-foreground mt-1 leading-relaxed">{detail}</p>}
      </div>
      {action && (
        <Button size="sm" variant="outline" className="shrink-0" onClick={action.onClick}>
          {action.label}
        </Button>
      )}
    </div>
  )
}

export function HomeView({ onNavigate }: { onNavigate: (view: "approvals" | "applications") => void }) {
  const { data: state } = usePolling(api.state, 4000)
  const { data: runStatus } = usePolling(api.runStatus, 3000)
  const { data: jobsData } = usePolling(api.jobs, 4000)
  const [locallyResolved, setLocallyResolved] = useState<Set<string>>(new Set())

  // The backend is the real source of truth (resolve_tension moves the file
  // for real), but usePolling has no manual refetch — hiding a resolved
  // tension locally the instant the request succeeds means the row
  // disappears immediately instead of waiting up to 4s for the next poll.
  const openTensions = (state?.tensions.open ?? []).filter((t) => !locallyResolved.has(String(t.id)))
  const unreviewedApprovals = jobsData?.jobs.filter(
    (j) => j.stage !== "rejected" && j.stage !== "finalized" && !jobsData.reviewed[j.id]
  ) ?? []
  const unreviewedFinalized = jobsData?.jobs.filter(
    (j) => j.stage === "finalized" && !jobsData.reviewed[j.id]
  ) ?? []

  const loading = state === null || runStatus === null || jobsData === null
  const count = openTensions.length + unreviewedApprovals.length + unreviewedFinalized.length
    + (runStatus?.rate_limited ? 1 : 0)

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
      <div className="lg:col-span-2">
        <div className="flex items-baseline gap-2 mb-2 px-1">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Needs your attention</h2>
          {!loading && count > 0 && <span className="text-xs text-muted-foreground tabular-nums">{count}</span>}
        </div>

        <div className="rounded-lg border bg-card overflow-hidden divide-y">
          {loading && (
            <div className="px-4 py-3" aria-busy="true"><Skeleton className="h-10 w-full" /></div>
          )}

          {!loading && count === 0 && (
            <EmptyState
              icon={CheckCircle2}
              title="You're all caught up"
              description="Nothing needs a decision right now. Start a run to source and screen new postings."
            />
          )}

          {runStatus?.rate_limited && (
            <AttentionRow
              icon={AlertTriangle}
              tone="warning"
              title="The last run stopped on a rate limit"
              detail={
                <>
                  {runStatus.rate_limited.log_summary}
                  <br />
                  Starting a new run clears this once the limit has actually reset.
                </>
              }
            />
          )}

          {openTensions.map((t) => (
            <TensionCard
              key={String(t.id)}
              tension={t}
              onResolved={() => setLocallyResolved((prev) => new Set(prev).add(String(t.id)))}
            />
          ))}

          {unreviewedApprovals.length > 0 && (
            <AttentionRow
              icon={Inbox}
              title={
                <>
                  <strong className="font-medium">{unreviewedApprovals.length}</strong>{" "}
                  item{unreviewedApprovals.length === 1 ? "" : "s"} waiting for review
                </>
              }
              detail={unreviewedApprovals.slice(0, 3).map((j) => j.company).join(", ")}
              action={{ label: "Review", onClick: () => onNavigate("approvals") }}
            />
          )}

          {unreviewedFinalized.length > 0 && (
            <AttentionRow
              icon={FileCheck}
              title={
                <>
                  <strong className="font-medium">{unreviewedFinalized.length}</strong>{" "}
                  finalized application{unreviewedFinalized.length === 1 ? "" : "s"} ready to send
                </>
              }
              detail={unreviewedFinalized.map((j) => j.company).join(", ")}
              action={{ label: "View", onClick: () => onNavigate("applications") }}
            />
          )}
        </div>
      </div>

      <RunPanel />
    </div>
  )
}
