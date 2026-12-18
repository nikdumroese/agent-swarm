import ReactMarkdown from "react-markdown"

// Renders markdown as actual formatted text (headings, bold, lists) instead
// of raw "# Heading" / "- bullet" syntax sitting in a <pre> block. Mapped to
// explicit classes rather than pulling in @tailwindcss/typography — this is
// the only place in the app markdown shows up, so a full prose plugin would
// be a new dependency for one component.
export function MarkdownContent({ children }: { children: string }) {
  return (
    <div className="text-sm space-y-2">
      <ReactMarkdown
        components={{
          h1: (p) => <h1 className="text-lg font-semibold mt-4 first:mt-0" {...p} />,
          h2: (p) => <h2 className="text-base font-semibold mt-3 first:mt-0" {...p} />,
          h3: (p) => <h3 className="text-sm font-semibold mt-2 first:mt-0" {...p} />,
          p: (p) => <p className="leading-relaxed" {...p} />,
          ul: (p) => <ul className="list-disc list-outside pl-5 space-y-1" {...p} />,
          ol: (p) => <ol className="list-decimal list-outside pl-5 space-y-1" {...p} />,
          li: (p) => <li className="leading-relaxed" {...p} />,
          strong: (p) => <strong className="font-semibold text-foreground" {...p} />,
          a: (p) => <a className="text-primary underline underline-offset-2" target="_blank" rel="noopener noreferrer" {...p} />,
          hr: () => <hr className="my-3 border-border" />,
          code: (p) => <code className="text-xs bg-muted rounded px-1 py-0.5 font-mono" {...p} />,
        }}
      >
        {children}
      </ReactMarkdown>
    </div>
  )
}
