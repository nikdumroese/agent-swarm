import { useState } from "react"
import { Loader2, Plus, Copy } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import type { RunSummary, PackSummary } from "@/lib/types"

function RunCard({ run, isCurrent, onSwitched }: { run: RunSummary; isCurrent: boolean; onSwitched: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function open() {
    if (!window.api) return
    setBusy(true)
    const res = await window.api.openRun(run.path)
    // On success the main process reloads the window at the new server's port,
    // so there's usually nothing left to do here.
    if (!res.ok) { setError(res.error ?? "couldn't switch"); setBusy(false) } else { onSwitched() }
  }

  const open_ = run.proposals.open ?? 0
  const done = run.proposals.done ?? 0

  return (
    <div className={`rounded-lg border p-3 ${isCurrent ? "bg-accent/40" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-medium text-sm flex items-center gap-2">
            <span
              title={run.running ? "a run is active against this directory" : "idle"}
              className={`inline-block size-2 rounded-full shrink-0 ${run.running ? "bg-emerald-500" : "bg-muted-foreground/40"}`}
            />
            <span className="truncate">{run.id}</span>
            {isCurrent && <span className="text-xs font-normal text-muted-foreground">· showing now</span>}
          </p>
          <p className="text-xs text-muted-foreground mt-0.5">
            {run.pack ?? "unknown pack"}
            {run.target ? ` → ${run.target.replace(/^\/Users\/[^/]+/, "~")}` : ""}
          </p>
        </div>
        {!isCurrent && window.api && (
          <Button size="sm" variant="outline" onClick={open} disabled={busy}>
            {busy ? "Opening…" : "Open"}
          </Button>
        )}
      </div>

      {run.goal && <p className="text-sm text-muted-foreground mt-2 line-clamp-2">{run.goal}</p>}

      <p className="text-xs text-muted-foreground mt-2 tabular-nums">
        {run.activations} activations · {open_} open · {done} done
        {run.open_tensions > 0 && ` · ${run.open_tensions} open tension${run.open_tensions === 1 ? "" : "s"}`}
      </p>
      {error && <p className="text-xs text-destructive mt-1">{error}</p>}
    </div>
  )
}

function NewRunForm({ packs, onCreated }: { packs: PackSummary[]; onCreated: () => void }) {
  const [open, setOpen] = useState(false)
  const [runId, setRunId] = useState("")
  const [pack, setPack] = useState(packs[0]?.name ?? "")
  const [target, setTarget] = useState("")
  const [objective, setObjective] = useState("")
  const [state, setState] = useState<"idle" | "saving" | "error">("idle")
  const [error, setError] = useState("")

  async function submit() {
    setState("saving")
    const res = await api.createRun({ run_id: runId, pack, target, objective })
    if (res?.ok) {
      setOpen(false); setRunId(""); setTarget(""); setObjective(""); setState("idle")
      onCreated()
    } else {
      setError(res?.error ?? "couldn't create the run"); setState("error")
    }
  }

  async function browse() {
    if (!window.api) return
    const res = await window.api.pickDirectory()
    if (!res.canceled && res.path) setTarget(res.path)
  }

  if (!open) {
    return (
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        <Plus className="size-4" /> New run
      </Button>
    )
  }

  return (
    <div className="rounded-lg border p-3 space-y-2">
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted-foreground">
          Run id
          <input
            value={runId} onChange={(e) => setRunId(e.target.value)}
            placeholder="job-search-live"
            className="mt-1 w-full h-8 rounded-md border bg-background px-2 text-sm text-foreground"
          />
        </label>
        <label className="text-xs text-muted-foreground">
          Pack
          <select
            value={pack} onChange={(e) => setPack(e.target.value)}
            className="mt-1 w-full h-8 rounded-md border bg-background px-2 text-sm text-foreground"
          >
            {packs.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
          </select>
        </label>
      </div>
      <label className="text-xs text-muted-foreground block">
        Target directory
        <div className="flex gap-2 mt-1">
          <input
            value={target} onChange={(e) => setTarget(e.target.value)}
            placeholder="/Users/you/Documents/dev/some-repo"
            className="flex-1 h-8 rounded-md border bg-background px-2 text-sm text-foreground"
          />
          {window.api && <Button size="sm" variant="outline" onClick={browse}>Browse…</Button>}
        </div>
      </label>
      <label className="text-xs text-muted-foreground block">
        Objective
        <textarea
          value={objective} onChange={(e) => setObjective(e.target.value)}
          rows={3}
          placeholder="What this run is for. The entry role's first activation gets this verbatim."
          className="mt-1 w-full rounded-md border bg-background p-2 text-sm text-foreground"
        />
      </label>
      {state === "error" && <p className="text-xs text-destructive">{error}</p>}
      <div className="flex gap-2">
        <Button size="sm" onClick={submit} disabled={state === "saving" || !runId.trim() || !target.trim() || !objective.trim()}>
          {state === "saving" ? "Creating…" : "Create run"}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Creates the run and seeds the entry role's inbox with the objective. It won't start until you run it.
      </p>
    </div>
  )
}

function NewPackForm({ packs, onCreated }: { packs: PackSummary[]; onCreated: () => void }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState("")
  const [copyFrom, setCopyFrom] = useState(packs[0]?.name ?? "")
  const [state, setState] = useState<"idle" | "saving" | "error">("idle")
  const [error, setError] = useState("")

  async function submit() {
    setState("saving")
    const res = await api.createPack(name, copyFrom)
    if (res?.ok) { setOpen(false); setName(""); setState("idle"); onCreated() }
    else { setError(res?.error ?? "couldn't create the pack"); setState("error") }
  }

  if (!open) {
    return (
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        <Copy className="size-4" /> New pack
      </Button>
    )
  }

  return (
    <div className="rounded-lg border p-3 space-y-2">
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs text-muted-foreground">
          Name
          <input
            value={name} onChange={(e) => setName(e.target.value)}
            placeholder="contract-review"
            className="mt-1 w-full h-8 rounded-md border bg-background px-2 text-sm text-foreground"
          />
        </label>
        <label className="text-xs text-muted-foreground">
          Copy from
          <select
            value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)}
            className="mt-1 w-full h-8 rounded-md border bg-background px-2 text-sm text-foreground"
          >
            {packs.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
          </select>
        </label>
      </div>
      {state === "error" && <p className="text-xs text-destructive">{error}</p>}
      <div className="flex gap-2">
        <Button size="sm" onClick={submit} disabled={state === "saving" || !name.trim()}>
          {state === "saving" ? "Creating…" : "Create pack"}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
      {/* Generating charters from a name would produce something that looks like
          a pack and doesn't work, so a new pack starts as a copy of a working one. */}
      <p className="text-xs text-muted-foreground">
        Copies an existing pack's roles as a starting point. Its charters still describe the
        old job until you edit them on disk.
      </p>
    </div>
  )
}

export function SwarmsView() {
  const { data, error, refresh } = usePolling(api.runs, 5000)

  if (error) return <p className="text-sm text-destructive">Error loading runs: {error}</p>
  if (!data) return <Skeleton className="h-64 rounded-xl" />

  const byPack = data.packs.map((p) => ({
    pack: p,
    runs: data.runs.filter((r) => r.pack === p.name),
  }))
  const orphans = data.runs.filter((r) => !data.packs.some((p) => p.name === r.pack))

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <NewRunForm packs={data.packs} onCreated={refresh} />
        <NewPackForm packs={data.packs} onCreated={refresh} />
        {!window.api && (
          <p className="text-xs text-muted-foreground">
            Switching runs needs the desktop app; in a browser tab, restart the server against another run.
          </p>
        )}
      </div>

      {byPack.map(({ pack, runs }) => (
        <Card key={pack.name}>
          <CardHeader>
            <CardTitle className="flex items-baseline gap-2">
              {pack.name}
              <span className="text-xs font-normal text-muted-foreground">
                {pack.roles.join(" · ")}
              </span>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {runs.length === 0 ? (
              <p className="text-sm text-muted-foreground">No runs yet for this pack.</p>
            ) : (
              runs.map((r) => (
                <RunCard key={r.id} run={r} isCurrent={r.path === data.current} onSwitched={refresh} />
              ))
            )}
          </CardContent>
        </Card>
      ))}

      {orphans.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Runs with no matching pack</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {orphans.map((r) => (
              <RunCard key={r.id} run={r} isCurrent={r.path === data.current} onSwitched={refresh} />
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  )
}

export function RunningElsewhereHint({ runs }: { runs: RunSummary[] }) {
  const others = runs.filter((r) => r.running)
  if (!others.length) return null
  return (
    <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
      <Loader2 className="size-3 animate-spin" />
      {others.length} run{others.length === 1 ? "" : "s"} active
    </p>
  )
}
