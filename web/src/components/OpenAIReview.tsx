import { useEffect, useState } from 'react'
import { ChevronDown, CircleAlert, RotateCcw } from 'lucide-react'
import { message, request } from '../api'
import { useProject } from '../context'
import { usd } from '../model'
import { Button, Dialog, DialogActions, ErrorText, Loading } from './ui'

export type ReviewRequest = { content: string; conversation_id: string | null }
type Preview = { input: string; instructions: string; fingerprint: string }

function PreviewText({ title, text, open = false }: { title: string; text: string; open?: boolean }) {
  return <details open={open}>
    <summary>{title}<ChevronDown/></summary>
    <pre tabIndex={0} aria-label={title} role="region">{text}</pre>
  </details>
}

export function OpenAIReview({ review, disabled, onClose, onApprove }: {
  review: ReviewRequest; disabled: boolean; onClose: () => void; onApprove: (fingerprint: string) => void
}) {
  const { project, state, path } = useProject()
  const [preview, setPreview] = useState<Preview>()
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    setPreview(undefined)
    setError('')
    if (disabled) return
    // Apenas o servidor local recebe o rascunho. Cancelar descarta inclusive respostas tardias.
    const controller = new AbortController()
    const { signal } = controller
    void request<Preview>(path + '/preview', { method: 'POST', body: review, signal })
      .then(data => {
        if (signal.aborted) return
        if (!data || typeof data.input !== 'string' || !data.input.trim()
          || typeof data.instructions !== 'string' || !data.instructions.trim()
          || typeof data.fingerprint !== 'string' || !/^[0-9a-f]{64}$/.test(data.fingerprint)) {
          throw new Error('Prévia incompleta. Tente prepará-la novamente.')
        }
        setPreview(data)
      }).catch(err => { if (!signal.aborted) setError(message(err)) })
    return () => controller.abort()
  }, [disabled, attempt, path, review])

  return <Dialog title="Revisar envio à OpenAI" className="wide openai-review" onClose={onClose} focus=".dialog-heading button">
    <form className="form" onSubmit={e => {
      e.preventDefault()
      if (preview && !disabled) onApprove(preview.fingerprint)
    }}>
      <p>Após sua autorização, o Moki enviará estes dados do projeto <strong>{project.name}</strong> à OpenAI. A prévia é preparada localmente.</p>
      <div className="notice warning"><CircleAlert/><span>
        <code>{state.models_info?.openai || 'OpenAI'}</code> · Esta chamada pode gerar cobrança.
        {state.budget.per_call_reserve != null && ' Reserva máxima de ' + usd(state.budget.per_call_reserve, true) + '.'}
      </span></div>
      {disabled ? <ErrorText>O envio ficou indisponível. Feche esta janela e confira a conversa.</ErrorText>
        : error ? <>
          <ErrorText>{error}</ErrorText>
          <Button icon={RotateCcw} onClick={() => setAttempt(a => a + 1)}>Preparar prévia novamente</Button>
        </> : preview ? <div className="review-payload">
          <PreviewText title="Mensagem e contexto" text={preview.input} open/>
          <PreviewText title="Instruções do agente" text={preview.instructions}/>
        </div> : <Loading>Preparando a prévia local…</Loading>}
      <p className="hint">O servidor mascara formatos reconhecidos de e-mail, telefone, URL e CPF. Isso não garante anonimato. Revise os dados sensíveis. A autorização vale apenas para este envio.</p>
      <DialogActions submit="Autorizar e enviar" onClose={onClose} disabled={disabled || !preview}/>
    </form>
  </Dialog>
}
