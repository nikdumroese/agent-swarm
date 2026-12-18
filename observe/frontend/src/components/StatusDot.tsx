const COLORS: Record<string, string> = {
  ok: "bg-emerald-500",
  ok_with_warnings: "bg-amber-500",
  error: "bg-red-500",
}

export function StatusDot({ status }: { status: string }) {
  return <span className={`inline-block size-2 rounded-full ${COLORS[status] ?? "bg-muted-foreground"}`} />
}

const LABEL_COLORS: Record<string, string> = {
  ok: "text-emerald-700 dark:text-emerald-400",
  ok_with_warnings: "text-amber-700 dark:text-amber-400",
  error: "text-red-700 dark:text-red-400",
}

export function StatusLabel({ status }: { status: string }) {
  return <span className={`font-semibold ${LABEL_COLORS[status] ?? ""}`}>{status}</span>
}
