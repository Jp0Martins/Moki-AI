import { lazy, Suspense, useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  AlertTriangle, ArrowLeft, ArrowRight, BadgeCheck, Ban, Bookmark, ChevronRight, CirclePause,
  CirclePlay, Clock, Crosshair, Download, FileText, Link2, Plus, RefreshCw, Radar, Save, Scale, ShieldAlert, ShieldCheck,
  Sparkles, Trash2,
} from 'lucide-react'
import { endpoint, post, refresh, request } from '../api'
import { useAction, useApp, useProject } from '../context'
import { date, matches } from '../model'
import {
  cadences, credibilityText, gradeText, listOf, missionStatus, requirementStatus, severity, targetTypes, when,
  type ArchiveEntry, type ArchiveKind, type Asset, type Assessment, type IntelIndex, type IntelItem, type MissionDetail,
  type MissionPreview, type MissionRequest, type MissionSummary, type TargetType,
} from '../intel'
import { Button, CopyText, Dialog, DialogActions, Digest, Empty, ErrorText, Heading, Hint, IconButton, Loading, Mark, Moki, SearchField, SectionTitle, Source, type Mood } from '../components/ui'

const MissionGraph = lazy(() => import('./MissionGraph'))
const MarkdownText = lazy(() => import('../components/Markdown'))

function useIndex() {
  return useQuery({
    queryKey: ['moki', 'intel'],
    queryFn: ({ signal }) => request<IntelIndex>('/intel', { signal }),
    refetchInterval: q => q.state.data?.missions.some(m => m.round && ['queued', 'running'].includes(m.round.status)) ? 2500 : 8000,
  })
}

function Status({ mission }: { mission: Pick<MissionSummary, 'status' | 'round'> }) {
  const running = mission.status === 'active' && mission.round && ['queued', 'running'].includes(mission.round.status)
  return <span className={'chip mission-' + (running ? 'running' : mission.status)}>{running ? 'Em rodada' : missionStatus[mission.status]}</span>
}

function Refs({ numbers, open }: { numbers: number[]; open?: (n: number) => void }) {
  if (!numbers.length) return null
  return <span className="refs">{numbers.slice(0, 8).map(n => open
    ? <button key={n} className="ref" onClick={() => open(n)} title={'Abrir fonte ' + n}>[{n}]</button>
    : <span key={n} className="ref">[{n}]</span>)}{numbers.length > 8 && <small>+{numbers.length - 8}</small>}</span>
}

export function MissionCard({ mission, onOpen }: { mission: MissionSummary; onOpen: () => void }) {
  const progress = mission.round && ['queued', 'running'].includes(mission.round.status) ? mission.round : null
  return <button className="mission-card" onClick={onOpen}>
    <span className="mission-card-top">
      <span className="mission-type">{targetTypes[mission.target_type].label}</span>
      <Status mission={mission}/>
    </span>
    <strong className="truncate">{mission.target}</strong>
    <small className="clamp">{mission.objective}</small>
    {progress
      ? <span className="mission-progress"><progress value={progress.completed} max={progress.total || 1}/>
        <small className="truncate">{progress.current || 'Na fila'} · {progress.completed}/{progress.total}</small></span>
      : <span className="mission-stats">
        <span><b>{mission.answered}/{mission.requirements}</b> requisitos</span>
        <span className={mission.high ? 'hot' : ''}><b>{mission.high}</b> alertas altos</span>
        <span><b>{mission.item_count}</b> fontes</span>
      </span>}
    <span className="mission-foot">
      <span>Rodada {mission.rounds}/{mission.max_rounds}</span>
      <span>{mission.status === 'active' && mission.next_round ? 'Próxima ' + when(mission.next_round) : mission.stop_reason || date(mission.updated_at)}</span>
      <ChevronRight/>
    </span>
  </button>
}

export function IntelPage() {
  const { go, show, state, online } = useApp()
  const query = useIndex()
  const [term, setTerm] = useState('')
  if (!query.data) return query.isError ? <ErrorText>{query.error.message}</ErrorText> : <Loading>Abrindo missões…</Loading>
  const { missions, assets, sources } = query.data
  const shown = missions.filter(m => matches(term, m.target, m.objective, m.title))
  const blocked = !online || state.emergency
  const known = new Map(state.projects.map(p => [p.id, p]))
  const order = [...new Set(shown.map(m => m.project_id))]
  const groups = order.map(pid => ({ pid, project: known.get(pid), items: shown.filter(m => m.project_id === pid) }))
  return <div className="stack-xl intel-page">
    <Heading pose="search" mood="curious" kicker="Inteligência e contrainteligência" title="Missões"
      description="Todo trabalho acontece dentro de um projeto. Cada projeto tem seu objetivo e reúne as missões que o completam — coleta OSINT persistente com fontes graduadas e julgamentos estimativos.">
      <Button kind="primary" icon={Plus} disabled={blocked} onClick={() => show({ type: 'mission' })}>Nova missão</Button>
    </Heading>
    <section aria-label="Missões por projeto">
      <div className="filters">
        {missions.length > 0 && <SearchField label="Filtrar missões" value={term} onChange={setTerm}/>}
        <span className="meta-inline">{missions.filter(m => m.status === 'active').length} ativas · {missions.length} em {groups.length} projeto{groups.length === 1 ? '' : 's'}</span>
      </div>
      {groups.length ? <div className="stack-lg">{groups.map(g => <div key={g.pid} className="mission-group">
        <button className="mission-group-head" onClick={() => go({ pid: g.pid, page: 'overview' })} title="Abrir o projeto">
          {g.project ? <Mark project={g.project}/> : <span className="mark-fallback"><Crosshair/></span>}
          <span className="truncate">{g.project?.name || 'Projeto'}</span>
          <small>{g.items.length} missã{g.items.length === 1 ? 'o' : 'es'}</small><ChevronRight/>
        </button>
        <div className="mission-grid">
          {g.items.map(m => <MissionCard key={m.id} mission={m} onOpen={() => go({ pid: m.project_id, page: 'intel', item: m.id })}/>)}
        </div>
      </div>)}</div> : <Empty title={term ? 'Nenhuma missão corresponde ao filtro.' : 'Nenhuma missão ainda'} mood="curious"
        action={!term && <Button kind="primary" icon={Crosshair} disabled={blocked} onClick={() => show({ type: 'mission' })}>Planejar a primeira missão</Button>}>
        {!term && 'Defina um alvo e um objetivo. A missão nasce dentro de um projeto, e o Moki mostra cada fonte e o teto de consultas antes de pedir sua autorização.'}
      </Empty>}
    </section>
    <Assets assets={assets}/>
    <section aria-label="Fontes de inteligência">
      <SectionTitle title="Fontes e graduação" icon={Scale} count={sources.length}/>
      <p className="muted">Confiabilidade da fonte na escala do Almirantado (A a F). Fontes desativadas em Ferramentas ficam fora dos planos.</p>
      <div className="rows source-grades">
        {sources.map(s => <div key={s.id} className={'source-grade' + (s.enabled ? '' : ' off')}>
          <span className={'grade grade-' + s.grade} title={gradeText[s.grade]}>{s.grade}</span>
          <span className="row-label"><strong>{s.name}</strong><small className="clamp">{s.purpose}</small></span>
          <small>{s.own ? 'Somente ativo próprio' : s.types.map(t => targetTypes[t].label).join(' · ')}</small>
          <small>{s.enabled ? 'Ativa' : 'Desativada'}</small>
        </div>)}
      </div>
    </section>
  </div>
}

function Assets({ assets }: { assets: Asset[] }) {
  const { online, notify, state } = useApp()
  const { run, busy, error } = useAction()
  const [domain, setDomain] = useState('')
  const act = (fn: () => Promise<unknown>, done: string) => run(async () => { await fn(); await refresh(); notify(done) })
  return <section aria-label="Ativos próprios">
    <SectionTitle title="Ativos próprios" icon={ShieldCheck} count={assets.length}/>
    <p className="muted">DNS, certificados públicos e cabeçalhos só são consultados para domínios com controle comprovado. Publique o registro TXT abaixo no DNS do domínio e confira.</p>
    <form className="inline-form" onSubmit={e => {
      e.preventDefault()
      void act(() => post('/intel/assets', { domain: domain.trim() }), 'Domínio registrado. Publique o TXT e confira.')
      setDomain('')
    }}>
      <input aria-label="Domínio próprio" placeholder="exemplo.com.br" maxLength={253} value={domain} autoComplete="off"
        onChange={e => setDomain(e.target.value)} disabled={!online || state.emergency}/>
      <Button type="submit" icon={Plus} busy={busy} disabled={!domain.trim() || !online || state.emergency}>Adicionar domínio</Button>
    </form>
    <ErrorText>{error}</ErrorText>
    {assets.length > 0 && <div className="rows">
      {assets.map(a => <div key={a.id} className="asset-row">
        <span className={'asset-state ' + (a.verified_at ? 'ok' : 'wait')}>{a.verified_at ? <BadgeCheck/> : <Clock/>}</span>
        <span className="row-label">
          <strong>{a.domain}</strong>
          {a.verified_at ? <small>Controle comprovado em {date(a.verified_at, true)}</small>
            : <small>TXT em <code>{a.record_name}</code>: <code>{a.record_value}</code> <CopyText value={a.record_value} label="Copiar valor TXT"/></small>}
        </span>
        <span className="actions">
          {!a.verified_at && <Button small icon={RefreshCw} disabled={busy || !online}
            onClick={() => void act(() => post(`/intel/assets/${a.id}/verify`), 'Controle do domínio comprovado.')}>Conferir TXT</Button>}
          <IconButton small title={'Remover ' + a.domain} icon={Trash2} disabled={busy || !online}
            onClick={() => void act(() => request(`/intel/assets/${a.id}`, { method: 'DELETE' }), 'Domínio removido.')}/>
        </span>
      </div>)}
    </div>}
  </section>
}

const empty = (type: TargetType): Record<string, string> => ({
  target: '', objective: '', aliases: '', domains: '', products: '', cves: '', feeds: '', requirements: '', hypotheses: '',
  type,
})

export function MissionForm({ projectId }: { projectId?: string }) {
  const { show, go, notify, online, state } = useApp()
  const index = useIndex()
  const { run, busy, error, setError } = useAction()
  const [fields, setFields] = useState(empty('organization'))
  const [cadence, setCadence] = useState(24)
  const [rounds, setRounds] = useState(3)
  const [days, setDays] = useState(14)
  const [stop, setStop] = useState(true)
  const [synth, setSynth] = useState(state.models.local)
  const [chosen, setChosen] = useState<string[] | null>(null)
  const [preview, setPreview] = useState<MissionPreview>()
  const type = fields.type as TargetType
  const set = (key: string) => (e: { target: { value: string } }) => { setFields(f => ({ ...f, [key]: e.target.value })); setPreview(undefined) }
  const catalog = index.data?.sources || []
  const defaults = index.data?.defaults[type] || []
  const selected = chosen ?? defaults
  const available = catalog.filter(s => s.enabled && s.types.includes(type))
  const verified = new Set(index.data?.assets.filter(a => a.verified_at).map(a => a.domain))
  const body = (): MissionRequest => ({
    target: fields.target.trim(), target_type: type, objective: fields.objective.trim(), project_id: projectId || null,
    aliases: listOf(fields.aliases, 4), domains: listOf(fields.domains, 5).map(d => d.toLowerCase()), products: listOf(fields.products, 6),
    cves: listOf(fields.cves, 20).map(c => c.toUpperCase()), feeds: listOf(fields.feeds, 4),
    requirements: listOf(fields.requirements, 8), hypotheses: listOf(fields.hypotheses, 5),
    sources: selected.filter(s => available.some(a => a.id === s) && (s !== 'feed' || listOf(fields.feeds, 4).length)),
    cadence_hours: cadence, max_rounds: cadence ? rounds : 1, deadline_days: days, stop_when_answered: stop,
    synthesize: synth && state.models.local,
  })
  const plan = () => run(async () => {
    const result = await post<MissionPreview>('/intel/plan', body())
    setPreview(result)
  })
  const start = () => run(async () => {
    if (!preview) return
    const started = await post<{ project_id: string; mission_id: string }>('/intel/start',
      { ...preview.request, fingerprint: preview.fingerprint, approved: true })
    await refresh()
    show(null)
    go({ pid: started.project_id, page: 'intel', item: started.mission_id })
    notify('Missão autorizada. A primeira rodada entra na fila.')
  })
  const toggle = (id: string) => { setChosen(selected.includes(id) ? selected.filter(x => x !== id) : [...selected, id]); setPreview(undefined) }
  return <Dialog title={preview ? 'Autorizar missão' : 'Nova missão de inteligência'} onClose={() => show(null)} busy={busy} className="large mission-dialog"
    subtitle={preview ? 'Confira o alvo, as fontes e os tetos. Nada é consultado antes da autorização.' : 'Defina o alvo e o objetivo. O Moki monta o escopo e mostra cada consulta antes de autorizar.'}>
    {!index.data ? <Loading/> : preview ? <div className="stack">
      <div className="moki-tip"><Moki pose="search" mood="curious"/><p>Vou consultar só o que está listado abaixo, dentro dos tetos. Se algo não estiver certo, volte em <strong>Ajustar</strong>.</p></div>
      <dl className="meta">
        <dt>Alvo</dt><dd><strong>{preview.request.target}</strong> · {preview.type_label}</dd>
        <dt>Objetivo</dt><dd>{preview.request.objective}</dd>
        <dt>Termos</dt><dd><code>{preview.plan.terms}</code></dd>
        <dt>Ritmo</dt><dd>{preview.plan.cadence ? `${preview.plan.max_rounds} rodadas, ${cadences.find(c => c.value === preview.plan.cadence / 3600)?.label.toLowerCase()}` : 'Rodada única'}</dd>
        <dt>Teto</dt><dd>{preview.plan.per_round} consultas por rodada · {preview.plan.max_requests} no total</dd>
        {preview.plan.verified.length > 0 && <><dt>Ativos</dt><dd>{preview.plan.verified.join(', ')} · controle comprovado</dd></>}
      </dl>
      <section>
        <SectionTitle title="Coletas por rodada" count={preview.steps.length}/>
        <ol className="plan-steps">{preview.steps.map((s, i) => <li key={i}><strong>{s.name}</strong><span>{s.label}</span></li>)}</ol>
      </section>
      <ul className="warnings">{preview.warnings.map(w => <li key={w}><AlertTriangle/>{w}</li>)}</ul>
      <ErrorText>{error}</ErrorText>
      <footer className="dialog-actions">
        <Button kind="quiet" icon={ArrowLeft} disabled={busy} onClick={() => setPreview(undefined)}>Ajustar</Button>
        <Button kind="primary" icon={Radar} busy={busy} disabled={!online || state.emergency} onClick={() => void start()}>Autorizar e iniciar</Button>
      </footer>
    </div> : <form className="form" onSubmit={e => { e.preventDefault(); setError(''); void plan() }}>
      <div className="moki-tip"><Moki pose="happy" mood="idle"/><p>Diga o alvo e o que a decisão precisa saber. Eu preparo uma prévia de cada consulta antes de sair na internet.</p></div>
      <fieldset className="type-picker">
        <legend>Tipo de alvo</legend>
        {(Object.keys(targetTypes) as TargetType[]).map(t => <label key={t} className={type === t ? 'on' : ''}>
          <input type="radio" name="target-type" value={t} checked={type === t}
            onChange={() => { setFields(f => ({ ...f, type: t })); setChosen(null); setPreview(undefined) }}/>
          <strong>{targetTypes[t].label}</strong><small>{targetTypes[t].hint}</small>
        </label>)}
      </fieldset>
      <label>{type === 'own_asset' ? 'Domínio próprio' : 'Alvo'}
        <input required maxLength={120} value={fields.target} onChange={set('target')} autoComplete="off"
          placeholder={type === 'own_asset' ? [...verified][0] || 'exemplo.com.br' : type === 'technology' ? 'Ex. Ivanti Connect Secure' : type === 'event' ? 'Ex. apagão na Península Ibérica 2025' : 'Ex. Fortinet'}/></label>
      {type === 'own_asset' && !verified.size && <p className="notice"><ShieldAlert/>Comprove o controle de um domínio na página Inteligência antes de criar esta missão.</p>}
      <label>Objetivo<textarea required minLength={10} maxLength={600} rows={2} value={fields.objective} onChange={set('objective')}
        placeholder="O que a decisão precisa saber? Ex. exposição a vulnerabilidades exploradas e sinais de imitação da marca."/></label>
      <p className="form-note"><Moki pose="face" mood="idle"/>Só o alvo e o objetivo já bastam. O Moki descobre sozinho nomes, domínios e feeds. Abra o avançado só se quiser guiar a busca.</p>
      <details className="advanced">
        <summary><span>Detalhes avançados</span><small>opcional — tudo o que não preencher, o Moki tenta achar</small><ChevronRight/></summary>
        <div className="advanced-body">
          <div className="form-grid">
            {type !== 'own_asset' && <label>Nomes alternativos <Hint text="Outros nomes do alvo (marca, razão social, sigla). Ajudam a separar de homônimos. Até 4, um por linha."/>
              <textarea rows={2} value={fields.aliases} onChange={set('aliases')}/></label>}
            <label>Domínios oficiais <Hint text="Sites oficiais do alvo (ex. empresa.com). Ajudam a confirmar que uma fonte fala do alvo certo. Até 5."/>
              <textarea rows={2} value={fields.domains} onChange={set('domains')} placeholder="empresa.com"/></label>
            {type !== 'event' && <label>Produtos <Hint text="Produtos ou serviços do alvo, para procurar falhas e menções específicas. Até 6."/><textarea rows={2} value={fields.products} onChange={set('products')}/></label>}
            {type !== 'event' && <label>CVEs de interesse <Hint text="CVE é o identificador público de uma falha de segurança (ex. CVE-2024-12345). Informe se já conhece alguma; senão o Moki procura. Até 20."/><textarea rows={2} value={fields.cves} onChange={set('cves')} placeholder="CVE-2024-12345"/></label>}
            <label>Feeds oficiais RSS ou Atom <Hint text="RSS/Atom é o endereço que um site publica para avisar novidades automaticamente. Cole o link do blog ou boletim oficial do alvo, se houver. Até 4, HTTPS."/><textarea rows={2} value={fields.feeds} onChange={set('feeds')}/></label>
          </div>
          <label>Requisitos de inteligência <Hint text="Perguntas específicas que a missão deve responder. Uma por linha. Se vazio, o Moki usa requisitos padrão pelo tipo de alvo."/>
            <textarea rows={3} maxLength={2400} value={fields.requirements} onChange={set('requirements')}
              placeholder="Ex. O fabricante publicou correção para as falhas exploradas?"/></label>
          <label>Hipóteses concorrentes <Hint text="Explicações rivais para o Moki pesar com a técnica ACH, que compara as evidências a favor e contra cada uma. De 2 a 5, uma por linha."/>
            <textarea rows={2} maxLength={1500} value={fields.hypotheses} onChange={set('hypotheses')}/></label>
          <fieldset className="source-picker">
            <legend>Fontes <Hint text="De onde o Moki vai coletar. Por padrão ele escolhe as fontes certas para o tipo de alvo. Fontes de 'ativo próprio' exigem domínio comprovado."/></legend>
            {available.map(s => {
              const locked = s.own && !listOf(fields.domains, 5).concat(type === 'own_asset' ? [fields.target.trim()] : []).some(d => verified.has(d.toLowerCase().replace(/^www\./, '')))
              return <label key={s.id} className={locked ? 'locked' : ''} title={s.limitations}>
                <input type="checkbox" checked={selected.includes(s.id) && !locked} disabled={locked} onChange={() => toggle(s.id)}/>
                <span className={'grade grade-' + s.grade}>{s.grade}</span>{s.name}
              </label>
            })}
          </fieldset>
        </div>
      </details>
      <div className="form-grid compact">
        <label>Ritmo <Hint text="De quanto em quanto tempo o Moki faz uma nova rodada de coleta. Intervalos maiores pesam menos nas fontes e evitam bloqueios."/><select value={cadence} onChange={e => { setCadence(Number(e.target.value)); setPreview(undefined) }}>
          {cadences.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}</select></label>
        {cadence > 0 && <label>Rodadas <Hint text="Quantas rodadas de coleta a missão pode fazer no total antes de encerrar."/><input type="number" min={1} max={30} value={rounds} onChange={e => setRounds(Math.max(1, Math.min(30, Number(e.target.value) || 1)))}/></label>}
        <label>Prazo em dias <Hint text="Por quanto tempo a missão continua trabalhando até atingir o objetivo. Pode ser 7, 30 ou mais dias."/><input type="number" min={1} max={90} value={days} onChange={e => setDays(Math.max(1, Math.min(90, Number(e.target.value) || 1)))}/></label>
        <label className="check"><input type="checkbox" checked={stop} onChange={e => setStop(e.target.checked)}/>Encerrar quando todos os requisitos forem respondidos</label>
        <label className="check" title={state.models.local ? 'A síntese cita só as fontes numeradas e passa por conferência de valores' : 'IA local indisponível'}>
          <input type="checkbox" checked={synth && state.models.local} disabled={!state.models.local} onChange={e => { setSynth(e.target.checked); setPreview(undefined) }}/>Síntese com IA local</label>
      </div>
      <ErrorText>{error}</ErrorText>
      <footer className="dialog-actions">
        <Button kind="quiet" disabled={busy} onClick={() => show(null)}>Cancelar</Button>
        <Button kind="primary" type="submit" icon={ArrowRight} busy={busy} disabled={!online || state.emergency || !fields.target.trim() || fields.objective.trim().length < 10}>Ver prévia</Button>
      </footer>
    </form>}
  </Dialog>
}

export function ProjectIntel() {
  const { workspace, route, tab, show, stopped } = useProject()
  if (route.item) return <MissionView id={route.item}/>
  const missions = workspace.missions || []
  return <section className="stack">
    <Heading pose="search" mood="curious" title="Inteligência" description="Missões OSINT deste projeto, com rodadas persistentes e produtos de inteligência.">
      <Button kind="primary" icon={Plus} disabled={stopped} onClick={() => show({ type: 'mission', project: workspace.project.id })}>Nova missão</Button>
    </Heading>
    {missions.length ? <div className="mission-grid">{missions.map(m => <MissionCard key={m.id} mission={m} onOpen={() => tab('intel', m.id)}/>)}</div>
      : <Empty title="Nenhuma missão neste projeto" mood="curious">Missões reúnem fontes abertas graduadas, cruzam fatos e acompanham o alvo ao longo do tempo.</Empty>}
  </section>
}

const views = {
  summary: 'Síntese', profile: 'Perfil e cronologia', exposure: 'Exposição', ci: 'Contrainteligência',
  entities: 'Entidades', ach: 'Hipóteses', sources: 'Fontes', archive: 'Acervo', rounds: 'Rodadas', report: 'Produto',
} as const
type View = keyof typeof views

function MissionView({ id }: { id: string }) {
  const { path, tab, notify, locked, stopped } = useProject()
  const { run, busy, error } = useAction()
  const [view, setView] = useState<View>('summary')
  const [item, setItem] = useState<number>()
  const [confirmDelete, setConfirmDelete] = useState(false)
  const url = path + '/intel/' + encodeURIComponent(id)
  const query = useQuery({
    queryKey: ['moki', 'mission', url],
    queryFn: ({ signal }) => request<MissionDetail>(url, { signal }),
    refetchInterval: q => q.state.data?.round && ['queued', 'running'].includes(q.state.data.round.status) ? 2000 : 7000,
  })
  const mission = query.data
  if (!mission) return query.isError ? <Empty title="Missão indisponível" mood="alert"
    action={<Button icon={ArrowLeft} onClick={() => tab('intel')}>Voltar às missões</Button>}>{query.error.message}</Empty> : <Loading>Abrindo missão…</Loading>
  const signal = (action: string, done: string) => run(async () => { await post(url + '/' + action); await refresh(); notify(done) })
  const running = !!mission.round && ['queued', 'running'].includes(mission.round.status)
  const a = mission.assessment
  const open = (n: number) => setItem(n)
  return <div className="stack mission-view">
    <header className="mission-head">
      <span className={'mission-moki' + (running ? ' busy' : '')}><Moki pose={running ? 'search' : mission.high ? 'face' : 'happy'} mood={missionMood(mission.status, running, mission.high)}/></span>
      <div>
        <button className="text-link back" onClick={() => tab('intel')}><ArrowLeft/>Missões</button>
        <div className="eyebrow">{targetTypes[mission.target_type].label} · Missão {mission.id.slice(0, 8)}</div>
        <h1>{mission.target} <Status mission={mission}/></h1>
        <p>{mission.objective}</p>
      </div>
      <div className="actions">
        {mission.status === 'active' && !running && <Button icon={Radar} disabled={stopped || busy} onClick={() => void signal('run', 'Nova rodada na fila.')}>Coletar agora</Button>}
        {mission.status === 'active' && <Button icon={CirclePause} disabled={locked || busy} onClick={() => void signal('pause', 'Missão pausada.')}>Pausar</Button>}
        {mission.status === 'paused' && <Button icon={CirclePlay} disabled={stopped || busy} onClick={() => void signal('resume', 'Missão retomada.')}>Retomar</Button>}
        {['active', 'paused'].includes(mission.status) && <Button kind="quiet" icon={Ban} disabled={locked || busy} onClick={() => void signal('cancel', 'Missão encerrada.')}>Encerrar</Button>}
        <a className="btn secondary" href={endpoint + url + '/export'} download><Download/>JSON</a>
        <IconButton title="Apagar missão" icon={Trash2} disabled={locked || busy || running} onClick={() => setConfirmDelete(true)}/>
      </div>
    </header>
    <ErrorText>{error}</ErrorText>
    <div className="mission-metrics">
      <Metric label="Rodadas" value={`${mission.rounds}/${mission.max_rounds}`} note={mission.status === 'active' && mission.next_round && !running ? 'próxima ' + when(mission.next_round) : running ? 'em coleta' : mission.stop_reason}/>
      <Metric label="Requisitos" value={`${mission.answered}/${mission.requirements}`} note="respondidos"/>
      <Metric label="Fontes" value={String(mission.item_count)} note={a ? Object.entries(a.grades).map(([g, n]) => `${g} ${n}`).join(' · ') : ''}/>
      <Metric label="Alertas altos" value={String(mission.high)} note={`${mission.alerts} alertas no total`} hot={mission.high > 0}/>
      <Metric label="Consultas" value={`${mission.requests}/${mission.max_requests}`} note={`até ${mission.plan.per_round} por rodada`}/>
    </div>
    {running && mission.round && <div className="round-live" role="status">
      <Moki mood="working"/>
      <progress value={mission.round.completed} max={mission.round.total}/>
      <span>{mission.round.current || 'Aguardando o worker'} · etapa {mission.round.completed + 1} de {mission.round.total}</span>
      <Button small kind="quiet" onClick={() => setView('rounds')}>Detalhes</Button>
    </div>}
    <nav className="segmented mission-tabs" aria-label="Seções da missão">
      {(Object.keys(views) as View[]).map(v => <button key={v} aria-pressed={view === v} onClick={() => setView(v)}>{views[v]}</button>)}
    </nav>
    {!a && view !== 'rounds' && view !== 'sources' && view !== 'report' && view !== 'archive'
      ? <Empty title={mission.status === 'blocked' ? 'Missão bloqueada' : 'Primeira rodada em andamento'} mood={mission.status === 'blocked' ? 'alert' : 'working'}>
        {mission.status === 'blocked' ? mission.stop_reason : 'A avaliação aparece quando a primeira rodada terminar. Acompanhe em Rodadas.'}</Empty>
      : <MissionSection view={view} mission={mission} a={a!} open={open} url={url} locked={locked}/>}
    {item != null && <ItemDialog mission={mission} number={item} url={url} locked={locked || stopped} onClose={() => setItem(undefined)}/>}
    {confirmDelete && <Dialog title="Apagar esta missão?" onClose={() => setConfirmDelete(false)} busy={busy} focus="button"
      subtitle="Remove a missão e todo o seu acervo, fontes, avaliações e produtos. Não há como desfazer.">
      <form onSubmit={e => { e.preventDefault(); void run(async () => {
        await request(url, { method: 'DELETE' }); await refresh(); setConfirmDelete(false); notify('Missão apagada.'); tab('intel')
      }) }}>
        <p className="muted">As operações e o livro financeiro são preservados. Tudo o que é de inteligência desta missão some.</p>
        <DialogActions onClose={() => setConfirmDelete(false)} danger icon={Trash2} cancel="Manter" submit="Apagar missão" busy={busy} error={error}/>
      </form>
    </Dialog>}
  </div>
}

function Metric({ label, value, note, hot }: { label: string; value: string; note?: string; hot?: boolean }) {
  return <div className={'metric' + (hot ? ' hot' : '')}><small>{label}</small><strong>{value}</strong>{note && <span className="truncate" title={note}>{note}</span>}</div>
}

function MissionSection({ view, mission, a, open, url, locked }: {
  view: View; mission: MissionDetail; a: Assessment; open: (n: number) => void; url: string; locked: boolean
}) {
  switch (view) {
    case 'profile': return <Profile a={a} open={open}/>
    case 'exposure': return <Exposure a={a} open={open}/>
    case 'ci': return <Counter a={a} open={open}/>
    case 'entities': return <Suspense fallback={<Loading/>}><MissionGraph entities={a.entities} edges={a.edges} open={open}/></Suspense>
    case 'ach': return <AchMatrix a={a} mission={mission} url={url} locked={locked} open={open}/>
    case 'sources': return <Sources mission={mission} open={open}/>
    case 'archive': return <Archive mission={mission} url={url} locked={locked} open={open}/>
    case 'rounds': return <Rounds mission={mission}/>
    case 'report': return mission.report ? <section className="report-view">
      <div className="actions"><span className="muted">{mission.report.title} · {date(mission.report.created_at, true)}</span></div>
      <article className="box report-paper"><Suspense fallback={<Loading/>}><MarkdownText>{mission.report.content}</MarkdownText></Suspense></article></section> : <Empty title="Produto ainda não emitido"/>
    default: return <Summary mission={mission} a={a} open={open}/>
  }
}

function Summary({ mission, a, open }: { mission: MissionDetail; a: Assessment; open: (n: number) => void }) {
  return <div className="stack">
    <section className="bluf" aria-label="Conclusão principal">
      <div className="eyebrow">Conclusão principal · rodada {mission.assessed_round}</div>
      <p>{a.bluf}</p>
    </section>
    {mission.brief && <section className="brief">
      <SectionTitle title="Síntese com IA local"/>
      <p className="hint">Citações e valores conferidos contra as fontes. A semântica exige revisão humana.</p>
      {mission.brief.split('\n\n').map((p, i) => <p key={i}>{p}</p>)}
    </section>}
    <section>
      <SectionTitle title="Julgamentos-chave" count={a.judgments.length}/>
      <ul className="judgments">{a.judgments.map((j, i) => <li key={i}>
        <span className={'likely likely-' + j.likelihood.replaceAll(' ', '-')}>{j.likelihood}</span>
        <span>{j.text} <small>Confiança {j.confidence}.</small> <Refs numbers={j.sources} open={open}/></span>
      </li>)}</ul>
    </section>
    <section>
      <SectionTitle title="Requisitos de inteligência" count={a.requirements.length}/>
      <div className="requirements">{a.requirements.map(r => <article key={r.id} className={'requirement req-' + r.status}>
        <header><span className="chip">{requirementStatus[r.status]}</span><strong>{r.text}</strong></header>
        <p>{r.answer}</p>
        <footer><small>{r.likelihood} · confiança {r.confidence}</small><Refs numbers={r.sources} open={open}/></footer>
        {r.gap && <p className="gap"><Crosshair/>{r.gap}</p>}
      </article>)}</div>
    </section>
    {mission.alerts.length > 0 && <section>
      <SectionTitle title="Alertas" count={mission.alerts.length}/>
      <ul className="alerts">{mission.alerts.slice(0, 20).map((al, i) => <li key={i} className={'sev-' + al.severity}>
        <span className="sev">{severity[al.severity]}</span><span>{al.text}</span>
        <small>Rodada {al.round}</small>{al.item && <Refs numbers={[al.item]} open={open}/>}
      </li>)}</ul>
    </section>}
    {a.gaps.length > 0 && <section>
      <SectionTitle title="Lacunas e próxima coleta" count={a.gaps.length}/>
      <ul className="gaps">{a.gaps.map((g, i) => <li key={i}>{g.text}</li>)}</ul>
    </section>}
  </div>
}

function Profile({ a, open }: { a: Assessment; open: (n: number) => void }) {
  return <div className="stack">
    <section>
      <SectionTitle title="Perfil consolidado" count={a.profile.length}/>
      {a.profile.length ? <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela rolável"><table className="intel-table">
        <caption className="sr-only">Atributos do alvo com graduação</caption>
        <thead><tr><th>Atributo</th><th>Valor</th><th>Fonte</th><th>Informação</th><th>Referências</th></tr></thead>
        <tbody>{a.profile.map(f => <tr key={f.key} className={f.contradiction ? 'contradiction' : ''}>
          <th scope="row">{f.key}</th>
          <td>{f.values.map((v, i) => <div key={i} className={i ? 'alt' : ''}>{v.value}{f.contradiction && i > 0 && <small> · divergente</small>}</div>)}</td>
          <td><span className={'grade grade-' + f.grade} title={gradeText[f.grade]}>{f.grade}</span></td>
          <td>{f.credibility} · {credibilityText[f.credibility]}</td>
          <td><Refs numbers={f.sources} open={open}/></td>
        </tr>)}</tbody>
      </table></div> : <p className="muted">Sem atributos estruturados nas fontes coletadas.</p>}
    </section>
    <section>
      <SectionTitle title="Linha do tempo" count={a.timeline.length}/>
      <ol className="timeline">{a.timeline.map((e, i) => <li key={i} className={'tl-' + e.kind}>
        <time>{e.date}</time><span>{e.label}</span><Refs numbers={e.sources} open={open}/>
      </li>)}</ol>
    </section>
    {a.coverage.series.length > 0 && <section>
      <SectionTitle title="Volume de cobertura"/>
      <Spark series={a.coverage.series} spikes={a.coverage.spikes.map(s => s.date)}/>
      <p className="muted">{a.coverage.total} artigos no período{a.coverage.tone != null && ` · tom médio ${a.coverage.tone.toFixed(1)}`}. Fonte: GDELT.</p>
    </section>}
  </div>
}

function Spark({ series, spikes }: { series: [string, number, number][]; spikes: string[] }) {
  const max = Math.max(1, ...series.map(s => s[1]))
  const w = 600, h = 90
  const points = series.map((s, i) => `${(i / Math.max(1, series.length - 1)) * w},${h - (s[1] / max) * (h - 6)}`).join(' ')
  return <figure className="spark">
    <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`Série diária de ${series.length} dias, máximo ${max} artigos`} preserveAspectRatio="none">
      <polyline points={points} fill="none" strokeWidth="2" vectorEffect="non-scaling-stroke"/>
      {series.map((s, i) => spikes.includes(s[0]) && <circle key={i} cx={(i / Math.max(1, series.length - 1)) * w} cy={h - (s[1] / max) * (h - 6)} r="4"/>)}
    </svg>
    <figcaption><span>{series[0]?.[0]}</span><span>{series.at(-1)?.[0]}</span></figcaption>
  </figure>
}

function Exposure({ a, open }: { a: Assessment; open: (n: number) => void }) {
  const e = a.exposure
  return <div className="stack">
    <div className="mission-metrics small">
      <Metric label="No KEV" value={String(e.kev)} hot={e.kev > 0}/>
      <Metric label="Ransomware" value={String(e.ransomware)} hot={e.ransomware > 0}/>
      <Metric label="KEV em 90 dias" value={String(e.kev_recent)}/>
      <Metric label="CVSS ≥ 9" value={String(e.critical)}/>
      <Metric label="EPSS ≥ 50%" value={String(e.epss_high)}/>
    </div>
    {e.nvd.length > 0 && <p className="muted">NVD: {e.nvd.map(n => `${n.total} CVEs para “${n.term}”, ${n.recent} nos últimos 120 dias`).join('; ')}.</p>}
    {e.rows.length ? <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela rolável"><table className="intel-table">
      <caption className="sr-only">Vulnerabilidades associadas ao alvo</caption>
      <thead><tr><th>CVE</th><th>Produto</th><th>KEV</th><th>Ransomware</th><th>CVSS</th><th>EPSS</th><th>Data</th><th>Fontes</th></tr></thead>
      <tbody>{e.rows.map(r => <tr key={r.cve} className={r.kev ? 'kev' : ''}>
        <th scope="row"><code>{r.cve}</code></th><td>{r.product || '—'}</td><td>{r.kev ? 'Sim' : 'Não'}</td>
        <td>{r.ransomware ? <span className="chip sev-high">Conhecido</span> : '—'}</td>
        <td>{r.cvss != null ? r.cvss.toFixed(1) : '—'}</td>
        <td>{r.epss != null ? (r.epss * 100).toFixed(1) + '%' : '—'}</td>
        <td>{r.added || r.published || '—'}</td><td><Refs numbers={r.sources} open={open}/></td>
      </tr>)}</tbody>
    </table></div> : <Empty inline title="Nenhuma vulnerabilidade associada nas fontes coletadas."/>}
  </div>
}

function Counter({ a, open }: { a: Assessment; open: (n: number) => void }) {
  return <div className="stack">
    <section>
      <SectionTitle title="Indicadores" icon={ShieldAlert} count={a.indicators.length}/>
      {a.indicators.length ? <ul className="alerts">{a.indicators.map((i, n) => <li key={n} className={'sev-' + i.severity}>
        <span className="sev">{severity[i.severity]}</span><span><strong>{i.type}</strong> · {i.text}</span><Refs numbers={i.sources} open={open}/>
      </li>)}</ul> : <p className="muted">Nenhum indicador de engano, inconsistência ou exposição.</p>}
    </section>
    <section>
      <SectionTitle title="Alegações e corroboração" count={a.claims.length}/>
      <p className="muted">Fontes que reproduzem o mesmo texto contam como uma origem. Mesma família de fontes não confirma a si mesma.</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela rolável"><table className="intel-table">
        <thead><tr><th>Alegação</th><th>Origens independentes</th><th>Credibilidade</th><th>Período</th><th>Fontes</th></tr></thead>
        <tbody>{a.claims.map((c, i) => <tr key={i}>
          <td>{c.text}{c.echoed && <small className="chip sev-medium">reprodução</small>}</td><td>{c.independent}</td>
          <td>{c.credibility} · {credibilityText[c.credibility]}</td><td>{c.first}{c.last && c.last !== c.first ? ' → ' + c.last : ''}</td>
          <td><Refs numbers={c.sources} open={open}/></td>
        </tr>)}</tbody>
      </table></div>
    </section>
  </div>
}

const cycle = { '': 'C', C: 'I', I: 'N', N: '' } as const

function AchMatrix({ a, mission, url, locked, open }: { a: Assessment; mission: MissionDetail; url: string; locked: boolean; open: (n: number) => void }) {
  const { notify } = useApp()
  const { run, busy, error } = useAction()
  const m = a.ach
  if (!m) return <Empty title="Sem matriz ACH" mood="curious">Informe de 2 a 5 hipóteses concorrentes ao criar a missão para comparar evidências.</Empty>
  const manual = new Map(mission.ratings.map(r => [r.item + ':' + r.hypothesis, r.rating]))
  const rate = (item: number, hypothesis: number) => run(async () => {
    const current = (manual.get(item + ':' + hypothesis) || '') as keyof typeof cycle
    await request(url + '/ach', { method: 'PATCH', body: { item, hypothesis, rating: cycle[current] } })
    await refresh()
  })
  return <div className="stack">
    <div className="ach-scores">{m.scores.map((s, i) => <div key={i} className={'ach-score' + (m.favored === i ? ' favored' : '')}>
      <small>H{i + 1}{m.favored === i && ' · menos contrariada'}</small><strong>{s.hypothesis}</strong>
      <span>Inconsistência {s.inconsistency} · apoio {s.support}</span>
    </div>)}</div>
    <p className="muted">Análise de hipóteses concorrentes: a hipótese mais sustentável é a com menor peso de evidências inconsistentes. Clique numa célula para registrar sua avaliação (C, I, N ou automática) e reavalie sem novas consultas.</p>
    <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela rolável"><table className="intel-table ach">
      <thead><tr><th>Evidência</th>{m.hypotheses.map((h, i) => <th key={i} title={h}>H{i + 1}</th>)}</tr></thead>
      <tbody>{m.rows.map(r => <tr key={r.item} className={r.diagnostic ? 'diagnostic' : ''}>
        <th scope="row"><button className="ref" onClick={() => open(r.item)}>[{r.item}]</button> {r.title} <span className={'grade grade-' + r.grade}>{r.grade}</span></th>
        {r.cells.map((c, i) => {
          const own = manual.get(r.item + ':' + i)
          const value = own || (c.origin === 'proprietário' ? 'N' : c.rating)
          return <td key={i}><button className={'cell rating-' + value + (own ? ' manual' : '')}
            disabled={locked || busy} onClick={() => void rate(r.item, i)}
            aria-label={`Evidência ${r.item}, hipótese ${i + 1}: ${value} (${own ? 'proprietário' : 'automática'}). Alterar`}>{value}</button></td>
        })}
      </tr>)}</tbody>
    </table></div>
    <ErrorText>{error}</ErrorText>
    <div className="actions"><Button icon={RefreshCw} busy={busy} disabled={locked}
      onClick={() => void run(async () => { await post(url + '/reassess'); await refresh(); notify('Avaliação refeita com seus ajustes, sem novas consultas.') })}>Reavaliar agora</Button></div>
  </div>
}

function Sources({ mission, open }: { mission: MissionDetail; open: (n: number) => void }) {
  const [term, setTerm] = useState('')
  const [grade, setGrade] = useState('')
  const items = useMemo(() => mission.items.filter(i => (!grade || i.grade === grade) && matches(term, i.title, i.provider, i.host, i.kind)), [mission.items, term, grade])
  return <div className="stack">
    <div className="filters">
      <SearchField label="Filtrar fontes" value={term} onChange={setTerm}/>
      <select aria-label="Filtrar por grau" className="filter" value={grade} onChange={e => setGrade(e.target.value)}>
        <option value="">Todos os graus</option>{['A', 'B', 'C', 'D', 'E', 'F'].map(g => <option key={g} value={g}>{g} · {gradeText[g as 'A']}</option>)}
      </select>
      <span className="meta-inline">{items.length} de {mission.items.length} · {mission.history.length} versões anteriores</span>
    </div>
    <div className="rows">{items.map(i => <button key={i.id} className="row-main intel-item" onClick={() => open(i.number)}>
      <span className="num">[{i.number}]</span><span className={'grade grade-' + i.grade}>{i.grade}</span>
      <span className="row-label"><strong className="truncate">{i.title}</strong>
        <small className="truncate">{i.kind} · {i.provider} · {i.host} · {i.published || 'sem data'}{i.previous ? ` · versão nova de [${i.previous}]` : ''}{i.flags.length ? ' · revisar' : ''}</small></span>
      <small>R{i.round}{i.last_round !== i.round && '–' + i.last_round}</small><ChevronRight/>
    </button>)}</div>
  </div>
}

function ArchiveRow({ entry, url, locked, open }: { entry: ArchiveEntry; url: string; locked: boolean; open: (n: number) => void }) {
  const { notify } = useApp()
  const { run, busy } = useAction()
  const Icon = entry.kind === 'link' ? Link2 : FileText
  const remove = () => run(async () => {
    await request(`${url}/archive/${entry.id}`, { method: 'DELETE' }); await refresh(); notify('Item removido do acervo.')
  })
  return <article className="archive-row">
    <span className="archive-icon"><Icon/></span>
    <div className="archive-main">
      <strong>{entry.title}</strong>
      {entry.url && <Source value={entry.url}/>}
      {entry.note && <p className="archive-note">{entry.note}</p>}
      <small className="archive-meta">
        <span className={'chip origin-' + entry.origin}>{entry.origin === 'ai' ? <><Sparkles/>guardado pelo Moki</> : 'você guardou'}</span>
        {entry.item != null && <button className="ref" onClick={() => open(entry.item!)}>[{entry.item}]</button>}
        <span>{date(entry.created_at, true)}</span>
      </small>
    </div>
    <IconButton small title="Remover do acervo" icon={Trash2} disabled={locked || busy} onClick={remove}/>
  </article>
}

function Archive({ mission, url, locked, open }: { mission: MissionDetail; url: string; locked: boolean; open: (n: number) => void }) {
  const { notify, stopped } = useProject()
  const { run, busy, error, setError } = useAction()
  const [kind, setKind] = useState<ArchiveKind>('link')
  const [title, setTitle] = useState('')
  const [link, setLink] = useState('')
  const [note, setNote] = useState('')
  const entries = mission.archive || []
  const byAi = entries.filter(e => e.origin === 'ai')
  const mine = entries.filter(e => e.origin === 'user')
  const add = () => run(async () => {
    setError('')
    await post(`${url}/archive`, { kind, title: title.trim(), url: kind === 'link' ? link.trim() : '', note: kind === 'text' ? note.trim() : '' })
    await refresh(); setTitle(''); setLink(''); setNote(''); notify('Guardado no acervo.')
  })
  const valid = title.trim().length > 0 && (kind !== 'link' || /^https?:\/\//i.test(link.trim()))
  return <div className="stack">
    <div className="moki-tip"><Moki pose="search" mood="idle"/><p>O <strong>acervo</strong> é a memória da missão: o Moki guarda sozinho as fontes A/B que embasam as conclusões, e você adiciona ou remove o que quiser. Apagar a missão apaga todo o acervo.</p></div>
    <form className="archive-form" onSubmit={e => { e.preventDefault(); if (valid) void add() }}>
      <div className="archive-kind">
        {(['link', 'text'] as ArchiveKind[]).map(k => <label key={k} className={kind === k ? 'on' : ''}>
          <input type="radio" name="archive-kind" checked={kind === k} onChange={() => setKind(k)}/>{k === 'link' ? 'Link' : 'Nota'}</label>)}
      </div>
      <input aria-label="Título do item" placeholder="Título" maxLength={200} value={title} onChange={e => setTitle(e.target.value)} disabled={locked || stopped}/>
      {kind === 'link'
        ? <input aria-label="Endereço (URL)" placeholder="https://…" maxLength={2000} value={link} onChange={e => setLink(e.target.value)} disabled={locked || stopped}/>
        : <textarea aria-label="Texto da nota" placeholder="Anotação, pista, trecho…" rows={2} maxLength={4000} value={note} onChange={e => setNote(e.target.value)} disabled={locked || stopped}/>}
      <Button type="submit" icon={Save} busy={busy} disabled={!valid || locked || stopped}>Guardar</Button>
    </form>
    <ErrorText>{error}</ErrorText>
    {mine.length > 0 && <section>
      <SectionTitle title="Seus itens" icon={Bookmark} count={mine.length}/>
      <div className="archive-list">{mine.map(e => <ArchiveRow key={e.id} entry={e} url={url} locked={locked} open={open}/>)}</div>
    </section>}
    <section>
      <SectionTitle title="Guardado pelo Moki" icon={Sparkles} count={byAi.length}/>
      {byAi.length ? <div className="archive-list">{byAi.map(e => <ArchiveRow key={e.id} entry={e} url={url} locked={locked} open={open}/>)}</div>
        : <Empty inline title="O Moki ainda não guardou fontes." mood="curious">As fontes A/B que sustentam julgamentos e requisitos entram aqui a cada rodada.</Empty>}
    </section>
  </div>
}

function Rounds({ mission }: { mission: MissionDetail }) {
  return <div className="stack">
    {mission.log.length ? mission.log.map(r => <details key={r.operation_id} className="round" open={r === mission.log[0]}>
      <summary><strong>Rodada {r.number}</strong><span className={'chip ' + r.status}>{r.status === 'completed' ? 'Concluída' : r.status === 'failed' ? 'Falhou' : r.status === 'running' ? 'Em andamento' : r.status === 'queued' ? 'Na fila' : r.status}</span>
        <small>{date(r.created_at, true)} · {r.requests} consultas</small></summary>
      <ol className="round-steps">{r.steps.map((s, i) => <li key={i} className={'step-' + s.status}><span>{s.name}</span><small>{s.summary}</small></li>)}</ol>
      {r.notes.length > 0 && <ul className="gaps">{r.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
    </details>) : <Empty title="Nenhuma rodada registrada"/>}
    <dl className="meta">
      <dt>Escopo autorizado</dt><dd><Digest value={mission.scope_sha256}/></dd>
      {mission.assessment_sha256 && <><dt>Avaliação</dt><dd><Digest value={mission.assessment_sha256}/></dd></>}
      <dt>Fontes do plano</dt><dd>{mission.plan.sources.join(', ')}</dd>
      <dt>Termos</dt><dd><code>{mission.plan.terms}</code></dd>
    </dl>
  </div>
}

function ItemDialog({ mission, number, url, locked, onClose }: { mission: MissionDetail; number: number; url: string; locked: boolean; onClose: () => void }) {
  const { notify } = useApp()
  const { run, busy } = useAction()
  const item: IntelItem | undefined = mission.items.find(i => i.number === number)
  const old = mission.history.find(h => h.number === number)
  const saved = item && mission.archive?.some(a => a.item === item.number)
  const keep = () => item && run(async () => {
    await post(`${url}/archive`, { kind: 'link', title: item.title.slice(0, 200), url: item.url, item: item.number })
    await refresh(); notify('Fonte guardada no acervo.')
  })
  return <Dialog title={item ? `[${item.number}] ${item.title}` : old ? `[${old.number}] versão anterior` : 'Fonte indisponível'} onClose={onClose} className="large" focus="button">
    {item ? <div className="stack">
      <dl className="meta">
        <dt>Graduação</dt><dd><span className={'grade grade-' + item.grade}>{item.grade}</span> {gradeText[item.grade]}</dd>
        <dt>Origem</dt><dd>{item.provider} · {item.kind}</dd>
        <dt>Endereço</dt><dd><Source value={item.url}/></dd>
        <dt>Publicação</dt><dd>{item.published || 'sem data'}</dd>
        <dt>Coleta</dt><dd>Rodada {item.round} · {date(item.created_at, true)} · vista {item.seen}× até a rodada {item.last_round}</dd>
        {item.previous && <><dt>Versão</dt><dd>Substitui o item [{item.previous}] após mudança de conteúdo</dd></>}
        <dt>SHA-256</dt><dd><Digest value={item.sha256}/></dd>
      </dl>
      {item.flags.length > 0 && <p className="notice"><AlertTriangle/>Texto com padrões de instrução. Tratado apenas como dado.</p>}
      {item.facts.length > 0 && <table className="intel-table"><tbody>{item.facts.map(([k, v], i) => <tr key={i}><th scope="row">{k}</th><td>{v}</td></tr>)}</tbody></table>}
      <pre className="item-text" tabIndex={0}>{item.text}</pre>
      <footer className="dialog-actions">
        <Button kind={saved ? 'quiet' : 'secondary'} icon={saved ? BadgeCheck : Bookmark} busy={busy} disabled={locked || saved}
          onClick={keep}>{saved ? 'No acervo' : 'Guardar no acervo'}</Button>
      </footer>
    </div> : old ? <dl className="meta"><dt>Título</dt><dd>{old.title}</dd><dt>Endereço</dt><dd><Source value={old.url}/></dd>
      <dt>SHA-256</dt><dd><Digest value={old.sha256}/></dd></dl> : <p>O item não está no acervo atual.</p>}
  </Dialog>
}

function missionMood(status: string, running: boolean, high: number): Mood {
  if (running) return 'working'
  if (status === 'blocked') return 'alert'
  if (status === 'paused') return 'rest'
  if (high) return 'curious'
  return status === 'completed' ? 'happy' : 'idle'
}
