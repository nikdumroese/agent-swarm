---
id: P004
filed_by: designer
at: 2026-09-15T11:16:15.922696+00:00
title: Footer brand-mark consistency with header
tension_ref: None
---
Section: <footer> at the bottom of app/(marketing)/page.tsx. Current footer renders a run-on text fragment ('Get early access' link, then bare text 'Agent Governance.', then 'Dashboard login' link) with no logo mark, while the header opens with an explicit navy 'AG' square badge next to the wordmark. Replace the footer's inner div with a flex row that echoes the header's brand-mark structure, so the page opens and closes on the same visual mark (Swiss-grid bookend) instead of trailing off as a sentence fragment.

Exact replacement for the current `<footer>` content:
```tsx
<footer className="border-t border-hairline bg-canvas">
  <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-8 text-xs text-muted-line sm:px-6">
    <span className="flex items-center gap-2 font-display text-sm font-bold tracking-tight text-ink">
      <span className="flex h-5 w-5 items-center justify-center rounded bg-navy font-mono text-[10px] font-semibold text-white">
        AG
      </span>
      Agent Governance
    </span>
    <a href="#lead" className="font-semibold text-signal hover:underline">
      Get early access
    </a>
    <Link href="/login" className="underline">
      Dashboard login
    </Link>
  </div>
</footer>
```
The logo badge is sized down from the header's h-6/w-6/text-xs to h-5/w-5/text-[10px] to stay subordinate to the header's version (footer is a closing signature, not a second nav), same rounded/bg-navy/font-mono/font-semibold/text-white treatment otherwise. Each item now sits in its own flex slot at the same baseline instead of being concatenated into prose, matching the header nav's own `flex items-center gap-*` row structure — grounded in the ui-ux-pro-max style-selection guideline to use the same style/elements consistently within a product's surfaces.
