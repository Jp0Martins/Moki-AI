import { useQuery } from '@tanstack/react-query'
import { ShieldCheck } from 'lucide-react'
import { request } from '../api'
import { useProject } from '../context'
import { date } from '../model'
import { severity, type Severity } from '../intel'
import { Dialog, ErrorText, Loading } from '../components/ui'

type Result = {
  checked_at: string
  documents: { document_id: string; name: string; error?: string; findings: { severity: Severity; title: string; detail: string }[] }[]
}

/** Contrainteligência sobre os próprios arquivos: o que vazaria se fossem publicados. Nada é alterado. */
export function HygieneDialog() {
  const { path, show } = useProject()
  const query = useQuery({ queryKey: ['moki', 'hygiene', path], queryFn: ({ signal }) => request<Result>(path + '/hygiene', { signal }), refetchInterval: false })
  const data = query.data
  const total = data?.documents.reduce((n, d) => n + d.findings.length, 0) ?? 0
  return <Dialog title="Higiene de metadados" className="large" onClose={() => show(null)} focus="button"
    subtitle="Autoria, revisões, comentários, texto oculto, endereços internos e contatos que um arquivo revelaria ao ser publicado. Conferência em processo isolado, sem alterar os originais.">
    {!data ? query.isError ? <ErrorText>{query.error.message}</ErrorText> : <Loading>Conferindo os arquivos em isolamento…</Loading>
      : <div className="stack">
        <p className="muted"><ShieldCheck/> {data.documents.length} arquivos conferidos em {date(data.checked_at, true)} · {total} achados.</p>
        {data.documents.map(d => <section key={d.document_id} className="hygiene-doc">
          <h3>{d.name}</h3>
          {d.error ? <ErrorText>{d.error}</ErrorText> : d.findings.length ? <ul className="alerts">
            {d.findings.map((f, i) => <li key={i} className={'sev-' + f.severity}>
              <span className="sev">{severity[f.severity]}</span><span><strong>{f.title}</strong> · {f.detail}</span>
            </li>)}
          </ul> : <p className="muted">Nenhum metadado sensível encontrado.</p>}
        </section>)}
      </div>}
  </Dialog>
}
