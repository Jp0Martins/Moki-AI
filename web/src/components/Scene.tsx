import { useEffect, useId, useRef } from 'react'
import { Moki, type Mood, type Pose } from './ui'

/** Moki desenhado em linha para animar o braço, piscar e seguir o cursor com o olhar. */
function Figure({ mood }: { mood: Mood }) {
  return <span className={'mascot full figure mood-' + mood}>
    <svg viewBox="0 0 180 260" fill="#514f56" stroke="#0b0b0e" strokeLinejoin="round" strokeLinecap="round" strokeWidth="4">
      <path className="wave-arm" d="M65 196Q31 176 28 101L15 105Q1 92 7 80L18 82Q15 66 31 73L41 95Q48 145 70 154"/>
      <g className="torso">
        <path d="M51 95Q28 78 43 69L59 66L64 81Q53 78 65 89L119 88Q137 82 139 56L165 61Q158 102 106 111ZM68 44L54 77L64 76L52 111L61 110L47 144L56 143L45 174L58 174"/>
        <path d="M70 49L50 193Q26 202 20 245L44 248Q58 212 72 217Q93 217 91 234L116 228Q117 206 97 198L114 51Z"/>
        <g className="head">
          <path d="M55 38Q62 18 76 10Q88 4 84 21L105 19Q128 -1 126 19Q142 18 132 33Q129 65 94 71Q56 71 55 38Z"/>
          <path d="M60 40Q86 80 127 33" fill="none"/>
          <path d="M82 44l2 3m12-4-2 3m-1-17v2" stroke="#27262b"/>
          <g className="eye"><ellipse cx="59" cy="36" rx="14" ry="12" fill="#d7f03a"/><circle className="pupil" cx="60" cy="36" r="6" fill="#09090c"/></g>
          <g className="eye"><ellipse cx="128" cy="31" rx="14" ry="12" fill="#d7f03a"/><circle className="pupil" cx="127" cy="31" r="6" fill="#09090c"/></g>
        </g>
      </g>
    </svg>
  </span>
}

/** Ilustração local em camadas. Cada instância precisa de ids distintos para os gradientes. */
export default function Field({ pose = 'body', mood = 'idle', compact = false }: { pose?: Pose; mood?: Mood; compact?: boolean }) {
  const id = useId().replaceAll(':', '')
  const fill = (part: string) => 'url(#' + id + part + ')'
  const trees = [0, 39, 64, 89, 114, 142, 162, 192, 213, 233, 262, 309, 344, 375, 415, 464, 497, 535, 577, 613, 653, 680]
  const scene = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Profundidade suave com o cursor. Desligada no toque e com movimento reduzido.
    const el = scene.current
    const host = el?.closest('section') as HTMLElement | null
    if (!el || !host || matchMedia('(prefers-reduced-motion: reduce), (pointer: coarse)').matches) return
    let frame = 0
    const move = (e: PointerEvent) => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const r = host.getBoundingClientRect()
        const x = Math.max(-1, Math.min(1, ((e.clientX - r.left) / r.width) * 2 - 1))
        const y = Math.max(-1, Math.min(1, ((e.clientY - r.top) / r.height) * 2 - 1))
        el.style.setProperty('--px', x.toFixed(3))
        el.style.setProperty('--py', y.toFixed(3))
      })
    }
    const leave = () => { el.style.setProperty('--px', '0'); el.style.setProperty('--py', '0') }
    host.addEventListener('pointermove', move)
    host.addEventListener('pointerleave', leave)
    return () => { cancelAnimationFrame(frame); host.removeEventListener('pointermove', move); host.removeEventListener('pointerleave', leave) }
  }, [])
  return <div ref={scene} className={'field-scene' + (compact ? ' compact-scene' : '')} aria-hidden="true">
    <svg viewBox="0 0 690 390" fill="none" preserveAspectRatio="xMaxYMax slice">
      <defs>
        <linearGradient id={id + 'sky'} x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#1b2928"/><stop offset=".62" stopColor="#415944"/><stop offset="1" stopColor="#7a8e50"/>
        </linearGradient>
        <linearGradient id={id + 'light'} x1=".5" y1="0" x2=".5" y2="1">
          <stop stopColor="#edff9d"/><stop offset=".75" stopColor="#d7f03a"/><stop offset="1" stopColor="#9ebb30"/>
        </linearGradient>
        <radialGradient id={id + 'air'}>
          <stop stopColor="#cde064" stopOpacity=".47"/><stop offset=".85" stopColor="#cde064" stopOpacity="0"/>
        </radialGradient>
        <pattern id={id + 'grid'} width="44" height="44" patternUnits="userSpaceOnUse">
          <path d="M0 0H44V44" stroke="#edf3cb" strokeWidth=".6" opacity=".21"/>
        </pattern>
        <path id={id + 'tree'} d="M-3 0L-2-9L-38-10L-21-19L-40-19L-20-35L-34-34L-15-58L-28-54L-11-76L-21-72L-9-93L-16-89L-1-137L10-97L6-99L18-76L10-79L25-54L17-58L33-38L21-41L41-20L28-22L40-10L3-10L4 0Z"/>
        <path id={id + 'spark'} d="M0-8Q0-1 7 0Q0 1 0 8Q-1 1-7 0Q-1-1 0-8"/>
      </defs>
      <path fill={fill('sky')} d="M0 0H690V390H0Z"/>
      <ellipse className="air" cx="465" cy="188" rx="315" ry="298" fill={fill('air')}/>
      <path fill={fill('grid')} d="M0 0H690V390H0Z"/>
      <path className="shooting" d="M120 40L250 92" stroke="#f6ffd2" strokeWidth="2" strokeLinecap="round" pathLength="100"/>
      <g className="layer far">
      <g className="moon">
        <g stroke="#eaf4c4" opacity=".34" strokeDasharray="1 5">
          <circle className="ring-slow" cx="458" cy="193" r="150"/>
          <circle className="ring-rev" cx="458" cy="193" r="174" strokeDasharray="23 2 2 2 2 2"/>
        </g>
        <g className="satellite"><circle cx="458" cy="43" r="3.5" fill="#edff9d"/></g>
        <circle cx="458" cy="193" r="129" fill={fill('light')}/>
      </g>
      <g opacity=".45" fill="#f6ffd2">
        <path className="cloud" d="M240 131C273 127 278 133 296 128C310 122 334 124 339 128L384 132Z"/>
        <path className="cloud slow" d="M533 161C552 152 562 162 591 153C605 150 615 155 623 160L665 162Z"/>
      </g>
      <g fill="#e4f5ac">
        {[ [312,84,1], [608,79,.8], [501,21,.7], [151,109,.6], [355,104,.6], [380,29,.4], [528,55,.4], [216,110,.4], [639,117,.4] ].map(([x,y,s],i) =>
          <use key={i} href={'#'+id+'spark'} transform={`translate(${x} ${y}) scale(${s})`} className={i % 2 ? 'twinkle' : ''}/>)}
      </g>
      </g>
      <g className="layer mid">
      <path fill="#758956" d="M0 245L154 183L198 211L264 176L314 192L349 165L384 208L421 200L480 229L532 184L568 196L612 158L690 213V390H0Z"/>
      <path fill="#546c4b" d="M0 247L141 216L226 180L286 218L326 206L420 241L492 254L582 212L664 176L690 201V390H0Z"/>
      <g fill="#405a44">
        {trees.map((x,i) => <use key={x} href={'#'+id+'tree'} transform={`translate(${x} ${252 - Math.cos(i * .63) * 16}) scale(${.28 + (i % 5) * .045})`}/>)}
        <path d="M0 224Q110 243 189 230T360 244T539 238T690 226V390H0Z"/>
      </g>
      <g fill="#2e493b">
        {trees.map((x,i) => <use key={x} href={'#'+id+'tree'} transform={`translate(${x} ${295 - Math.cos(i * .31) * 30}) scale(${.5 + (i % 3) * .16})`}/>)}
        <path d="M0 281C106 245 241 310 309 298Q490 341 690 243V390H0Z"/>
      </g>
      <g fill="#1b302a">
        <use href={'#'+id+'tree'} transform="translate(298 332) scale(1.16 1.38)"/>
        <use href={'#'+id+'tree'} transform="translate(239 339) scale(1.21 1.93)"/>
        <use href={'#'+id+'tree'} transform="translate(634 334) scale(1.4 1.89)"/>
        <use href={'#'+id+'tree'} transform="translate(590 349) scale(1.15 1.31)"/>
        <path d="M0 298Q100 255 262 302L352 335Q535 323 690 265V390H0Z"/>
      </g>
      </g>
      <g className="layer near">
      <path fill="#152320" d="M171 390L320 346L378 326L401 310L503 306L549 320L626 390Z"/>
      <path fill="#314535" d="M336 348L380 321L400 309L518 309L567 324L497 334L468 355L440 331Z"/>
      <path fill="#879f41" d="M343 337L386 307L428 303L500 305L541 311L564 324L526 320L493 327L444 319L392 323Z"/>
      <path fill="#b6cc4a" d="M347 334L380 310L375 296L391 307L389 294L401 305L489 305L537 308L551 292L544 310L568 301L556 317L515 314L463 318L389 314Z"/>
      <ellipse cx="452" cy="310" rx="64" ry="6" fill="#3e532d" opacity=".65"/>
      <g fill="#14211e">
        <use href={'#'+id+'tree'} transform="translate(682 362) scale(2.6 3.09)"/>
        <use href={'#'+id+'tree'} transform="translate(168 330) scale(1.74 2.48)"/>
        <path d="M0 313C216 272 221 329 350 348S551 368 618 339L668 321L690 301V390H0Z"/>
      </g>
      <g fill="#0f1817">
        <path d="M0 276Q203 272 348 367L321 342L368 359L359 329L380 358L391 337L391 372Q492 395 550 356L536 341L565 347L564 327L577 346L583 313L593 332L611 306L612 324L690 272V390H0Z"/>
      </g>
      </g>
      <g fill="#d7f03a" className="fireflies">
        {[[228,259,2],[618,284,2],[301,324,2],[596,307,1.5],[301,213,1.5],[391,347,1.5],[542,336,2],[180,300,1.6],[660,250,1.4],[470,280,1.2]].map(([x,y,r],i) =>
          <circle key={i} cx={x} cy={y} r={r} style={{ animationDelay: `${(i * 0.73) % 4}s`, animationDuration: `${5 + (i % 4)}s` }}/>)}
      </g>
    </svg>
    {pose === 'body' ? <Figure mood={mood}/> : <Moki pose={pose} mood={mood}/>}
  </div>
}
