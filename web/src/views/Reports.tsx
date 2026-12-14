import { lazy, Suspense, useState } from 'react'
import { ArrowLeft, ChevronRight, Download, FileChartColumn, Plus, Printer, Waypoints } from 'lucide-react'
import { useWebReferences } from '../components/WebReferences'
import { post, refresh } from '../api'
import { useAction, useProject } from '../context'
import { date, downloadText, matches, type Report } from '../model'
import { Button, CopyText, Dialog, DialogActions, Empty, Heading, Loading, SearchField } from '../components/ui'

const MarkdownText = lazy(() => import('../components/Markdown'))

export function Reports() {
  const { workspace, route, tab, show, locked } = useProject()
  const [term, setTerm] = useState('')
  const reports = workspace.reports.filter(r => matches(term, r.title, r.content))
  const report = workspace.reports.find(r => r.id === route.item)
  const reference = useWebReferences(workspace.operations.find(op => op.id === report?.operation_id))
  if (report) return <section className="stack">
    <button className="back" onClick={() => tab('reports')}><ArrowLeft/>Todos os relatórios</button>
    <header className="section-title report-tools">
      <time dateTime={report.created_at}>{date(report.created_at, true)}</time>
      <div className="actions">
        {report.operation_id && <Button small icon={Waypoints} onClick={() => tab('operations', report.operation_id!)}>Ver operação</Button>}
        <Button small icon={Download} onClick={() => downloadText(report.content, 'moki-' + report.id.slice(0, 8) + '.md')}>Baixar .md</Button>
        <Button small icon={Printer} onClick={() => window.print()}>Imprimir</Button>
        <CopyText label="Copiar Markdown" value={report.content}/>
      </div>
    </header>
    <article className="box report-paper"><Suspense fallback={<Loading/>}><MarkdownText reference={reference}>{report.content}</MarkdownText></Suspense></article>
  </section>
  return <div className="stack">
    <Heading pose="happy" title="Relatórios" description="Revise o resultado de operações ou reúna as evidências do projeto.">
      <Button kind="primary" icon={Plus} disabled={locked || workspace.evidence.length === 0} onClick={() => show({ type: 'report' })}>Gerar relatório</Button>
    </Heading>
    {workspace.reports.length > 0 && <SearchField label="Buscar nos relatórios" value={term} onChange={setTerm}/>}
    {reports.length ? <div className="rows">{reports.map(r =>
      <button className="row-main" key={r.id} onClick={() => tab('reports', r.id)}>
        <span className="tile-icon"><FileChartColumn/></span>
        <span className="row-label"><strong className="truncate">{r.title}</strong>
          <small>{r.operation_id ? 'Operação' : 'Projeto'} · {date(r.created_at)}</small></span>
        <ChevronRight/>
      </button>)}</div> :
      term ? <Empty title="Sem resultados" action={<Button onClick={() => setTerm('')}>Limpar busca</Button>}/> :
        <Empty title="Nenhum relatório por enquanto" pose="body" mood="rest"
          action={<Button onClick={() => tab('evidence')}>Ver evidências</Button>}>Adicione evidências ou aguarde a conclusão de uma operação para consultar o relatório.</Empty>}
  </div>
}

export function ReportForm() {
  const { workspace, project, path, tab, show, notify, locked } = useProject()
  const { run, busy, error } = useAction()
  const [title, setTitle] = useState('Dossiê · ' + project.name)
  const close = () => show(null)
  const submit = () => run(async () => {
    const result = await post<Report>(path + '/reports', { title: title.trim() })
    await refresh()
    tab('reports', result?.id)
    notify('Relatório gerado.')
  })
  return <Dialog title="Gerar relatório" onClose={close} busy={busy}
    subtitle={`O relatório reunirá todos os registros atuais do projeto (${workspace.evidence.length}), com fontes e classificação.${''}`}>
    <form className="form" onSubmit={e => { e.preventDefault(); void submit() }}>
      <label>Título<input required maxLength={160} value={title} onChange={e => setTitle(e.target.value)}/></label>
      <DialogActions error={error} busy={busy} onClose={close} disabled={locked || !title.trim()} submit="Gerar relatório"/>
    </form>
  </Dialog>
}

