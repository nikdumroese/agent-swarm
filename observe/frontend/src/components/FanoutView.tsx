import { useState } from "react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import type { FanoutTick, FanoutActivation } from "@/lib/types"

// The thing worth seeing here is *shape over time*: on each tick the router
// dispatches every activatable role at once, so a tick is a column and the roles
// in it ran in parallel. A list of activations can't show that — read top to
// bottom it looks strictly sequential, which is the opposite of what happens.
//
// So: lanes for roles, one column per tick, a cell where that role ran. Column
// height reads as fan-out width directly. Monochrome, because the encoding is
// presence and there are no categories to tell apart; colour is reserved for the
// one thing that genuinely differs in kind, an error.

const CELL = 18
const GAP = 3

function Cell({ act, onHover }: { act: FanoutActivation | null; onHover: (a: FanoutActivation | null) => void }) {
  if (!act) {
    return <div style={{ width: CELL, height: CELL }} className="rounded-[3px] bg-muted/40" />
  }
  const failed = act.status === "error"
  const running = act.status === "running"
  return (
    <div
      onMouseEnter={() => onHover(act)}
      onMouseLeave={() => onHover(null)}
      title={`${act.role} · ${act.status}`}
      style={{ width: CELL, height: CELL }}
      className={`rounded-[3px] cursor-default transition-opacity hover:opacity-70 ${
        failed ? "bg-destructive"
          : running ? "bg-foreground/30 animate-pulse"
          : "bg-foreground/85"
      }`}
    />
  )
}

export function FanoutView() {
  const { data } = usePolling(api.fanout, 5000)
  const [hovered, setHovered] = useState<FanoutActivation | null>(null)

  if (!data) return <Skeleton className="h-56 rounded-xl" />
  if (!data.ticks.length) {
    return (
      <Card>
        <CardHeader><CardTitle>Fan-out</CardTitle></CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">
            Nothing dispatched yet. This fills in once a run starts.
          </p>
        </CardContent>
      </Card>
    )
  }

  const { roles, ticks } = data
  const byTick = (t: FanoutTick) =>
    roles.map((r) => t.activations.find((a) => a.role === r) ?? null)

  const parallel = ticks.filter((t) => t.width > 1).length
  const widest = Math.max(...ticks.map((t) => t.width))

  return (
    <Card>
      <CardHeader>
        <CardTitle>Fan-out</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-sm text-muted-foreground mb-3">
          Each column is one routing tick. Roles in the same column were dispatched together and
          ran in parallel. {parallel} of {ticks.length} ticks fanned out to more than one role;
          the widest reached {widest}.
        </p>

        <div className="flex gap-2 overflow-x-auto pb-1">
          {/* Lane labels, aligned to the same row height as the cells. */}
          <div className="shrink-0" style={{ paddingTop: 0 }}>
            {roles.map((r) => (
              <div
                key={r}
                className="text-xs text-muted-foreground text-right pr-1 whitespace-nowrap"
                style={{ height: CELL, marginBottom: GAP, lineHeight: `${CELL}px` }}
              >
                {r}
              </div>
            ))}
          </div>

          <div className="flex" style={{ gap: GAP }}>
            {ticks.map((t) => (
              <div key={t.index} className="flex flex-col" style={{ gap: GAP }}>
                {byTick(t).map((act, i) => (
                  <Cell key={i} act={act} onHover={setHovered} />
                ))}
              </div>
            ))}
          </div>
        </div>

        {/* A fixed-height slot, so hovering doesn't reflow the grid under the cursor. */}
        <div className="mt-3 min-h-[3.5rem] text-sm">
          {hovered ? (
            <div>
              <p className="font-medium">
                {hovered.role}
                <span className="text-muted-foreground font-normal">
                  {" · "}{hovered.status}
                  {hovered.cost_usd != null && ` · $${hovered.cost_usd.toFixed(3)}`}
                  {!!hovered.proposals_filed && ` · ${hovered.proposals_filed} proposal${hovered.proposals_filed === 1 ? "" : "s"}`}
                  {!!hovered.objections_filed && ` · ${hovered.objections_filed} objection${hovered.objections_filed === 1 ? "" : "s"}`}
                </span>
              </p>
              {hovered.summary && (
                <p className="text-muted-foreground mt-0.5 line-clamp-2">{hovered.summary}</p>
              )}
            </div>
          ) : (
            <p className="text-muted-foreground">Hover a cell for what that activation did.</p>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
