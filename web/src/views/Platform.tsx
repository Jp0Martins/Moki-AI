import { useState } from 'react'
import { ChevronDown, CirclePause, CirclePlay, Cpu, Download, Keyboard, LogOut, Monitor, Moon, Puzzle, ShieldCheck, Sun } from 'lucide-react'
import { request, refresh } from '../api'
import { useAction, useApp, type Theme } from '../context'
import { categories, date, downloadText, matches, size, usd, type Tool } from '../model'
import { Button, CopyText, Empty, ErrorText, Filter, Heading, SearchField, SectionTitle, Source } from '../components/ui'

function ToolItem({ tool }: { tool: Tool }) {
  const { notify, online } = useApp()
  const { run, error, busy } = useAction()
  const available = tool.status === 'available'
  const controllable = available && (['research', 'compare', 'headers', 'dependencies'].includes(tool.id) || tool.id.startsWith('web_')) && typeof tool.enabled === 'boolean'
  const enabled = available && tool.enabled !== false
  const update = () => run(async () => {
    await request('/tools/' + tool.id, { method: 'PATCH', body: { enabled: !enabled } })
    await refresh()
    notify(tool.name + (enabled ? ' foi desativada.' : ' foi ativada.'))
  })
  return <details className="tool">
    <summary>
      <span className="tile-icon">{available ? <Puzzle/> : tool.category}</span>
      <span className="row-label"><strong>{tool.name}</strong><small>{tool.purpose}</small></span>
      <span className={'chip ' + (enabled ? 'completed' : '')}>{enabled ? 'Ativa' : available ? 'Desativada' : 'Não integrada'}</span>
      <ChevronDown/>
    </summary>
    <div className="tool-body stack">
      <dl className="meta">
        <dt>Categoria</dt><dd>{tool.category} · {categories[tool.category]}</dd>
        <dt>Licença</dt><dd>{tool.license}</dd>
        <dt>Limites</dt><dd>{tool.limitations}</dd>
        <dt>Documentação</dt><dd><Source value={tool.url}>Consultar referência</Source></dd>
      </dl>
      {controllable && <div className="switch-line">
        <span>Permitir em novas operações de todos os projetos</span>
        <button role="switch" className="switch" aria-checked={enabled} aria-label={'Permitir ' + tool.name}
          disabled={!online || busy} onClick={() => void update()}><span/></button>
      </div>}
      <ErrorText>{error}</ErrorText>
    </div>
  </details>
}

export function Tools() {
  const { state } = useApp()
  const [term, setTerm] = useState('')
  const [category, setCategory] = useState<'all' | Tool['category']>('all')
  const [only, setOnly] = useState<'all' | Tool['status']>('all')
  const tools = state.tools.filter(tool =>
    (only === 'all' || only === tool.status) && (category === 'all' || category === tool.category)
    && matches(term, tool.name, tool.purpose, tool.limitations, tool.license))
  return <div className="stack">
    <Heading mood="curious" title="Ferramentas" description="Consulte limites e escolha quais ferramentas podem participar das operações."/>
    <div className="filters">
      <SearchField label="Buscar ferramenta" value={term} onChange={setTerm}/>
      <Filter title="Categoria" options={{ all: 'Todas as categorias', ...categories }} value={category} onChange={setCategory}/>
      <Filter title="Integração" options={{ all: 'Todo o catálogo', available: 'Integradas', disabled: 'Não integradas' }} value={only} onChange={setOnly}/>
    </div>
    {!tools.length && <Empty title="Nenhuma ferramenta encontrada" action={<Button onClick={() => { setCategory('all'); setOnly('all'); setTerm('') }}>Limpar filtros</Button>}/>}
    {(['available', 'disabled'] as const).map(group => {
      const list = tools.filter(t => t.status === group)
      return list.length ? <section key={group}>
        <SectionTitle title={group === 'available' ? 'Integradas' : 'Não integradas'} count={list.length}/>
        <div className="rows">{list.map(t => <ToolItem tool={t} key={t.id}/>)}</div>
      </section> : null
    })}
  </div>
}

export function Usage() {
  const { state } = useApp()
  const { budget: b } = state
  const available = Math.max(0, b.limit - b.spent - b.reserved)
  return <div className="stack-xl">
    <Heading title="Recursos" description="Consumo e atividade de todos os projetos nesta instalação.">
      <Button icon={Download} onClick={() => downloadText(JSON.stringify(b, null, 2), 'moki-consumo.json', 'application/json')}>Exportar JSON</Button>
    </Heading>
    <section className="box stack">
      <SectionTitle title="Orçamento da OpenAI"/>
      {state.container && <p className="notice">O Docker não utiliza a API paga. Este painel mostra apenas a contabilidade desta instalação.</p>}
      {b.blocked_reason && <p role="status" className="notice warning">{b.blocked_reason}</p>}
      <div className="usage-total"><strong>{usd(available, true)}</strong><span>disponíveis de {usd(b.limit)}</span></div>
      <progress aria-label="Orçamento comprometido" value={b.spent + b.reserved} max={b.limit}/>
      <div className="usage-stats">
        <div><small>Custo calculado</small><strong>{usd(b.spent, true)}</strong></div>
        <div><small>Reservado</small><strong>{usd(b.reserved, true)}</strong></div>
        <div><small>Margem de segurança</small><strong>US$ 0,50</strong></div>
      </div>
      <p className="hint">O limite operacional reserva US$ 0,50 do teto de US$ 5,00. O custo é calculado pelos tokens informados pelo modelo. Reservas incluem chamadas em andamento e envios sem confirmação. A cobrança final depende do provedor.</p>
      {b.per_call_reserve != null && <p className="hint">Uma nova chamada à OpenAI exige saldo para a reserva máxima de {usd(b.per_call_reserve, true)}.</p>}
    </section>
    <section className="stack">
      <SectionTitle title="Uso de modelos" icon={Cpu}/>
      <div className="usage-stats box">
        <div><small>Chamadas</small><strong>{b.calls.toLocaleString('pt-BR')}</strong></div>
        <div><small>Tokens de entrada</small><strong>{b.input_tokens.toLocaleString('pt-BR')}</strong></div>
        <div><small>Tokens de saída</small><strong>{b.output_tokens.toLocaleString('pt-BR')}</strong></div>
      </div>
      {b.usage.length > 0 && <div className="table-wrap">
        <table>
          <thead><tr><th>Modelo / operação</th><th>Chamadas</th><th>Entrada</th><th>Saída</th><th>Custo</th><th>Reservado</th></tr></thead>
          <tbody>{b.usage.map((u, i) => <tr key={i}>
            <td>{u.model}<small>{u.operation_id || 'Conversa'}</small></td>
            <td>{u.calls}</td><td>{u.input_tokens}</td><td>{u.output_tokens}</td><td>{usd(u.cost, true)}</td><td>{usd(u.reserved ?? 0, true)}</td>
          </tr>)}</tbody>
        </table>
      </div>}
      {b.prices && <p className="hint">OpenAI · por milhão de tokens · entrada {usd(b.prices.input, true)} · entrada em cache {usd(b.prices.cached, true)} · saída {usd(b.prices.output, true)}.{b.price_until && ' Tabela válida até ' + b.price_until.split('-').reverse().join('/') + '.'}</p>}
    </section>
    {(b.recent?.length ?? 0) > 0 && <details className="box recent-usage">
      <summary>Solicitações recentes <span className="hint">{b.recent!.length === 1 ? 'Última chamada' : 'Últimas ' + b.recent!.length} · sem conteúdo das mensagens</span></summary>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Horário e modelo</th><th>Estado</th><th>Tempo</th><th>Entrada / cache</th><th>Saída</th><th>Custo</th><th>Retido</th></tr></thead>
          <tbody>{b.recent!.map((u, i) => <tr key={i}>
            <td>{date(u.created_at, true)}<small>{u.model} · {u.operation_id?.slice(0,8) || 'Conversa'}</small></td>
            <td>{{ reserved: 'Em andamento', unknown: 'Sem confirmação', measured: 'Medida', failed: 'Falhou' }[u.state]}</td>
            <td>{u.elapsed_ms == null ? '—' : u.elapsed_ms.toLocaleString('pt-BR') + ' ms'}</td>
            <td>{u.input_tokens} / {u.cached_tokens}</td><td>{u.output_tokens}</td><td>{u.state === 'unknown' ? 'Incerto' : usd(u.cost, true)}</td><td>{usd(u.held, true)}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>}
    <section className="box stack">
      <h2>Espaço local</h2>
      {state.resources && <div className="usage-stats">
        <div><small>Banco de dados</small><strong>{size(state.resources.database_bytes)}</strong></div>
        <div><small>Originais no banco ({state.resources.documents})</small><strong>{size(state.resources.documents_bytes)}</strong></div>
        <div><small>Tempo acumulado de IA</small><strong>{(state.resources.processing_ms / 1000).toLocaleString('pt-BR', {maximumFractionDigits: 1})} s</strong></div>
      </div>}
      {state.resources && <p className="hint">A fila tem {state.resources.active} em andamento ou aguardando e {state.resources.paused} em pausa. O banco inclui os originais. Cópias, registros temporários e pesos locais usam espaço adicional.</p>}
      <dl className="meta">
        <dt>Arquivos</dt><dd>Até 4 MiB por arquivo e 64 MiB por projeto.</dd>
        <dt>Operações</dt><dd>Até 8 arquivos em operações documentais e de auditoria. Você pode pausar ou cancelar uma operação.</dd>
        {state.web && <><dt>Pesquisa web</dt><dd>Até 4 fontes de busca e 2 artigos públicos. Revise os termos e endereços antes da consulta.</dd></>}
        <dt>IA local</dt><dd>{state.models.local ? 'O modelo utiliza recursos locais, sem tarifa de API.' : 'Indisponível nesta instalação.'}</dd>
      </dl>
    </section>
  </div>
}

export function Preferences() {
  const { theme, setTheme, state, show, online } = useApp()
  return <div className="stack-xl">
    <Heading mood="rest" title="Configurações" description={'Moki V3 · Instalação local no ' + (state.container ? 'Docker' : 'Mac') + '. Preferências deste navegador.'}/>
    <section className="stack">
      <SectionTitle title="Aparência"/>
      <div className="choices">
        {(['dark','light','system'] as Theme[]).map(t => {
          const Icon = t === 'system' ? Monitor : t === 'light' ? Sun : Moon
          return <button key={t} aria-pressed={theme === t} onClick={() => setTheme(t)}>
            <Icon/>{t === 'system' ? 'Sistema' : t === 'light' ? 'Claro' : 'Escuro'}
          </button>
        })}
      </div>
      <p className="hint">As animações respeitam a preferência de movimento reduzido do dispositivo.</p>
    </section>
    <section className="stack">
      <SectionTitle title="Inteligência artificial"/>
      {(['local','openai'] as const).map(key => {
        const ready = state.models[key]
        const script = key === 'local' ? './scripts/modelo-local.sh' : './scripts/configurar-openai.sh'
        return <div className="box stack" key={key}>
          <div className="section-title">
            <h3>{key === 'local' ? 'Modelo local' : 'OpenAI'}</h3>
            <span className={'chip ' + (ready ? 'completed' : '')}>{ready ? 'Configurado' : 'Indisponível'}</span>
          </div>
          <p>{key === 'local' ? (ready
            ? 'A inferência é executada localmente. O conteúdo permanece nesta instalação.'
            : 'As ferramentas de pesquisa e análise de arquivos podem operar sem o modelo.')
            : state.container ? 'A API paga está desativada no Docker.' : 'Opcional. Cada envio exige sua confirmação. A chave fica no Chaves do macOS.'}</p>
          {state.models_info?.[key] && <code>{state.models_info[key]}</code>}
          {!ready && !state.container && (key === 'openai' && state.budget.blocked_reason
            ? <p role="status" className="notice warning">{state.budget.blocked_reason}</p>
            : <>
            <small>Para configurar, execute no Terminal a partir da pasta Moki.</small>
            <div className="digest"><code>{script}</code><CopyText value={script}/></div>
          </>)}
        </div>
      })}
    </section>
    <section className="stack">
      <SectionTitle title="Sessão e segurança" icon={ShieldCheck}/>
      <div className="actions">
        <Button icon={Keyboard} onClick={() => show({ type: 'help' })}>Atalhos</Button>
        <Button icon={state.emergency ? CirclePlay : CirclePause} disabled={!online} onClick={() => show({ type: 'emergency' })}>
          {state.emergency ? 'Liberar execução' : 'Pausa de emergência'}
        </Button>
        <Button icon={LogOut} onClick={() => show({ type: 'logout' })}>Sair</Button>
      </div>
      {!!state.controls?.length && <details className="box">
        <summary>Alterações recentes de ferramentas e pausas globais</summary>
        <ol className="activity-list">{state.controls.map(item =>
          <li key={item.id}>
            <time dateTime={item.created_at}>{date(item.created_at, true)}</time>
            <span className="event-name">{item.event}</span>
            <span>{item.detail}</span>
          </li>
        )}</ol>
      </details>}
    </section>
  </div>
}

