import { Children, type ReactNode } from 'react'
import Markdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { renderReferences } from './WebReferences'

const allowed = [
  'p', 'br', 'strong', 'em', 'del', 'ul', 'ol', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
  'pre', 'code', 'hr', 'blockquote', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
]
type Reference = (number: number) => ReactNode

/** Só uma referência numérica resolvida pelo projeto abre a fonte. Não interpreta URLs ou HTML como ações. */
function references(reference: Reference) {
  const render = (children: ReactNode) => Children.map(children, child => {
    if (typeof child !== 'string') return child
    return renderReferences(child, reference)
  })
  return {
    p: ({ children }) => <p>{render(children)}</p>,
    strong: ({ children }) => <strong>{render(children)}</strong>,
    em: ({ children }) => <em>{render(children)}</em>,
    li: ({ children }) => <li>{render(children)}</li>,
    td: ({ children }) => <td>{render(children)}</td>,
    th: ({ children }) => <th>{render(children)}</th>,
    h1: ({ children }) => <h1>{render(children)}</h1>,
    h2: ({ children }) => <h2>{render(children)}</h2>,
    h3: ({ children }) => <h3>{render(children)}</h3>,
  } satisfies Components
}

export default function MarkdownText({ children, reference }: { children: string; reference?: Reference }) {
  if (children.length > 160000) return <pre className="long-report">{children}</pre>
  return <div className="prose">
    <Markdown skipHtml unwrapDisallowed allowedElements={allowed} remarkPlugins={[remarkGfm]}
      components={{
        table: props => <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela rolável"><table>{props.children}</table></div>,
        ...(reference ? references(reference) : {}),
      }}>
      {children}
    </Markdown>
  </div>
}
