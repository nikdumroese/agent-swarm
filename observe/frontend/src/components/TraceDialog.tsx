import { useEffect, useState } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { api } from "@/lib/api"
import type { Trace } from "@/lib/types"

export function TraceDialog({ traceN, role, onClose }: { traceN: number | null; role: string; onClose: () => void }) {
  const [trace, setTrace] = useState<Trace | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (traceN == null) { setTrace(null); setError(null); return }
    api.trace(traceN).then(setTrace).catch(() => setError("no trace saved for this activation"))
  }, [traceN])

  return (
    <Dialog open={traceN != null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-4xl max-h-[85vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{role} #{traceN}</DialogTitle>
        </DialogHeader>
        {error && <p className="text-sm text-muted-foreground">{error}</p>}
        {trace && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1">Input bundle</h4>
              <pre className="text-xs whitespace-pre-wrap break-words bg-muted rounded-md p-3 max-h-[60vh] overflow-y-auto">{trace.input || "(none)"}</pre>
            </div>
            <div>
              <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1">Output</h4>
              <pre className="text-xs whitespace-pre-wrap break-words bg-muted rounded-md p-3 max-h-[60vh] overflow-y-auto">
                {trace.output ? JSON.stringify(trace.output.result, null, 2) : "(none)"}
              </pre>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
