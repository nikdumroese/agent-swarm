import { useState } from "react"
import { ChevronRight, Check } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import type { Job } from "@/lib/types"
import { STAGE_LABELS, STAGE_VARIANT } from "@/lib/jobDisplay"
import { relativeTime, exactTime } from "@/lib/format"
import { JobDetailBody } from "./JobDetailBody"

export function JobRow({ job, reviewed, defaultOpen = false, showStage = true }: {
  job: Job
  reviewed?: boolean
  defaultOpen?: boolean
  /** Off when every row in the section shares one stage — a "Rejected" badge
   *  on every row under a heading that already says REJECTED is just noise. */
  showStage?: boolean
}) {
  const [open, setOpen] = useState(defaultOpen)

  return (
    <div className="border-b last:border-0">
      <button
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="w-full flex items-center gap-3 py-2.5 px-3 text-left hover:bg-accent/50 transition-colors"
      >
        <ChevronRight className={`size-3.5 shrink-0 text-muted-foreground transition-transform ${open ? "rotate-90" : ""}`} />
        <span className="font-medium text-sm truncate">{job.role || "(role unspecified)"}</span>
        <span className="text-sm text-muted-foreground truncate">{job.company}</span>
        <span className="flex-1 min-w-4" />
        {/* "reviewed" is a personal bookkeeping flag, not pipeline state — it
            shouldn't wear the same pill as the stage badge and compete with it. */}
        {reviewed && (
          <span className="hidden sm:flex items-center gap-1 text-xs text-muted-foreground shrink-0" title="You marked this reviewed">
            <Check className="size-3" /> reviewed
          </span>
        )}
        <span
          className="hidden md:inline text-xs text-muted-foreground tabular-nums shrink-0 w-16 text-right"
          title={exactTime(job.at)}
        >
          {relativeTime(job.at)}
        </span>
        {showStage && (
          <Badge variant={STAGE_VARIANT[job.stage] ?? "outline"} className="shrink-0">
            {STAGE_LABELS[job.stage] ?? job.stage}
          </Badge>
        )}
      </button>
      {open && (
        <div className="pb-4 pl-9 pr-3">
          <JobDetailBody job={job} />
        </div>
      )}
    </div>
  )
}
