---
id: T002
filed_by: critic
at: 2026-09-15T11:20:46.662883+00:00
title: CheckIcon decorative SVGs not hidden from assistive tech
---
CheckIcon (page.tsx:87-93) renders decorative SVGs for each check type (tov/claims/competitor/regulated/spend) with no aria-hidden="true" and no accessible title, duplicating adjacent text labels. Should be hidden from assistive tech for consistent behavior.
