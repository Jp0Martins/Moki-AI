import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape, { type Core, type ElementDefinition } from 'cytoscape'
import { ArrowRight, FileText, Focus, GitFork, Minus, Plus, X } from 'lucide-react'
import { useProject } from '../context'
import { date, matches, type Relation } from '../model'
import { Button, Empty, Heading, IconButton, SearchField, SectionTitle } from '../components/ui'

function entities(rows: Relation[]) {
  return [...new Set(rows.flatMap(r => [r.subject, r.object]))]
}

function components(rows: Relation[]) {
  if (!rows.length) return []
  const names = entities(rows)
  const network = cytoscape({
    headless: true, styleEnabled: false,
    elements: [
      ...names.map((name, i) => ({ data: { id: 'v' + i, name } })),
      ...rows.map((r, i) => ({ data: {
        id: 'e' + i, index: i, source: 'v' + names.indexOf(r.subject), target: 'v' + names.indexOf(r.object),
      } })),
    ],
  })
  try {
    return network.elements().components().map(group => {
      const hub = group.nodes().sort((a, b) => b.degree() - a.degree())[0]
      return { name: String(hub.data('name')), rows: group.edges().map(edge => rows[edge.data('index')]) }
    }).sort((a, b) => b.rows.length - a.rows.length)
  } finally {
    network.destroy()
  }
}

function Network({ rows, focus }: { rows: Relation[]; focus: (name: string) => void }) {
  const container = useRef<HTMLDivElement>(null)
  const graph = useRef<Core | null>(null)
  const { dark } = useProject()
  useEffect(() => {
    const el = container.current!
    const names = entities(rows)
    const elements: ElementDefinition[] = names.map((name, i) => ({
      data: { id: 'v' + i, name, label: (name.length > 32 ? name.slice(0, 30) + '…' : name).replaceAll('-', '-\u200b') },
    }))
    rows.forEach(r => elements.push({
      data: {
        id: 'e' + r.id,
        source: 'v' + names.indexOf(r.subject),
        target: 'v' + names.indexOf(r.object),
        label: r.predicate.length > 24 ? r.predicate.slice(0, 23) + '…' : r.predicate,
      },
    }))
    const bg = dark ? '#181c19' : '#f7f8f2'
    const degrees = names.map(name => rows.filter(r => r.subject === name || r.object === name).length)
    const maxDegree = Math.max(...degrees)
    const cy = cytoscape({
      container: el, elements, minZoom: .08, maxZoom: 3, boxSelectionEnabled: false,
      style: [
        { selector: 'node', style: {
          label: 'data(label)', 'text-valign': 'bottom', 'text-wrap': 'wrap', 'text-max-width': '122px',
          'text-margin-y': 7, 'font-size': 14, 'font-family': 'Geist Variable, sans-serif', 'font-weight': 600,
          color: dark ? '#edf3e7' : '#1e291a', 'background-color': dark ? '#d7f03a' : '#859f0a',
          'border-width': 6, 'border-color': dark ? '#4a5624' : '#dde5ad', width: 22, height: 22,
          'text-background-color': bg, 'text-background-opacity': .96, 'text-background-padding': '3px',
        } },
        { selector: 'node:selected', style: { 'border-color': '#779fbf', 'background-color': '#d1efff' } },
        { selector: 'edge', style: {
          label: 'data(label)', 'font-size': 13, 'font-family': 'Geist Mono Variable, monospace',
          'text-rotation': 'none', 'target-arrow-shape': 'triangle', 'curve-style': 'bezier',
          color: dark ? '#c0cbbe' : '#445144', 'line-color': dark ? '#758978' : '#8b9b88',
          'target-arrow-color': dark ? '#a5b6a8' : '#647463', width: 1.5, 'arrow-scale': 1.1,
          'text-background-color': bg, 'text-background-opacity': 1, 'text-background-padding': '4px',
        } },
      ],
      layout: {
        name: 'concentric', padding: 28, animate: false, minNodeSpacing: names.length <= 2 ? 215 : 133,
        avoidOverlap: true, startAngle: names.length <= 2 ? 0 : Math.PI / 2,
        concentric: node => Number(node.degree() === maxDegree), levelWidth: () => 1,
      },
    })
    const center = cy.nodes().reduce((sum, node) => sum + node.position('y'), 0) / names.length
    cy.nodes().forEach(node => {
      if (node.position('y') <= center + 3) node.style({ 'text-valign': 'top', 'text-margin-y': -7 })
    })
    graph.current = cy
    cy.on('tap', 'node', e => focus(e.target.data('name')))
    const resize = new ResizeObserver(() => { cy.resize(); cy.fit(undefined, 28) })
    resize.observe(el)
    return () => { resize.disconnect(); cy.destroy(); graph.current = null }
  }, [dark, focus, rows])

  function zoom(factor: number) {
    const cy = graph.current
    if (cy) cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width()/2, y: cy.height()/2 } })
  }
  return <div className="network">
    <div aria-hidden="true" ref={container} className="network-canvas"/>
    <div className="zoom">
      <IconButton title="Aproximar" icon={Plus} onClick={() => zoom(1.3)}/>
      <IconButton title="Afastar" icon={Minus} onClick={() => zoom(1/1.3)}/>
      <IconButton title="Enquadrar grafo" icon={Focus} onClick={() => graph.current?.fit(undefined, 28)}/>
    </div>
  </div>
}

export default function Graph() {
  const { workspace, tab, show, locked } = useProject()
  const [term, setTerm] = useState('')
  const [entity, setEntity] = useState('')
  const all = workspace.relations
  const filtered = useMemo(() => all.filter(r =>
    (!entity || r.subject === entity || r.object === entity) && matches(term, r.subject, r.object, r.predicate)
  ), [term, entity, all])
  // Um componente por vez mantém grafos independentes legíveis no celular.
  const [group, setGroup] = useState('')
  const groups = useMemo(() => components(filtered.slice(0, 80)), [filtered])
  const current = groups.find(g => g.name === group) || groups[0]
  const shown = current?.rows || []
  const names = entities(all)
  return <section className="stack graph-view">
    <Heading pose="search" mood="curious" title="Grafo de relações" description="Selecione uma entidade para isolar suas conexões.">
      <Button kind="primary" icon={Plus} disabled={locked} onClick={() => show({ type: 'relation' })}>Nova relação</Button>
    </Heading>
    {all.length === 0 ? <Empty title="Como as entidades se conectam?" pose="search" mood="curious">
      Registre uma relação ou analise documentos que citem organizações e projetos.
    </Empty> : <>
      <div className="filters">
        <SearchField label="Buscar no grafo" value={term} onChange={setTerm}/>
        <select className="filter" aria-label="Entidade em foco" value={entity} onChange={e => setEntity(e.target.value)}>
          <option value="">Todas as entidades</option>
          {names.map(v => <option key={v}>{v}</option>)}
        </select>
        {(term || entity) && <IconButton title="Limpar filtros" icon={X} onClick={() => { setTerm(''); setEntity('') }}/>}
      </div>
      {filtered.length > 0 ? <>
        {groups.length > 1 && <div className="graph-groups">
          <label htmlFor="graph-group">Grupos desconectados ({groups.length})</label>
          <select className="filter" id="graph-group" value={current.name} onChange={e => setGroup(e.target.value)}>
            {groups.map(g => <option key={g.name} value={g.name}>{g.name} · {g.rows.length}</option>)}
          </select>
        </div>}
        <Network rows={shown} focus={setEntity}/>
        <small className="hint">{entities(shown).length} entidades visíveis · {shown.length} de {filtered.length} relações neste grupo. Arraste os pontos para reorganizar.</small>
        <section>
          <SectionTitle title="Relações" icon={GitFork} count={filtered.length}/>
          <ol className="edge-list">
            {filtered.map(row => {
              const doc = workspace.documents.find(d => d.id === row.document_id)
              return <li key={row.id}>
                <div className="edge"><button onClick={() => setEntity(row.subject)}>{row.subject}</button>
                  <span>{row.predicate} <ArrowRight/></span><button onClick={() => setEntity(row.object)}>{row.object}</button></div>
                <div className="actions">
                  {doc ? <button className="text-link" onClick={() => show({ type: 'file', id: doc.id })}><FileText/>{doc.name}</button> :
                    <small>Manual · {date(row.created_at)}</small>}
                  {row.operation_id && <button className="text-link" onClick={() => tab('operations', row.operation_id!)}>Operação</button>}
                </div>
              </li>
            })}
          </ol>
        </section>
      </> : <Empty title="Sem relações para esses filtros"/>}
    </>}
  </section>
}

