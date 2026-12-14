import { lazy } from 'react'

/** A cena ilustrada é carregada sob demanda; a abertura cobre o primeiro carregamento. */
export const Field = lazy(() => import('./Scene'))

export function Contours() {
  return <svg className="contours" viewBox="0 0 460 244" preserveAspectRatio="xMaxYMid slice" aria-hidden="true">
    {Array.from({ length: 29 }, (_, i) => <path key={i} fill="none" stroke="currentColor" strokeWidth=".9"
      d={`M${i * 7 - 77} 254C${16 + 5*i} ${140 + i} ${150 + 4*i} ${268 - i*3} ${149 + 5*i} ${158+i*2}S${411+i*3} ${122+i*6} ${300+i*9} -19`}/>)}
  </svg>
}

