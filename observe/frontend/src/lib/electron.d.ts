// window.api only exists when this page is loaded inside the Electron
// dashboard-app shell (via preload.js) — the same server.py also serves
// plain browser tabs, where it's undefined. Every call site must check for
// it before use.
export {}

declare global {
  interface Window {
    api?: {
      exportPdf: (opts: { html: string; suggestedName?: string }) => Promise<{ canceled: boolean; path?: string }>
      /** Point the window at a different run. Restarts the Python server, so
       *  the page reloads; only run directories under runs/ are accepted. */
      openRun: (runDir: string) => Promise<{ ok: boolean; error?: string }>
      pickDirectory: () => Promise<{ canceled: boolean; path?: string }>
    }
  }
}
