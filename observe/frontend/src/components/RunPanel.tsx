import { useEffect, useState } from "react"
import { Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { relativeTime, exactTime } from "@/lib/format"
import { StatusDot } from "./StatusDot"

export function RunPanel() {
  const { data: state } = usePolling(api.state, 5000)
  const { data: status } = usePolling(api.runStatus, 1500)
  const [selectedRoles, setSelectedRoles] = useState<Set<string> | null>(null)
  const [maxActivations, setMaxActivations] = useState(5)
  const [error, setError] = useState<string | null>(null)
  const [starting, setStarting] = useState(false)

  // Default every role to selected once we know what they are — only once,
  // so toggling a checkbox doesn't get stomped by the next poll tick.
  useEffect(() => {
    if (state?.roles && selectedRoles === null) setSelectedRoles(new Set(state.roles))
  }, [state?.roles, selectedRoles])

  function toggleRole(role: string) {
    setSelectedRoles((prev) => {
      const next = new Set(prev)
      if (next.has(role)) next.delete(role)
      else next.add(role)
      return next
    })
  }

  async function handleStart() {
    setError(null)
    setStarting(true)
    try {
      const allSelected = state?.roles && selectedRoles?.size === state.roles.length
      const roles = allSelected ? null : Array.from(selectedRoles ?? [])
      await api.startRun(maxActivations, roles)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setStarting(false)
    }
  }

  async function handleStop() {
    setError(null)
    try {
      await api.stopRun()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const running = status?.running ?? false
  const allRoles = state?.roles ?? []
  const allSelected = selectedRoles !== null && selectedRoles.size === allRoles.length
  const statusText = running
    ? "running"
    : status?.returncode == null ? "idle"
    : status.returncode === 0 ? "finished" : `exited ${status.returncode}`
  const statusTone = running ? "ok_with_warnings" : status?.returncode && status.returncode !== 0 ? "error" : "ok"

  const completed = status?.completed ?? 0
  const maxActs = status?.max_activations ?? null
  const inFlight = status?.in_flight ?? []
  // The cap is a hard stop, not a target — a run very often drains early
  // because nothing is left activatable. So this is "how much of the budget
  // is spent", never a promise of how much work remains.
  const pct = maxActs ? Math.min(100, Math.round((completed / maxActs) * 100)) : 0

  return (
    <div>
      {/* Status belongs on the same line as the label it describes — it was
          wrapping to its own row because a flex class was fighting the Card
          primitive's grid header. */}
      <div className="flex items-center gap-2 mb-2 px-1">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Run</h2>
        <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <StatusDot status={statusTone} />
          {statusText}
        </span>
      </div>

      <div className="rounded-lg border bg-card p-4 space-y-4">
        {running && (
          <div className="space-y-2 pb-1">
            <div className="flex items-baseline justify-between text-sm">
              <span className="font-medium tabular-nums">
                {completed}{maxActs ? ` / ${maxActs}` : ""} activations
              </span>
              {status?.started_at && (
                <span className="text-xs text-muted-foreground" title={exactTime(status.started_at)}>
                  {relativeTime(status.started_at).replace(" ago", " elapsed")}
                </span>
              )}
            </div>

            <div className="h-1.5 rounded-full bg-muted overflow-hidden">
              <div
                className="h-full bg-foreground/70 transition-[width] duration-500"
                style={{ width: `${pct}%` }}
              />
            </div>

            {inFlight.length > 0 ? (
              <div className="space-y-1 pt-1">
                {inFlight.map((f) => (
                  <div key={`${f.n}-${f.role}`} className="flex items-center justify-between gap-2 text-xs">
                    <span className="flex items-center gap-1.5 min-w-0">
                      {/* A role can run for minutes; a static label would look
                          identical to a stalled one. */}
                      <Loader2 className="size-3 shrink-0 animate-spin text-muted-foreground" />
                      <span className="truncate">{f.role}</span>
                    </span>
                    <span className="text-muted-foreground tabular-nums shrink-0" title={exactTime(f.started_at)}>
                      {relativeTime(f.started_at).replace(" ago", "")}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground pt-1">Working out which roles go next.</p>
            )}

            {status?.adopted && (
              <p className="text-xs text-muted-foreground">
                Started outside this window. Progress comes from the run's own files.
              </p>
            )}
          </div>
        )}

        <div>
          <div className="flex items-baseline justify-between mb-2">
            <Label className="text-xs uppercase tracking-wide text-muted-foreground">Roles</Label>
            <button
              type="button"
              className="text-xs text-muted-foreground hover:text-foreground disabled:opacity-50"
              disabled={running}
              onClick={() => setSelectedRoles(allSelected ? new Set() : new Set(allRoles))}
            >
              {allSelected ? "Clear all" : "Select all"}
            </button>
          </div>
          <div className="space-y-1">
            {allRoles.map((role) => (
              <label
                key={role}
                className="flex items-center gap-2 text-sm py-0.5 cursor-pointer has-[:disabled]:cursor-not-allowed has-[:disabled]:opacity-50"
              >
                <Checkbox
                  checked={selectedRoles?.has(role) ?? true}
                  onCheckedChange={() => toggleRole(role)}
                  disabled={running}
                />
                {role}
              </label>
            ))}
          </div>
        </div>

        <div>
          <Label htmlFor="max-activations" className="text-xs uppercase tracking-wide text-muted-foreground mb-2 block">
            Max activations
          </Label>
          <Input
            id="max-activations"
            type="number"
            min={1}
            className="w-24"
            value={maxActivations}
            disabled={running}
            onChange={(e) => setMaxActivations(Math.max(1, Number(e.target.value) || 1))}
          />
          <p className="text-xs text-muted-foreground mt-1.5">A hard stop. The run ends after this many activations.</p>
        </div>

        <div className="flex gap-2">
          <Button
            size="sm"
            onClick={handleStart}
            disabled={running || starting || selectedRoles?.size === 0}
          >
            {starting ? "Starting…" : "Start run"}
          </Button>
          <Button size="sm" variant="outline" onClick={handleStop} disabled={!running}>
            Stop
          </Button>
        </div>

        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}

        {status?.started_at && (
          <p className="text-xs text-muted-foreground" title={exactTime(status.started_at)}>
            Started {relativeTime(status.started_at)}
            {status.roles ? ` · ${status.roles.join(", ")}` : ""}
          </p>
        )}

        {status && status.recent_output.length > 0 && (
          <pre className="text-xs whitespace-pre-wrap break-words bg-muted rounded-md p-3 max-h-40 overflow-y-auto">
            {status.recent_output.join("\n")}
          </pre>
        )}
      </div>
    </div>
  )
}
