// Runs in the renderer's isolated world (contextIsolation: true) — the only
// bridge between the dashboard's web UI and anything native. Two capabilities:
// rendering an HTML string to a real PDF via a native save dialog, and
// switching which run the window is showing (which restarts the Python server
// against a different run directory — something the web page cannot do itself).
// No other Node/Electron API reaches the renderer.
const { contextBridge, ipcRenderer } = require("electron")

contextBridge.exposeInMainWorld("api", {
  exportPdf: (opts) => ipcRenderer.invoke("export-pdf", opts),
  openRun: (runDir) => ipcRenderer.invoke("open-run", runDir),
  pickDirectory: () => ipcRenderer.invoke("pick-directory"),
})
