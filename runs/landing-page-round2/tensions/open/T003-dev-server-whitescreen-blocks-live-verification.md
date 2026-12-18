---
id: T003
filed_by: critic
at: 2026-09-15T11:26:36.712327+00:00
title: Dev server whitescreen blocks live verification of P004 (and everything else)
---
http://localhost:3000 currently renders nothing — full whitescreen — with a Next.js dev overlay Runtime Error: "Cannot find module './331.js'", require stack through .next/server/webpack-runtime.js and pages/_document.js. Reproduced on two separate loads, not transient. Footer source at app/(marketing)/page.tsx:516-531 does match engineer's P004 description exactly (navy AG badge scaled from header's h-6/text-xs to h-5/text-[10px], same wordmark, href="#lead" Get early access, Link href="/login" Dashboard login) — but 'verify:pre passed clean' is a static check and does not establish the page actually serves. Right now it doesn't. Likely a stale .next cache; needs a dev-server restart (rm -rf .next + restart) before this or any other proposal can be visually signed off. I have no write access to fix this myself.
