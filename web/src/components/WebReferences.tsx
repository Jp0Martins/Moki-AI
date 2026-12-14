import { Fragment, type ReactNode } from 'react'
import { MessageCircleQuestion } from 'lucide-react'
import { useProject } from '../context'
import { focusedConversation, selectWebConversation } from '../web'
import { Button } from './ui'
import type { Operation } from '../model'

export function AskAboutSources({ operation, numbers, disabled }: {
  operation: string; numbers: number[]; disabled?: boolean
}) {
  const { workspace, state, chat, show, stopped } = useProject()
  const focus = { web_operation_id: operation, web_numbers: numbers }
  const cid = focusedConversation(workspace, focus)
  if (!state.models.local || !cid) return null
  const ask = () => {
    if (stopped || disabled || !selectWebConversation({ project_id: workspace.project.id, conversation_id: cid, focus })) return
    show(null)
    chat(true)
  }
  return <Button small icon={MessageCircleQuestion} className="web-ask" disabled={stopped || disabled} onClick={ask}
    title="Usar na conversa com a IA local, sem consultar a internet">
    {numbers.length > 1 ? 'Perguntar sobre os dois' : 'Perguntar ao Moki'}
  </Button>
}

export function renderReferences(text: string, reference?: (number: number) => ReactNode) {
  if (!reference) return text
  return text.split(/\[([1-9]\d{0,2})\]/g).map((part, i) =>
    i % 2 ? <Fragment key={i}>{reference(Number(part))}</Fragment> : part)
}

export function useWebReferences(op?: Operation) {
  const { show, chat } = useProject()
  const results = op?.web?.results
  if (!op || !results?.length) return
  const sources = new Map(results.map(item => [item.number, item]))
  return (number: number) => {
    const ref = sources.get(number)
    if (!ref) return '[' + number + ']'
    return <button className="web-citation" type="button" title={ref.title}
      aria-label={'Abrir referência ' + number + ', ' + ref.title}
      onClick={() => {
        if (window.matchMedia('(max-width: 1120px)').matches) chat(false)
        show({ type: 'web-source', operation: op.id, id: ref.id })
      }}>[{number}]</button>
  }
}
