import { marked } from "marked"

// Builds a standalone, print-ready HTML document from one finalized
// application file (resume.md or cover_letter.md) — system fonts only (no
// network fetch), since this same HTML is loaded into an offscreen Electron
// window for PDF export, not just the on-screen preview.
export function buildResumeHtml(opts: { title: string; markdown: string }): string {
  const body = marked.parse(opts.markdown, { async: false }) as string
  return `<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>${escapeHtml(opts.title)}</title>
<style>
  @page { margin: 20mm 18mm; }
  body {
    font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
    color: #1a1a1a;
    line-height: 1.5;
    font-size: 11pt;
    max-width: 720px;
    margin: 0 auto;
    padding: 24px;
  }
  h1 { font-size: 18pt; margin: 0 0 4px; }
  h2 { font-size: 13pt; margin: 20px 0 6px; border-bottom: 1px solid #ddd; padding-bottom: 3px; }
  h3 { font-size: 11.5pt; margin: 14px 0 4px; }
  p { margin: 0 0 8px; }
  ul { margin: 4px 0 10px; padding-left: 20px; }
  li { margin-bottom: 3px; }
  a { color: #1a1a1a; }
  strong { font-weight: 600; }
</style>
</head>
<body>${body}</body>
</html>`
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!))
}
