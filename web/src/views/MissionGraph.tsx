import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape from 'cytoscape'
import { useApp } from '../context'
import { matches } from '../model'
import type { Edge, Entity } from '../intel'
import { SearchField, SectionTitle } from '../components/ui'

const palette: Record<string, [string, string]> = {
  alvo: ['#d7f03a', '#859f0a'], organização: ['#8fc7ff', '#2f6fa8'], lugar: ['#f2b56b', '#a8641c'],
  produto: ['#c6a4ff', '#6c43b3'], vulnerabilidade: ['#ff8f8f', '#b23a3a'], domínio: ['#7fe0c2', '#1f8a6b'],
  setor: ['#e3e08a', '#8a8420'], fornecedor: ['#a9b7ff', '#3b4fb3'],
}
const color = (type: string, dark: boolean) => (palette[type] || ['#c0cbbe', '#5d6b5c'])[dark ? 0 : 1]

/** Grafo de entidades da missão. Pessoas não são extraídas pelo servidor. */
export default function MissionGraph({ entities, edges, open }: { entities: Entity[]; edges: Edge[]; open: (n: number) => void }) {
  const box = useRef<HTMLDivElement>(null)
  const { dark } = useApp()
  const [selected, setSelected] = useState<string>()
  const [term, setTerm] = useState('')
  const [types, setTypes] = useState<string[]>([])
  const all = useMemo(() => [...new Set(entities.map(e => e.type))], [entities])
  const shown = useMemo(() => entities.filter(e => (!types.length || types.includes(e.type) || e.type === 'alvo')), [entities, types])
  useEffect(() => {
    const ids = new Set(shown.map(e => e.id))
    const max = Math.max(1, ...shown.map(e => e.count))
    const bg = dark ? '#181c19' : '#f7f8f2'
    const cy = cytoscape({
      container: box.current, minZoom: .15, maxZoom: 3, boxSelectionEnabled: false,
      elements: [
        ...shown.map(e => ({ data: { id: e.id, label: e.label.length > 28 ? e.label.slice(0, 27) + '…' : e.label,
          size: 14 + 26 * Math.sqrt(e.count / max), color: color(e.type, dark) } })),
        ...edges.filter(e => ids.has(e.source) && ids.has(e.target)).map((e, i) => ({
          data: { id: 'e' + i, source: e.source, target: e.target, width: Math.min(6, 1 + e.weight / 2) } })),
      ],
      style: [
        { selector: 'node', style: { label: 'data(label)', width: 'data(size)', height: 'data(size)', 'background-color': 'data(color)',
          'font-size': 12, 'font-family': 'Geist Variable, sans-serif', 'font-weight': 600, color: dark ? '#edf3e7' : '#1e291a',
          'text-valign': 'bottom', 'text-margin-y': 5, 'text-background-color': bg, 'text-background-opacity': .9, 'text-background-padding': '2px' } },
        { selector: 'node:selected', style: { 'border-width': 4, 'border-color': dark ? '#ffffff' : '#111111' } },
        { selector: 'edge', style: { width: 'data(width)', 'line-color': dark ? '#5d6e60' : '#a3b1a0', 'curve-style': 'haystack', opacity: .75 } },
      ],
      layout: { name: 'cose', animate: false, padding: 24, nodeRepulsion: () => 9000, idealEdgeLength: () => 90, randomize: false },
    })
    cy.on('tap', 'node', e => setSelected(e.target.id()))
    cy.on('tap', e => { if (e.target === cy) setSelected(undefined) })
    return () => cy.destroy()
  }, [shown, edges, dark])
  const node = entities.find(e => e.id === selected)
  const links = edges.filter(e => e.source === selected || e.target === selected)
  const name = (id: string) => entities.find(e => e.id === id)?.label || id
  const list = entities.filter(e => matches(term, e.label, e.type))
  return <div className="stack">
    <div className="filters">
      <div className="chips" role="group" aria-label="Tipos de entidade">
        {all.filter(t => t !== 'alvo').map(t => <button key={t} aria-pressed={types.includes(t)}
          onClick={() => setTypes(x => x.includes(t) ? x.filter(y => y !== t) : [...x, t])}>
          <i style={{ background: color(t, dark) }}/>{t}</button>)}
      </div>
    </div>
    <div className="mission-graph">
      <div ref={box} className="graph-canvas" role="img" aria-label={`Grafo com ${shown.length} entidades e ${edges.length} relações. A lista abaixo traz o mesmo conteúdo.`}/>
      {node && <aside className="graph-detail">
        <small>{node.type}</small><strong>{node.label}</strong>
        <span>{node.count} menções</span>
        <ul>{links.slice(0, 10).map((l, i) => <li key={i}>{l.label} · {name(l.source === node.id ? l.target : l.source)} ({l.weight})</li>)}</ul>
        <div className="refs">{node.sources.slice(0, 10).map(n => <button key={n} className="ref" onClick={() => open(n)}>[{n}]</button>)}</div>
      </aside>}
    </div>
    <section>
      <SectionTitle title="Entidades" count={entities.length}><SearchField label="Filtrar entidades" value={term} onChange={setTerm}/></SectionTitle>
      <p className="muted">Organizações, lugares, produtos, domínios e vulnerabilidades. Pessoas não são extraídas.</p>
      <div className="table-wrap" tabIndex={0} role="region" aria-label="Tabela de entidades"><table className="intel-table">
        <thead><tr><th>Entidade</th><th>Tipo</th><th>Menções</th><th>Fontes</th></tr></thead>
        <tbody>{list.slice(0, 80).map(e => <tr key={e.id}>
          <th scope="row"><button className="text-link" onClick={() => setSelected(e.id)}>{e.label}</button></th><td>{e.type}</td><td>{e.count}</td>
          <td><span className="refs">{e.sources.slice(0, 6).map(n => <button key={n} className="ref" onClick={() => open(n)}>[{n}]</button>)}</span></td>
        </tr>)}</tbody>
      </table></div>
    </section>
  </div>
}
