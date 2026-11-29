// Minimal, text-only markdown renderer for AI answers and digests. No raw HTML is
// ever inserted. `[Email #id]` citations become pin buttons that call onCitation.
import type { ReactNode } from 'react';

/** Keeps ISO dates (2026-12-15) on one line; browsers otherwise break them at the hyphen. */
function noBreakDates(text: string, key: string | number): ReactNode[] {
  return text.split(/(\d{4}-\d{2}-\d{2})/g).map((t, j) => (j % 2 ? <span key={`${key}-${j}`} className="nowrap">{t}</span> : t));
}

function parsePlainInline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={i}>{noBreakDates(part.slice(2, -2), i)}</strong>;
    if (part.startsWith('`') && part.endsWith('`')) return <code key={i}>{part.slice(1, -1)}</code>;
    return noBreakDates(part, i);
  });
}

function parseInline(text: string, onCitation: (id: number) => void): ReactNode[] {
  return text.split(/(\[Email\s+#\d+\])/gi).filter(Boolean).flatMap((part, index) => {
    const citation = part.match(/^\[Email\s+#(\d+)\]$/i);
    if (!citation) return parsePlainInline(part).map((node, j) => <span key={`${index}-${j}`}>{node}</span>);
    const id = Number(citation[1]);
    return [
      <button key={`${index}-${id}`} type="button" className="pin" onClick={() => onCitation(id)}
        title={`Show source: email #${id}`} aria-label={`Source: email ${id}`}>#{id}</button>,
    ];
  });
}

export function renderMarkdown(text: string, onCitation: (id: number) => void): ReactNode[] {
  const lines = text.split('\n');
  const nodes: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    const bullet = line.match(/^\s*[-*]\s+(.+)$/);
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/);
    if (bullet || ordered) {
      const isOrdered = Boolean(ordered);
      const items: ReactNode[] = [];
      while (i < lines.length) {
        const item = isOrdered ? lines[i].match(/^\s*\d+[.)]\s+(.+)$/) : lines[i].match(/^\s*[-*]\s+(.+)$/);
        if (!item) break;
        items.push(<li key={i}>{parseInline(item[1], onCitation)}</li>);
        i += 1;
      }
      const List = isOrdered ? 'ol' : 'ul';
      nodes.push(<List key={`list-${i}`}>{items}</List>);
      continue;
    }
    if (line.startsWith('#### ')) nodes.push(<h5 key={i}>{parseInline(line.slice(5), onCitation)}</h5>);
    else if (line.startsWith('### ')) nodes.push(<h4 key={i}>{parseInline(line.slice(4), onCitation)}</h4>);
    else if (line.startsWith('## ')) nodes.push(<h3 key={i}>{parseInline(line.slice(3), onCitation)}</h3>);
    else if (line.startsWith('# ')) nodes.push(<h2 key={i}>{parseInline(line.slice(2), onCitation)}</h2>);
    else if (/^---+$/.test(line.trim())) nodes.push(<hr key={i} />);
    else if (line.trim()) nodes.push(<p key={i}>{parseInline(line, onCitation)}</p>);
    else nodes.push(<div key={i} className="gap" />);
    i += 1;
  }
  return nodes;
}

