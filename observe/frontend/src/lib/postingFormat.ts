// Scout writes a posting proposal as prose, sometimes with bullets, usually with
// verification URLs inline ("confirmed live on https://…, aggregator hit was via
// https://…"). Rendered raw that's a wall of text with link soup in the middle of
// sentences, which is what made the summaries unreadable.
//
// This only restructures what's there — splits paragraphs, recognises bullets,
// and compacts URLs to their hostname. It never rewrites, shortens or paraphrases
// a sentence: the point of showing scout's own text is that it's scout's own text.

export type PostingBlock =
  | { kind: "para"; text: string }
  | { kind: "list"; items: string[] }

const BULLET = /^\s*[-•*]\s+/
// Trailing ),.; are punctuation around a link, not part of it.
// Named URL_RE, not URL: a const called URL shadows the global URL class,
// which this very function needs for hostname parsing.
const URL_RE = /https?:\/\/[^\s)]+[^\s).,;:]/g

/** Replace full URLs with their hostname, so a link stops eating a whole line.
 *  The source URL is shown separately as a real link, so nothing is lost. */
export function compactUrls(text: string): string {
  return text.replace(URL_RE, (u) => {
    try {
      return new URL(u).hostname.replace(/^www\./, "")
    } catch {
      return u
    }
  })
}

export function toBlocks(text: string): PostingBlock[] {
  if (!text?.trim()) return []
  const blocks: PostingBlock[] = []

  for (const chunk of text.split(/\n{2,}/)) {
    const lines = chunk.split("\n").map((l) => l.trimEnd()).filter(Boolean)
    if (!lines.length) continue

    // A run of bullet lines becomes one list; anything else stays prose. Mixed
    // chunks split so a lead-in sentence isn't swallowed into the list.
    let buffer: string[] = []
    let items: string[] = []
    const flushPara = () => {
      if (buffer.length) {
        blocks.push({ kind: "para", text: compactUrls(buffer.join(" ").trim()) })
        buffer = []
      }
    }
    const flushList = () => {
      if (items.length) {
        blocks.push({ kind: "list", items: items.map(compactUrls) })
        items = []
      }
    }

    for (const line of lines) {
      if (BULLET.test(line)) {
        flushPara()
        items.push(line.replace(BULLET, "").trim())
      } else {
        flushList()
        buffer.push(line.trim())
      }
    }
    flushPara()
    flushList()
  }
  return blocks
}
