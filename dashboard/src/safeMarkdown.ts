export function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export interface RenderedLine {
  kind: 'h1' | 'h2' | 'li' | 'code' | 'p'
  text: string
}

export function parseSafeMarkdown(md: string): RenderedLine[] {
  const escaped = escapeHtml(md)
  return escaped.split('\n').map((line) => {
    if (line.startsWith('# ')) return { kind: 'h1', text: line.slice(2) }
    if (line.startsWith('## ')) return { kind: 'h2', text: line.slice(3) }
    if (line.startsWith('- ')) return { kind: 'li', text: line.slice(2) }
    if (line.startsWith('```')) return { kind: 'code', text: line }
    return { kind: 'p', text: line }
  })
}
