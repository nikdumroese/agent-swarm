import { useEffect, useRef, useState } from "react"

export function usePolling<T>(fetcher: () => Promise<T>, intervalMs = 3000) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  // Bumping this re-runs the effect, which fetches immediately instead of
  // waiting out the interval — for when an action just changed the data.
  const [nonce, setNonce] = useState(0)
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher

  useEffect(() => {
    let cancelled = false
    async function tick() {
      try {
        const result = await fetcherRef.current()
        if (!cancelled) { setData(result); setError(null) }
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : String(e))
      }
    }
    tick()
    const id = setInterval(tick, intervalMs)
    return () => { cancelled = true; clearInterval(id) }
  }, [intervalMs, nonce])

  return { data, error, refresh: () => setNonce((n) => n + 1) }
}
