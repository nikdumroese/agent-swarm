import { useEffect, useState } from "react"
import { Home, LayoutGrid, Briefcase, CheckCircle2, BarChart3, FileCheck, Loader2, Boxes } from "lucide-react"
import { usePolling } from "@/hooks/usePolling"
import { api } from "@/lib/api"
import { HomeView } from "@/components/HomeView"
import { Overview } from "@/components/Overview"
import { JobsView } from "@/components/JobsView"
import { ApprovalsView } from "@/components/ApprovalsView"
import { AnalyticsView } from "@/components/AnalyticsView"
import { ApplicationsView } from "@/components/ApplicationsView"
import { SwarmsView } from "@/components/SwarmsView"

type ViewId = "home" | "overview" | "jobs" | "approvals" | "applications" | "analytics" | "swarms"

const VIEWS: { id: ViewId; label: string; description: string; icon: typeof LayoutGrid }[] = [
  { id: "home", label: "Home", description: "What's running, and what needs a decision from you.", icon: Home },
  { id: "jobs", label: "Jobs", description: "Every posting scout has sourced, and where it stands.", icon: Briefcase },
  { id: "approvals", label: "Approvals", description: "Items still in flight. Reject to stop work, or mark one reviewed.", icon: CheckCircle2 },
  { id: "applications", label: "Applications", description: "Finalized applications, ready for you to review and send.", icon: FileCheck },
  { id: "analytics", label: "Analytics", description: "Funnel, rejection reasons, and sourcing trend over time.", icon: BarChart3 },
  { id: "overview", label: "Overview", description: "Activation timeline, board state, and swarm-level evals.", icon: LayoutGrid },
  { id: "swarms", label: "Swarms", description: "Every pack and run on this machine. Switch between them, or start a new one.", icon: Boxes },
]

function App() {
  const { data: state } = usePolling(api.state, 4000)
  const { data: jobsData } = usePolling(api.jobs, 4000)
  const { data: runStatus } = usePolling(api.runStatus, 4000)
  const [view, setView] = useState<ViewId>("home")

  useEffect(() => {
    if (state?.run_id) document.title = `${state.run_id} · agent-swarm`
  }, [state?.run_id])

  // Every sidebar count means the same thing: items waiting on you. Mixing
  // "3 need review" with "8 exist in total" in identical styling makes the
  // number meaningless — you can't tell at a glance whether it's a to-do or
  // a total. Browse-everything views (Jobs, Analytics, Overview) get none.
  const unreviewedApprovals = jobsData?.jobs.filter(
    (j) => j.stage !== "rejected" && j.stage !== "finalized" && !jobsData.reviewed[j.id]
  ).length ?? 0
  const unreviewedFinalized = jobsData?.jobs.filter(
    (j) => j.stage === "finalized" && !jobsData.reviewed[j.id]
  ).length ?? 0
  const homeCount = (state?.tensions.open.length ?? 0) + unreviewedApprovals + unreviewedFinalized + (runStatus?.rate_limited ? 1 : 0)
  const COUNTS: Partial<Record<ViewId, number>> = {
    home: homeCount, approvals: unreviewedApprovals, applications: unreviewedFinalized,
  }

  const active = VIEWS.find((v) => v.id === view)!

  return (
    <div className="min-h-screen bg-background flex">
      <aside className="w-56 shrink-0 border-r flex flex-col">
        <div className="px-4 py-4">
          <p className="font-semibold text-sm leading-tight">Agent Swarm</p>
          <p className="text-xs text-muted-foreground truncate mt-0.5">{state?.run_id ?? "…"}</p>
          {/* Without this you can only tell a run is going by sitting on Home
              — every other view gives no sign the swarm is working. */}
          {runStatus?.running && (
            <div className="mt-2 space-y-0.5">
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <Loader2 className="size-3 shrink-0 animate-spin" />
                <span className="tabular-nums">
                  {runStatus.completed ?? 0}
                  {runStatus.max_activations ? `/${runStatus.max_activations}` : ""}
                </span>
                <span className="truncate">
                  {runStatus.in_flight.length
                    ? runStatus.in_flight.map((f) => f.role).join(", ")
                    : "routing"}
                </span>
              </p>
              {/* A run started from a terminal looks identical to one started
                  here, except this dashboard didn't spawn it — so Stop still
                  works, but saying where it came from avoids the "why is it
                  running when I didn't press anything" confusion. */}
              {runStatus.adopted && (
                <p className="text-xs text-muted-foreground pl-[18px]">started outside the app</p>
              )}
            </div>
          )}
          {/* Another run on the machine draws on the same session quota as this
              one, and two runs against one directory double every activation.
              Neither is visible from a dashboard pinned to a single run. */}
          {!!runStatus?.other_runs?.length && (
            <div className="mt-2 rounded-md border px-2 py-1.5">
              <p className="text-xs font-medium">Also running on this machine</p>
              {runStatus.other_runs.map((r) => (
                <p key={r.pid} className="text-xs text-muted-foreground truncate">
                  {r.run} <span className="tabular-nums">· pid {r.pid}</span>
                </p>
              ))}
            </div>
          )}
        </div>
        <nav className="px-2 space-y-0.5" aria-label="Views">
          {VIEWS.map((v) => {
            const Icon = v.icon
            const isActive = v.id === view
            const count = COUNTS[v.id]
            return (
              <button
                key={v.id}
                onClick={() => setView(v.id)}
                aria-current={isActive ? "page" : undefined}
                className={`w-full flex items-center gap-2.5 rounded-md px-2.5 py-1.5 text-sm text-left transition-colors ${
                  isActive ? "bg-accent text-accent-foreground font-medium" : "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
                }`}
              >
                <Icon className="size-4 shrink-0" />
                <span className="flex-1">{v.label}</span>
                {!!count && <span className="text-xs tabular-nums">{count}</span>}
              </button>
            )
          })}
        </nav>
      </aside>

      <div className="flex-1 min-w-0">
        <header className="border-b sticky top-0 bg-background/95 backdrop-blur z-10 px-6 py-4">
          <h1 className="text-xl font-semibold tracking-tight">{active.label}</h1>
          <p className="text-sm text-muted-foreground mt-0.5">{active.description}</p>
        </header>
        <main className="px-6 py-6">
          {view === "home" && <HomeView onNavigate={setView} />}
          {view === "overview" && <Overview />}
          {view === "jobs" && <JobsView />}
          {view === "approvals" && <ApprovalsView />}
          {view === "applications" && <ApplicationsView />}
          {view === "analytics" && <AnalyticsView />}
          {view === "swarms" && <SwarmsView />}
        </main>
      </div>
    </div>
  )
}

export default App
