import { useState } from "react"
import { AlertTriangle } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { api } from "@/lib/api"
import { relativeTime, exactTime } from "@/lib/format"
import type { Frontmatter } from "@/lib/types"

// No role will ever mechanically resolve a pure informational tension (a
// skill-gap flag like "posting wants X not in PROFILE.md" isn't something
// any role can act on — only a human reading it and deciding "fine, proceed
// anyway" or "actually let's not pursue this"). Resolving is the human
// equivalent of what a role does when it references a tension from a
// finished proposal — same mechanism, just human-initiated.
export function TensionCard({ tension, onResolved }: { tension: Frontmatter; onResolved: () => void }) {
  const [noting, setNoting] = useState(false)
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function doResolve() {
    setBusy(true)
    setError(null)
    try {
      await api.resolveTension(String(tension.id), note.trim())
      onResolved()
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't resolve this. Try again.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex gap-3 px-4 py-3">
      <AlertTriangle className="size-4 shrink-0 mt-0.5 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-2">
          <p className="text-sm font-medium">{String(tension.title ?? "Untitled")}</p>
          <span
            className="text-xs text-muted-foreground shrink-0 ml-auto tabular-nums"
            title={exactTime(String(tension.at ?? ""))}
          >
            {relativeTime(String(tension.at ?? ""))}
          </span>
        </div>
        <p className="text-sm text-muted-foreground mt-1 leading-relaxed">{tension.body}</p>
        <p className="text-xs text-muted-foreground mt-1.5">filed by {String(tension.filed_by ?? "unknown")}</p>

        {noting && (
          <Textarea
            className="mt-2"
            placeholder="Why you're resolving this. Optional, and kept on the record."
            value={note}
            onChange={(e) => setNote(e.target.value)}
            disabled={busy}
            autoFocus
          />
        )}
        <div className="flex gap-2 mt-2">
          {/* Outline, not solid: acknowledging a flag is not the same class of
              action as kicking off a run, and shouldn't wear the same button. */}
          <Button size="sm" variant="outline" onClick={doResolve} disabled={busy}>
            {busy ? "Resolving…" : "Resolve"}
          </Button>
          {!noting && (
            <Button size="sm" variant="ghost" onClick={() => setNoting(true)} disabled={busy}>
              Add a note
            </Button>
          )}
        </div>
        {error && <p role="alert" className="text-sm text-destructive mt-2">{error}</p>}
      </div>
    </div>
  )
}
