import { XCircle } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { EmptyState } from "./EmptyState"

const FUNNEL_LABELS: Record<string, string> = {
  sourced: "Sourced", passed_screening: "Passed screening", drafting: "Drafted",
  draft_ready_to_finalize: "Ready to finalize", finalized: "Finalized",
}
const FUNNEL_ORDER = ["sourced", "passed_screening", "drafting", "draft_ready_to_finalize", "finalized"]

// Sequential, single-hue encoding (more = darker) using the theme's own
// --foreground token via opacity, not a separate hardcoded color ramp — this
// way the bar fill stays correctly contrasted against the card surface in
// both light and dark mode automatically.
function barOpacity(value: number, max: number): number {
  if (max <= 0) return 0.35
  return 0.35 + 0.55 * (value / max)
}

function FunnelBar({ label, value, max }: { label: string; value: number; max: number }) {
  const pct = max > 0 ? Math.round((value / max) * 100) : 0
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className="w-36 shrink-0 text-muted-foreground">{label}</span>
      <div className="flex-1 h-5 rounded-sm bg-muted overflow-hidden">
        <div
          className="h-full rounded-sm transition-[width]"
          style={{ width: `${pct}%`, backgroundColor: "var(--foreground)", opacity: barOpacity(value, max) }}
        />
      </div>
      <span className="w-6 text-right font-medium tabular-nums">{value}</span>
    </div>
  )
}

function DayRow({ label, byDay }: { label: string; byDay: Record<string, number> }) {
  const days = Object.keys(byDay).sort()
  const total = Object.values(byDay).reduce((a, b) => a + b, 0)
  const max = Math.max(...Object.values(byDay), 1)

  if (!days.length) {
    return (
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-muted-foreground">{label}</span>
        <span className="text-muted-foreground">none yet</span>
      </div>
    )
  }

  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-medium tabular-nums">{total}</span>
      </div>
      {/* One day of data is a number, not a trend. Drawing it as a bar makes
          a single full-width block — the one-bar "chart" that restates the
          figure beside it with extra ink. */}
      {days.length === 1 ? (
        <p className="text-xs text-muted-foreground mt-0.5">on {days[0]}</p>
      ) : (
        <>
          <div className="flex items-end gap-1 h-10 mt-1.5">
            {days.map((d) => (
              <div
                key={d}
                className="flex-1 min-w-1.5 rounded-t-sm"
                style={{
                  height: `${Math.max(3, (byDay[d] / max) * 40)}px`,
                  backgroundColor: "var(--foreground)",
                  opacity: barOpacity(byDay[d], max),
                }}
                title={`${d}: ${byDay[d]}`}
              />
            ))}
          </div>
          <div className="flex justify-between text-[10px] text-muted-foreground mt-1">
            <span>{days[0].slice(5)}</span>
            <span>{days[days.length - 1].slice(5)}</span>
          </div>
        </>
      )}
    </div>
  )
}

export function AnalyticsView() {
  const { data, error } = usePolling(api.analytics, 5000)

  if (error) return <p className="text-sm text-destructive">Error loading analytics: {error}</p>
  if (!data) {
    return (
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Skeleton className="h-64 lg:col-span-2 rounded-xl" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    )
  }

  const maxFunnel = Math.max(...FUNNEL_ORDER.map((k) => data.funnel[k] ?? 0), 1)
  const sourced = data.funnel.sourced ?? 0
  const finalized = data.funnel.finalized ?? 0
  const rejected = data.funnel.rejected ?? 0

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Funnel</CardTitle></CardHeader>
          <CardContent className="space-y-2.5">
            {FUNNEL_ORDER.map((k) => (
              <FunnelBar key={k} label={FUNNEL_LABELS[k]} value={data.funnel[k] ?? 0} max={maxFunnel} />
            ))}
            {/* Rejected isn't a funnel step — it's everything that left the
                funnel. Same row shape as the steps above would imply it's one
                of them, so it reads as a summary line instead. */}
            <div className="pt-3 mt-1 border-t text-sm text-muted-foreground">
              <span className="font-medium text-foreground tabular-nums">{rejected}</span> dropped out along the way ·{" "}
              <span className="font-medium text-foreground tabular-nums">{finalized}</span> of{" "}
              <span className="tabular-nums">{sourced}</span> sourced made it through
            </div>
          </CardContent>
        </Card>

        {/* Was two cards both titled "per day", each showing a single number
            — which is neither "per day" nor a comparison. One card, both
            series, honest about however many days of data actually exist. */}
        <Card>
          <CardHeader><CardTitle>Activity</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <DayRow label="Sourced" byDay={data.sourced_by_day} />
            <DayRow label="Finalized" byDay={data.finalized_by_day} />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader><CardTitle>Why postings were rejected</CardTitle></CardHeader>
        <CardContent className="p-0">
          {data.rejections.length === 0 ? (
            <EmptyState icon={XCircle} title="Nothing rejected yet" />
          ) : (
            <div className="divide-y">
              {data.rejections.map((r, i) => (
                <div key={i} className="px-4 py-3">
                  <p className="text-sm font-medium">
                    {r.company} <span className="text-muted-foreground font-normal">· {r.role}</span>
                  </p>
                  <p className="text-sm text-muted-foreground mt-1 leading-relaxed">
                    {r.reason ?? "(no reason recorded)"}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
