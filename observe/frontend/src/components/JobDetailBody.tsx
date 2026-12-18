import { useState } from "react"
import { ExternalLink } from "lucide-react"
import { Button } from "@/components/ui/button"
import type { Job, Objection } from "@/lib/types"
import { api } from "@/lib/api"
import { MarkdownContent } from "./MarkdownContent"
import { buildResumeHtml } from "@/lib/resumeHtml"
import { toBlocks, compactUrls } from "@/lib/postingFormat"

// A role can object on a fair reading of the criteria and still be wrong, because the
// criteria were too narrow. Only the person doing the job can settle that, so the
// override lives here next to the reasoning rather than in a separate admin screen.
// The objection is archived with the reason, never deleted.
function ObjectionRow({ objection }: { objection: Objection }) {
  const [state, setState] = useState<"idle" | "asking" | "saving" | "done" | "error">("idle")
  const [reason, setReason] = useState("")

  if (state === "done") {
    return (
      <p className="text-muted-foreground">
        <span className="line-through">{objection.role}: {objection.reason}</span>{" "}
        <span className="text-foreground">— overridden.</span>
      </p>
    )
  }

  async function submit() {
    setState("saving")
    const res = await api.withdrawObjection(objection.proposal_id, objection.role ?? "", reason)
    setState(res?.ok ? "done" : "error")
  }

  return (
    <div className="space-y-1.5">
      <p className="text-muted-foreground">
        <strong className="text-foreground">{objection.role}:</strong> {objection.reason}
      </p>
      {state === "asking" ? (
        <div className="flex items-center gap-2">
          <input
            autoFocus
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && reason.trim()) submit() }}
            placeholder="Why is this objection wrong?"
            className="flex-1 h-8 rounded-md border bg-background px-2 text-sm"
          />
          <Button size="sm" onClick={submit} disabled={!reason.trim()}>Override</Button>
          <Button size="sm" variant="ghost" onClick={() => setState("idle")}>Cancel</Button>
        </div>
      ) : (
        <button
          onClick={() => setState("asking")}
          disabled={state === "saving"}
          className="text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground disabled:opacity-50"
        >
          {state === "saving" ? "Overriding…" : state === "error" ? "Failed — try again" : "Override this objection"}
        </button>
      )}
    </div>
  )
}

const FILE_TITLES: Record<string, string> = {
  "resume.md": "Resume",
  "cover_letter.md": "Cover Letter",
}

function fileTitle(name: string) {
  return FILE_TITLES[name] ?? name.replace(/\.md$/, "").replace(/[_-]/g, " ")
}

function ExportPdfButton({ job, fileName, text }: { job: Job; fileName: string; text: string }) {
  const [state, setState] = useState<"idle" | "saving" | "error">("idle")
  if (!window.api) return null // not running inside the desktop app — plain browser tab, no native save path

  async function handleExport() {
    setState("saving")
    try {
      const title = `${job.company} ${fileTitle(fileName)}`
      const html = buildResumeHtml({ title, markdown: text })
      const slug = `${job.company}-${fileTitle(fileName)}`.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")
      await window.api!.exportPdf({ html, suggestedName: `${slug}.pdf` })
      setState("idle")
    } catch {
      setState("error")
    }
  }

  return (
    <Button size="sm" variant="outline" onClick={handleExport} disabled={state === "saving"}>
      {state === "saving" ? "Saving…" : state === "error" ? "Couldn't save. Try again." : `Download ${fileTitle(fileName)} as PDF`}
    </Button>
  )
}

// The one action every job view needs and previously buried at the very
// bottom of the card as a bare, easy-to-miss underlined URL competing with
// objection text for attention. This is the thing you actually click to go
// read the real ad or apply, so it gets its own row, an icon, and real
// label text — not a raw URL string standing in for a button.
function SourceLink({ url }: { url: string }) {
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline underline-offset-2"
    >
      <ExternalLink className="size-3.5" />
      View posting
    </a>
  )
}

// Real reasoning screener already wrote about this posting — the hard-
// criteria pass/fail and the caveats (comp unverified, scope stretch, that
// kind of thing). Not a fabricated match score: no role in this pack computes
// a numeric fit, so showing one would be inventing precision nobody checked.
// This is the actual sentence, labeled plainly as whose judgment it is.
function FitAssessment({ text }: { text: string }) {
  return (
    <div className="rounded-md border bg-muted/40 px-3 py-2">
      <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground mb-1">
        Screener's read
      </p>
      <p className="text-sm leading-relaxed">{compactUrls(text)}</p>
    </div>
  )
}

// Without this, deciding on a posting meant opening the source link and reading
// the whole ad — for every posting, one at a time. Scout already quotes the
// posting text when it files, so this is only surfacing text that was on disk
// the whole time. Nothing here is generated or inferred: a summary that
// paraphrased the ad could quietly drop the detail the decision turns on.
function PostingSummary({ job }: { job: Job }) {
  // The posting itself is the thing being judged, so it is never clamped — it's
  // the reason this panel exists. Scout's rationale and its verification notes
  // are both commentary *about* the posting: useful, but they were pushing the
  // posting down the card and competing with it for attention.
  const [showWhy, setShowWhy] = useState(false)
  const [showSourcing, setShowSourcing] = useState(false)
  const { description, sourcing, why, context, comp_hint } = job.posting
  const hasTopStrip = !!(context || comp_hint || job.source_url)
  const showAssessment = !!job.screener_assessment && job.stage !== "rejected"
  if (!description && !why && !hasTopStrip && !showAssessment) return null

  const blocks = toBlocks(description)

  return (
    <div className="space-y-3">
      {hasTopStrip && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-xs">
          {comp_hint && (
            <span className="rounded-md border px-1.5 py-0.5 font-medium tabular-nums">{comp_hint}</span>
          )}
          {context && <span className="text-muted-foreground">{compactUrls(context.split("\n")[0])}</span>}
          {job.source_url && <SourceLink url={job.source_url} />}
        </div>
      )}

      {/* Suppressed once rejected: the objection below is the real, authoritative
          reason by then, and screener's note can be a drive-by mention from an
          activation that was mostly screening *other* postings — showing it
          alongside a clear rejection just adds a second, less decisive voice. */}
      {showAssessment && <FitAssessment text={job.screener_assessment!} />}

      {!!blocks.length && (
        <div className="space-y-2">
          {blocks.map((b, i) =>
            b.kind === "list" ? (
              <ul key={i} className="space-y-1">
                {b.items.map((item, j) => (
                  <li key={j} className="text-sm leading-relaxed flex gap-2">
                    <span className="text-muted-foreground shrink-0">·</span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p key={i} className="text-sm leading-relaxed">{b.text}</p>
            ),
          )}
        </div>
      )}

      {/* Both toggles on one row: they're the same kind of thing (context about
          the posting rather than the posting), and stacking them as two separate
          blocks gave them more weight than they've earned. */}
      {(why || sourcing) && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap gap-x-3 gap-y-1">
            {why && (
              <button
                onClick={() => setShowWhy((v) => !v)}
                className="text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground"
              >
                {showWhy ? "Hide why scout filed it" : "Why scout filed it"}
              </button>
            )}
            {sourcing && (
              <button
                onClick={() => setShowSourcing((v) => !v)}
                className="text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground"
              >
                {showSourcing ? "Hide how it was verified" : "How it was verified"}
              </button>
            )}
          </div>
          {showWhy && (
            <p className="text-sm text-muted-foreground leading-relaxed">{compactUrls(why)}</p>
          )}
          {showSourcing && (
            <p className="text-xs text-muted-foreground leading-relaxed">{compactUrls(sourcing)}</p>
          )}
        </div>
      )}
    </div>
  )
}

// The read-only detail content for one job — source link, objections,
// finalized-application viewer. Shared between JobRow (Jobs/Applications, an
// expandable single line) and JobCard (Approvals, always-expanded with
// action buttons) so the two views never drift on what "the detail" means.
export function JobDetailBody({ job }: { job: Job }) {
  const [showApp, setShowApp] = useState(job.stage === "finalized")
  const allObjections = [...job.objections, ...job.draft_objections]

  return (
    <div className="space-y-3">
      <PostingSummary job={job} />
      {allObjections.length > 0 && (
        <div className="text-sm space-y-2">
          {allObjections.map((o, i) => (
            <ObjectionRow key={`${o.proposal_id}-${o.role}-${i}`} objection={o} />
          ))}
        </div>
      )}

      {job.application ? (
        <div>
          <button
            onClick={() => setShowApp((v) => !v)}
            className="text-sm text-primary underline underline-offset-2"
          >
            {showApp ? "Hide" : "View"} finalized application
          </button>
          {showApp && (
            <div className="space-y-4 mt-2">
              {Object.entries(job.application.files).map(([name, text]) => (
                <div key={name}>
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <p className="text-xs uppercase tracking-wide text-muted-foreground font-semibold">{fileTitle(name)}</p>
                    <ExportPdfButton job={job} fileName={name} text={text} />
                  </div>
                  <div className="border rounded-md p-3 bg-muted/40">
                    <MarkdownContent>{text}</MarkdownContent>
                  </div>
                </div>
              ))}
              <p className="text-xs text-muted-foreground font-mono">{job.application.path}</p>
            </div>
          )}
        </div>
      ) : job.stage === "finalized" ? (
        <p className="text-sm text-muted-foreground">Finalized, but there's no manifest.json to read. This one was written before manifest tracking existed.</p>
      ) : null}
    </div>
  )
}
