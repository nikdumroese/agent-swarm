import { useState } from "react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Separator } from "@/components/ui/separator"
import { Skeleton } from "@/components/ui/skeleton"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { relativeTime, exactTime } from "@/lib/format"
import { StatusDot, StatusLabel } from "./StatusDot"
import { TraceDialog } from "./TraceDialog"
import { FanoutView } from "./FanoutView"

function fmtCost(n: number | null | undefined) {
  return n == null ? "—" : `$${n.toFixed(3)}`
}

export function Overview() {
  const { data: state } = usePolling(api.state)
  const { data: events } = usePolling(api.events)
  const { data: evals } = usePolling(api.evals, 5000)
  const [openTrace, setOpenTrace] = useState<{ n: number; role: string } | null>(null)

  const roles = state?.roles ?? []

  return (
    <div className="space-y-4">
      <TraceDialog traceN={openTrace?.n ?? null} role={openTrace?.role ?? ""} onClose={() => setOpenTrace(null)} />

      {/* Above the timeline: the timeline reads as one activation after another,
          which hides that most ticks dispatch several roles at once. */}
      <FanoutView />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">

      <div className="lg:col-span-2">
        <div className="flex items-baseline gap-2 mb-2 px-1">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Timeline</h2>
          {events && <span className="text-xs text-muted-foreground tabular-nums">{events.length}</span>}
        </div>
        {/* A feed, not a stack of cards — rows separated by dividers inside one
            container, rather than every entry carrying its own border inside
            another bordered card. */}
        <div className="rounded-lg border bg-card overflow-hidden">
          {events === null && (
            <div aria-busy="true" aria-label="Loading timeline">
              {[0, 1, 2, 3].map((i) => (
                <div key={i} className="px-4 py-3 border-b last:border-0"><Skeleton className="h-9 w-full" /></div>
              ))}
            </div>
          )}
          {events?.length === 0 && (
            <p className="text-sm text-muted-foreground px-4 py-6 text-center">No activations yet.</p>
          )}
          <div className="max-h-[calc(100vh-14rem)] overflow-y-auto">
            {events?.slice().reverse().map((e, i) => (
              <button
                key={i}
                onClick={() => e.trace != null && setOpenTrace({ n: e.trace, role: e.role })}
                disabled={e.trace == null}
                className="w-full text-left px-4 py-3 border-b last:border-0 hover:bg-accent/50 transition-colors disabled:hover:bg-transparent"
              >
                <div className="flex items-center gap-2 text-sm">
                  <StatusDot status={e.status} />
                  <span className="font-medium">{e.role}</span>
                  <StatusLabel status={e.status} />
                  <span className="flex-1" />
                  <span className="text-xs text-muted-foreground tabular-nums shrink-0" title={exactTime(e.ts)}>
                    {relativeTime(e.ts)}
                  </span>
                </div>
                <p className="text-sm text-muted-foreground mt-1 leading-relaxed">{e.log_summary}</p>
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <Card>
          <CardHeader><CardTitle>Board</CardTitle></CardHeader>
          <CardContent className="flex gap-6 text-sm" aria-busy={state === null}>
            {state === null ? (
              [0, 1, 2].map((i) => <Skeleton key={i} className="h-10 w-14" />)
            ) : (
              <>
                <div><div className="text-2xl font-semibold tabular-nums">{state.proposals.open.length}</div><div className="text-muted-foreground text-xs">Open</div></div>
                <div><div className="text-2xl font-semibold tabular-nums">{state.proposals.integrated.length}</div><div className="text-muted-foreground text-xs">Integrated</div></div>
                <div><div className="text-2xl font-semibold tabular-nums">{state.proposals.done.length}</div><div className="text-muted-foreground text-xs">Done</div></div>
              </>
            )}
          </CardContent>
        </Card>

        {/* Per-role pending state was split across two cards ("Activatable
            roles" and "Inbox depth") that answered the same question from
            two angles. One row per role, both facts together. */}
        <Card>
          <CardHeader><CardTitle>Roles</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm" aria-busy={state === null}>
            {state === null && [0, 1, 2].map((i) => <Skeleton key={i} className="h-5 w-full" />)}
            {state && roles.map((role) => {
              const reasons = state.activatable[role] ?? []
              const depth = state.inbox_depths[role] ?? 0
              // The right-hand summary already says "5 unread" — repeating
              // "unread mail: 5 message(s)" directly beneath it is the same
              // fact twice. Only list reasons that say something the summary
              // doesn't.
              const extraReasons = reasons.filter((r) => !r.startsWith("unread mail"))
              return (
                <div key={role}>
                  <div className="flex items-center justify-between gap-2">
                    <span className={reasons.length ? "font-medium" : "text-muted-foreground"}>{role}</span>
                    <span className="text-xs text-muted-foreground tabular-nums">
                      {depth > 0 ? `${depth} unread` : reasons.length ? "ready" : "idle"}
                    </span>
                  </div>
                  {extraReasons.length > 0 && (
                    <ul className="text-xs text-muted-foreground list-disc list-inside ml-1 mt-0.5">
                      {extraReasons.map((r, i) => <li key={i}>{r}</li>)}
                    </ul>
                  )}
                </div>
              )
            })}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle>Evals</CardTitle></CardHeader>
          <CardContent className="space-y-3 text-sm" aria-busy={evals === null}>
            {evals === null ? (
              <div className="space-y-2">
                {[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-4 w-full" />)}
              </div>
            ) : (
              <>
                <div className="flex justify-between"><span className="text-muted-foreground">Total activations</span><span className="font-medium tabular-nums">{evals.total_activations}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Total cost</span><span className="font-medium tabular-nums">{fmtCost(evals.total_cost_usd)}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Cost / done proposal</span><span className="font-medium tabular-nums">{fmtCost(evals.cost_per_done_proposal_usd)}</span></div>
                <div className="flex justify-between"><span className="text-muted-foreground">Duplicates dropped</span><span className="font-medium tabular-nums">{evals.duplicate_items_dropped}</span></div>
                <Separator />
                <div className="space-y-1">
                  {Object.entries(evals.per_role).map(([role, r]) => (
                    <div key={role} className="flex justify-between text-xs">
                      <span className="text-muted-foreground">{role}</span>
                      <span className="tabular-nums">{r.ok} ok · {r.error} err · {fmtCost(r.cost_usd_total)}</span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
    </div>
  )
}
