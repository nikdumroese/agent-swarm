import { useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader } from "@/components/ui/card"
import { Textarea } from "@/components/ui/textarea"
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import type { Job } from "@/lib/types"
import { api } from "@/lib/api"
import { STAGE_LABELS, STAGE_VARIANT } from "@/lib/jobDisplay"
import { JobDetailBody } from "./JobDetailBody"

export function JobCard({ job, reviewed, withActions, onChanged }: {
  job: Job
  reviewed: boolean
  withActions: boolean
  onChanged: () => void
}) {
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState("")
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const actionable = withActions && job.stage !== "rejected" && job.stage !== "finalized"

  async function doApprove() {
    setBusy(true)
    setActionError(null)
    try {
      await api.markReviewed(job.id)
      onChanged()
    } catch (e) {
      setActionError(e instanceof Error ? e.message : "Couldn't mark this reviewed. Try again.")
    } finally {
      setBusy(false)
    }
  }

  async function doReject() {
    if (!reason.trim()) return
    setBusy(true)
    setActionError(null)
    try {
      await api.reject(job.id, reason.trim())
      setConfirmOpen(false)
      setRejecting(false)
      setReason("")
      onChanged()
    } catch (e) {
      setConfirmOpen(false)
      setActionError(e instanceof Error ? e.message : "Couldn't file the rejection. Try again.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader className="flex-row items-start justify-between gap-2 space-y-0">
        <div>
          <h3 className="font-semibold">{job.role || "(role unspecified)"}</h3>
          <p className="text-sm text-muted-foreground">
            {job.company} · <span className="font-mono text-xs">{job.id}</span>
            {reviewed && <Badge variant="secondary" className="ml-2">reviewed</Badge>}
          </p>
        </div>
        <Badge variant={STAGE_VARIANT[job.stage] ?? "outline"}>{STAGE_LABELS[job.stage] ?? job.stage}</Badge>
      </CardHeader>
      <CardContent className="space-y-3">
        <JobDetailBody job={job} />

        {actionable && (
          <div className="space-y-2 pt-2">
            <div className="flex gap-2">
              <Button size="sm" onClick={doApprove} disabled={busy}>
                {busy ? "Saving…" : "Looks good"}
              </Button>
              <Button size="sm" variant="outline" onClick={() => setRejecting((v) => !v)} disabled={busy}>
                Reject
              </Button>
            </div>
            {rejecting && (
              <div className="space-y-2">
                <Textarea
                  placeholder="Why? Required. This becomes the recorded objection."
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  disabled={busy}
                />
                <Button size="sm" variant="destructive" disabled={!reason.trim() || busy} onClick={() => setConfirmOpen(true)}>
                  Confirm reject
                </Button>
              </div>
            )}
            {actionError && (
              <p role="alert" className="text-sm text-destructive">{actionError}</p>
            )}
          </div>
        )}

        <AlertDialog open={confirmOpen} onOpenChange={setConfirmOpen}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Reject {job.company}?</AlertDialogTitle>
              <AlertDialogDescription>
                This files a real objection and stops the pipeline from progressing this item further. Reason: "{reason}"
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={busy}>Cancel</AlertDialogCancel>
              <AlertDialogAction onClick={doReject} disabled={busy}>
                {busy ? "Rejecting…" : "Reject"}
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </CardContent>
    </Card>
  )
}
