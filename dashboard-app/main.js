// Electron shell for the agent-swarm dashboard. Does no rendering or data
// logic of its own — it spawns the existing observe/server.py (the same
// Python HTTP server you'd run manually) as a child process and shows its
// pages in a native window. All dashboard behavior lives in
// observe/server.py + observe/frontend/, unchanged; this file only owns
// process lifecycle (spawn on launch, pick a free port, wait for
// readiness, kill on quit) and a run-folder picker.
const { app, BrowserWindow, Menu, dialog, shell, Notification, ipcMain } = require("electron")
const { spawn } = require("node:child_process")
const net = require("node:net")
const fs = require("node:fs")
const fsp = require("node:fs/promises")
const path = require("node:path")
const http = require("node:http")

// Where the real agent-swarm repo lives.
//
// The packaged app used to point SWARM_ROOT at its own Resources folder, with
// the repo copied in via extraResources. That made it read a *snapshot* of
// runs/ frozen at build time, write into its own bundle, and fail to start
// runs at all because .venv was never bundled. A dashboard showing stale data
// is worse than no dashboard, so the packaged app now works against the live
// repo on disk, exactly like dev mode does.
//
// Resolution order: explicit env var, then a remembered choice, then the
// conventional location, then ask. Validated by looking for the files that
// actually have to be there.
const ROOT_FILE = path.join(app.getPath("userData"), "swarm-root.json")
const DEFAULT_ROOT = path.join(app.getPath("home"), "Documents", "dev", "agent-swarm")

function isSwarmRoot(p) {
  return !!p && fs.existsSync(path.join(p, "observe", "server.py"))
      && fs.existsSync(path.join(p, "runs"))
}

function rememberedRoot() {
  try {
    const { swarmRoot } = JSON.parse(fs.readFileSync(ROOT_FILE, "utf8"))
    return swarmRoot
  } catch {
    return null
  }
}

function saveRoot(p) {
  try {
    fs.mkdirSync(path.dirname(ROOT_FILE), { recursive: true })
    fs.writeFileSync(ROOT_FILE, JSON.stringify({ swarmRoot: p }))
  } catch {
    // Not fatal — we just ask again next launch.
  }
}

function resolveSwarmRoot() {
  if (!app.isPackaged) return path.join(__dirname, "..")
  for (const candidate of [process.env.AGENT_SWARM_ROOT, rememberedRoot(), DEFAULT_ROOT]) {
    if (isSwarmRoot(candidate)) return candidate
  }
  return null  // createWindow() prompts
}

let SWARM_ROOT = resolveSwarmRoot()
let RUNS_DIR = SWARM_ROOT ? path.join(SWARM_ROOT, "runs") : null

// Asks for the repo once, when none of the usual locations worked. Returns
// false if the person cancels, which is a reason to quit rather than run
// against nothing.
async function promptForSwarmRoot() {
  const { response } = await dialog.showMessageBox({
    type: "question",
    buttons: ["Choose folder…", "Quit"],
    defaultId: 0,
    title: "Where is agent-swarm?",
    message: "Couldn't find the agent-swarm repo.",
    detail: `Looked in ${DEFAULT_ROOT}. Pick the folder containing observe/ and runs/.`,
  })
  if (response === 1) return false
  const { canceled, filePaths } = await dialog.showOpenDialog({
    properties: ["openDirectory"],
    title: "Select the agent-swarm repo",
  })
  if (canceled || !isSwarmRoot(filePaths[0])) return false
  SWARM_ROOT = filePaths[0]
  RUNS_DIR = path.join(SWARM_ROOT, "runs")
  saveRoot(SWARM_ROOT)
  return true
}

// A packaged build picks up build/icon.icns automatically (electron-builder
// convention). Dev mode (`npm start`, plain `electron .`) shows a generic
// "Electron" name/icon unless set explicitly here — app.getName() otherwise
// falls back to package.json's `name` field, not `productName`.
app.setName("Agent Swarm Dashboard")
// The About panel reads Electron's own bundle metadata in dev, so it would say
// "Electron <version>" even with the menu label fixed. These are the fields it
// actually renders.
app.setAboutPanelOptions({
  applicationName: "Agent Swarm Dashboard",
  applicationVersion: require("./package.json").version,
  credits: "Local dashboard for agent-swarm runs.",
})
if (!app.isPackaged && process.platform === "darwin" && app.dock) {
  app.dock.setIcon(path.join(__dirname, "build", "icon.png"))
}

let serverProcess = null
let mainWindow = null
let runWatcher = null
let wasRunning = false

// Which run the app reopens on launch. Remembering the last one you actually
// opened, rather than always taking the most recently modified directory:
// mtime changes whenever *any* run writes a file, so with two runs going, a
// background run on an unrelated pack would silently steal the window and the
// app would come back showing something you never asked for.
const LAST_RUN_FILE = path.join(app.getPath("userData"), "last-run.json")

function rememberRun(runDir) {
  try {
    fs.mkdirSync(path.dirname(LAST_RUN_FILE), { recursive: true })
    fs.writeFileSync(LAST_RUN_FILE, JSON.stringify({ runDir }))
  } catch {
    // Not being able to remember is a small annoyance, not a reason to fail a launch.
  }
}

function mostRecentRunDir() {
  if (!fs.existsSync(RUNS_DIR)) return null
  const entries = fs.readdirSync(RUNS_DIR, { withFileTypes: true })
    .filter((e) => e.isDirectory())
    .map((e) => {
      const p = path.join(RUNS_DIR, e.name)
      return { path: p, mtime: fs.statSync(p).mtimeMs }
    })
    .sort((a, b) => b.mtime - a.mtime)
  return entries[0]?.path ?? null
}

function pickDefaultRunDir() {
  try {
    const { runDir } = JSON.parse(fs.readFileSync(LAST_RUN_FILE, "utf8"))
    if (runDir && fs.existsSync(runDir)) return runDir
  } catch {
    // No memory yet, or the run was deleted — fall through to most-recent.
  }
  return mostRecentRunDir()
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer()
    srv.unref()
    srv.on("error", reject)
    srv.listen(0, "127.0.0.1", () => {
      const { port } = srv.address()
      srv.close(() => resolve(port))
    })
  })
}

function waitForServer(port, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs
  return new Promise((resolve, reject) => {
    const tryOnce = () => {
      http.get(`http://127.0.0.1:${port}/api/state`, (res) => {
        res.resume()
        if (res.statusCode === 200) resolve()
        else retry()
      }).on("error", retry)
    }
    const retry = () => {
      if (Date.now() > deadline) return reject(new Error("server did not become ready in time"))
      setTimeout(tryOnce, 300)
    }
    tryOnce()
  })
}

function getJSON(port, path) {
  return new Promise((resolve, reject) => {
    http.get(`http://127.0.0.1:${port}${path}`, (res) => {
      let body = ""
      res.on("data", (chunk) => { body += chunk })
      res.on("end", () => {
        try { resolve(JSON.parse(body)) } catch (e) { reject(e) }
      })
    }).on("error", reject)
  })
}

// A native OS notification the moment a run you started from the dashboard's
// Run panel finishes — the whole point of running it as a background
// subprocess instead of staring at a terminal. Polls /api/run/status (cheap,
// local, no new dependency) rather than having server.py push anything; the
// dashboard's own UI already polls the same endpoint for its own display, so
// this is just a second, independent consumer of state that already exists.
function watchRunStatus(port) {
  if (runWatcher) clearInterval(runWatcher)
  wasRunning = false
  runWatcher = setInterval(async () => {
    try {
      const status = await getJSON(port, "/api/run/status")
      if (wasRunning && !status.running) {
        const outcome = status.returncode === 0 ? "finished" : `exited with code ${status.returncode}`
        const notif = new Notification({
          title: "Agent swarm run finished",
          body: status.roles ? `${outcome} — roles: ${status.roles.join(", ")}` : outcome,
        })
        notif.on("click", () => {
          if (mainWindow) { mainWindow.show(); mainWindow.focus() }
        })
        notif.show()
      }
      wasRunning = status.running
    } catch {
      // server not reachable this tick (e.g. mid-restart on a run switch) —
      // skip silently, next tick will pick the real state back up.
    }
  }, 2000)
}

async function startServerFor(runDir) {
  if (serverProcess) {
    serverProcess.kill()
    serverProcess = null
  }
  const port = await getFreePort()
  const serverScript = path.join(SWARM_ROOT, "observe", "server.py")
  serverProcess = spawn("python3", [serverScript, runDir, String(port)], {
    cwd: SWARM_ROOT,
    stdio: "pipe",
  })
  serverProcess.stderr.on("data", (d) => console.error(`[observe/server.py] ${d}`))
  await waitForServer(port)
  watchRunStatus(port)
  return port
}

async function openRun(runDir) {
  try {
    const port = await startServerFor(runDir)
    rememberRun(runDir)
    mainWindow.loadURL(`http://127.0.0.1:${port}/`)
  } catch (err) {
    dialog.showErrorBox("Couldn't start the dashboard server", String(err))
  }
}

// Renders an HTML string to a real PDF via a hidden, offscreen window (never
// shown, never navigable by the user) and a native save dialog — the
// renderer never touches the filesystem directly; this is the only path a
// PDF export can take. Returns {canceled: true} if the user backs out of the
// save dialog, otherwise {canceled: false, path}.
async function exportPdf({ html, suggestedName }) {
  const { canceled, filePath } = await dialog.showSaveDialog(mainWindow, {
    title: "Save as PDF",
    defaultPath: suggestedName || "document.pdf",
    filters: [{ name: "PDF", extensions: ["pdf"] }],
  })
  if (canceled || !filePath) return { canceled: true }

  const renderWin = new BrowserWindow({ show: false, webPreferences: { offscreen: true } })
  try {
    await renderWin.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`)
    const pdfBuffer = await renderWin.webContents.printToPDF({
      printBackground: true,
      pageSize: "A4",
      preferCSSPageSize: true,
    })
    await fsp.writeFile(filePath, pdfBuffer)
    return { canceled: false, path: filePath }
  } finally {
    renderWin.destroy()
  }
}

async function promptForRun() {
  const result = await dialog.showOpenDialog(mainWindow, {
    title: "Open a run directory",
    defaultPath: RUNS_DIR,
    properties: ["openDirectory"],
  })
  if (!result.canceled && result.filePaths[0]) await openRun(result.filePaths[0])
}

function buildMenu() {
  const template = [
    // macOS puts the app menu first and, if the template doesn't supply one,
    // generates it from the running *bundle* — which under `npm start` is
    // Electron.app. That's why the menu bar read "Electron", "About Electron",
    // "Quit Electron" despite app.setName(): setName can't rename a bundle.
    // Supplying the item explicitly makes macOS use app.getName() instead.
    ...(process.platform === "darwin"
      ? [{
          label: app.getName(),
          submenu: [
            { role: "about", label: `About ${app.getName()}` },
            { type: "separator" },
            { role: "hide", label: `Hide ${app.getName()}` },
            { role: "hideOthers" },
            { role: "unhide" },
            { type: "separator" },
            { role: "quit", label: `Quit ${app.getName()}` },
          ],
        }]
      : []),
    {
      label: "File",
      submenu: [
        { label: "Open Run…", accelerator: "CmdOrCtrl+O", click: () => promptForRun() },
        { label: "Reload", accelerator: "CmdOrCtrl+R", click: () => mainWindow.reload() },
        { type: "separator" },
        { role: "close" },
      ],
    },
    {
      label: "Edit",
      submenu: [{ role: "copy" }, { role: "selectAll" }],
    },
    {
      label: "View",
      submenu: [{ role: "reload" }, { role: "toggleDevTools" }, { role: "resetZoom" }, { role: "zoomIn" }, { role: "zoomOut" }],
    },
  ]
  Menu.setApplicationMenu(Menu.buildFromTemplate(template))
}

async function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 840,
    title: "Agent Swarm Dashboard",
    icon: path.join(__dirname, "build", "icon.png"),
    webPreferences: { contextIsolation: true, nodeIntegration: false, preload: path.join(__dirname, "preload.js") },
  })
  // Keep external links (e.g. a job posting URL) opening in the real browser,
  // not inside this app's window.
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url)
    return { action: "deny" }
  })

  const runDir = pickDefaultRunDir()
  if (!runDir) {
    dialog.showErrorBox("No runs found", `No run directories found under ${RUNS_DIR}. Create one with scripts/init_run.py first, then use File > Open Run…`)
    return
  }
  await openRun(runDir)
}

ipcMain.handle("export-pdf", (_event, opts) => exportPdf(opts))

// Switching runs means pointing the Python server at a different run directory,
// which only the main process can do. Restricted to directories directly under
// runs/ so a compromised renderer can't aim the server at an arbitrary path.
ipcMain.handle("open-run", async (_event, runDir) => {
  const resolved = path.resolve(String(runDir || ""))
  if (path.dirname(resolved) !== path.resolve(RUNS_DIR) || !fs.existsSync(resolved)) {
    return { ok: false, error: `not a run directory under ${RUNS_DIR}` }
  }
  await openRun(resolved)
  return { ok: true }
})

ipcMain.handle("pick-directory", async () => {
  const { canceled, filePaths } = await dialog.showOpenDialog(mainWindow, {
    title: "Choose the target directory",
    properties: ["openDirectory", "createDirectory"],
  })
  return canceled ? { canceled: true } : { canceled: false, path: filePaths[0] }
})

app.whenReady().then(async () => {
  // Without a repo there is nothing to serve, so settle this before any window
  // opens rather than showing an empty dashboard and failing later.
  if (!SWARM_ROOT && !(await promptForSwarmRoot())) {
    app.quit()
    return
  }
  buildMenu()
  createWindow()
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow()
  })
})

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit()
})

app.on("before-quit", () => {
  if (runWatcher) clearInterval(runWatcher)
  if (serverProcess) serverProcess.kill()
})
