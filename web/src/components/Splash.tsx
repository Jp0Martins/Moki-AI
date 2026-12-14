import { useEffect, useState } from 'react'
import { base } from '../api'

/** Abertura curta a cada entrada: logo, órbitas em volta do círculo e saída. Clique ou tecla pulam. */
const TOTAL = 4800
const EXIT = 650

export function splashEnabled() {
  try { return localStorage.getItem('moki.splash') !== 'off' } catch { return true }
}

export function Splash({ onDone }: { onDone: () => void }) {
  const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches
  const [leaving, setLeaving] = useState(false)
  useEffect(() => {
    const total = reduced ? 1400 : TOTAL
    const leave = window.setTimeout(() => setLeaving(true), total - EXIT)
    const done = window.setTimeout(onDone, total)
    const skip = () => { setLeaving(true); window.setTimeout(onDone, reduced ? 0 : 280) }
    window.addEventListener('keydown', skip, { once: true })
    return () => { window.clearTimeout(leave); window.clearTimeout(done); window.removeEventListener('keydown', skip) }
  }, [onDone, reduced])
  return <div className={'splash' + (leaving ? ' leaving' : '') + (reduced ? ' still' : '')} role="status" aria-label="Abrindo o Moki"
    onClick={() => { setLeaving(true); window.setTimeout(onDone, 280) }}>
    <div className="splash-stage" aria-hidden="true">
      <svg className="splash-orbits" viewBox="0 0 300 300">
        <defs>
          <radialGradient id="splash-glow">
            <stop stopColor="#d7f03a" stopOpacity=".55"/><stop offset=".7" stopColor="#d7f03a" stopOpacity="0"/>
          </radialGradient>
          <linearGradient id="splash-disc" x1=".5" y1="0" x2=".5" y2="1">
            <stop stopColor="#f1ffb0"/><stop offset=".7" stopColor="#d7f03a"/><stop offset="1" stopColor="#9ebb30"/>
          </linearGradient>
          <linearGradient id="splash-comet" x1="0" y1="0" x2="1" y2="0">
            <stop stopColor="#d7f03a" stopOpacity="0"/><stop offset="1" stopColor="#edff9d"/>
          </linearGradient>
        </defs>
        <circle className="glow" cx="150" cy="150" r="148" fill="url(#splash-glow)"/>
        <circle className="ring ring-a" cx="150" cy="150" r="128" pathLength="100"/>
        <circle className="ring ring-b" cx="150" cy="150" r="108" pathLength="100"/>
        <circle className="progress" cx="150" cy="150" r="92" pathLength="100"/>
        <g className="orbit orbit-a"><path d="M150 22a128 128 0 0 1 70 21" stroke="url(#splash-comet)"/><circle cx="220" cy="43" r="5"/></g>
        <g className="orbit orbit-b"><circle cx="150" cy="42" r="3.5"/></g>
        <g className="orbit orbit-c"><circle cx="150" cy="258" r="2.5"/><circle cx="58" cy="150" r="2"/></g>
        <circle className="disc" cx="150" cy="150" r="78" fill="url(#splash-disc)"/>
        <g className="sparks">
          <path d="M66 70l3 9 9 3-9 3-3 9-3-9-9-3 9-3Z"/><path d="M238 226l2 7 7 2-7 2-2 7-2-7-7-2 7-2Z"/>
          <path d="M246 76l2 6 6 2-6 2-2 6-2-6-6-2 6-2Z"/>
        </g>
      </svg>
      <img className="splash-moki" src={base + 'brand/face.svg'} alt="" draggable="false"/>
    </div>
    <div className="splash-word" aria-hidden="true">
      {'moki'.split('').map((c, i) => <span key={i} style={{ animationDelay: 1.15 + i * .09 + 's' }}>{c}</span>)}
      <span className="dot" style={{ animationDelay: '1.55s' }}>.</span>
    </div>
    <p className="splash-motto" aria-hidden="true">Stay curious.</p>
  </div>
}
