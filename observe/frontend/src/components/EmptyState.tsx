import type { LucideIcon } from "lucide-react"
import { Button } from "@/components/ui/button"

// A bare sentence floating at the top-left of an otherwise blank page reads
// as "this broke", not "there's nothing here yet" — every empty state gets
// the same centred icon + explanation, and an action when there's genuinely
// one worth offering.
export function EmptyState({ icon: Icon, title, description, action }: {
  icon: LucideIcon
  title: string
  description?: string
  action?: { label: string; onClick: () => void }
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-16 px-6">
      <div className="rounded-full bg-muted p-3 mb-3">
        <Icon className="size-5 text-muted-foreground" />
      </div>
      <p className="text-sm font-medium">{title}</p>
      {description && <p className="text-sm text-muted-foreground mt-1 max-w-sm">{description}</p>}
      {action && (
        <Button size="sm" variant="outline" className="mt-4" onClick={action.onClick}>
          {action.label}
        </Button>
      )}
    </div>
  )
}
