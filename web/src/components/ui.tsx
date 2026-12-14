import { useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Check, CircleAlert, Copy, ExternalLink, Info, LoaderCircle, Search, X, type LucideIcon } from 'lucide-react'
import { base } from '../api'
import { safeLink, type Project } from '../model'

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  kind?: 'primary' | 'secondary' | 'quiet' | 'danger'
  icon?: LucideIcon
  busy?: boolean
  small?: boolean
}
export function Button({ kind = 'secondary', icon: Icon, type = 'button', disabled, busy, small, className = '', children, ...props }: ButtonProps) {
  return (
    <button type={type} disabled={disabled || busy} aria-busy={busy} className={`btn ${kind} ${small ? 'small' : ''} ${className}`} {...props}>
      {busy ? <LoaderCircle className="spin" /> : Icon ? <Icon /> : null}
      {children}
    </button>
  )
}

export function IconButton({ title, icon, ...props }: ButtonProps & { title: string; icon: LucideIcon }) {
  return <Button kind="quiet" icon={icon} title={title} aria-label={title} {...props} className={'icon-btn ' + (props.className ?? '')} />
}

export type Pose = 'face' | 'body' | 'search' | 'happy'
export type Mood = 'idle' | 'thinking' | 'curious' | 'working' | 'surprise' | 'happy' | 'confused' | 'alert' | 'rest' | 'party'
export function Moki({ pose = 'face', mood = 'idle', className = '' }: { pose?: Pose; mood?: Mood; className?: string }) {
  const [peek, setPeek] = useState(false)
  return <span className={`mascot ${className} mood-${peek ? 'surprise' : mood}${pose !== 'face' ? ' full' : ''}`} aria-hidden="true"
    onMouseEnter={() => setPeek(true)} onMouseLeave={() => setPeek(false)}>
    <img src={base + 'brand/' + pose + '.svg'} draggable="false" alt="" />
    {mood === 'thinking' && <span className="thinking-dots"><b/><b/><b/></span>}
  </span>
}

export function Logo() {
  return <span className="logo"><Moki/><span>moki<span className="dot">.</span></span></span>
}

export function Loading({ children = 'Carregando…' }: { children?: ReactNode }) {
  return <p className="loading" role="status"><Moki mood="thinking"/>{children}</p>
}

export function ErrorText({ children }: { children?: ReactNode }) {
  return children ? <div className="notice error" role="alert"><CircleAlert/><div>{children}</div></div> : null
}

export function Empty({ title, children, action, pose = 'search', mood = 'rest', inline }: {
  title: string; children?: ReactNode; action?: ReactNode; pose?: Pose; mood?: Mood; inline?: boolean
}) {
  return <div className={'empty' + (inline ? ' inline' : '')}>
    <Moki pose={pose} mood={mood}/>
    <div><h3>{title}</h3>{children && <p>{children}</p>}</div>
    {action}
  </div>
}

export function Dialog({ title, subtitle, onClose, children, busy, className = '', hideHeading, focus }: {
  title: string; subtitle?: string; onClose: () => void; children: ReactNode; busy?: boolean
  className?: string; hideHeading?: boolean; focus?: string
}) {
  const id = useId()
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current!
    if (!el.open) el.showModal()
    el.querySelector<HTMLElement>(focus || 'input:not([type="hidden"]):not([type="checkbox"]):not([type="file"]),textarea')?.focus({ preventScroll: true })
    return () => el.close()
  }, [focus])
  return <dialog ref={ref} aria-labelledby={id} className={className}
    onCancel={e => { e.preventDefault(); e.stopPropagation(); if (!busy) onClose() }}
    onClick={e => { if (e.target === ref.current && !busy) onClose() }}>
    <div className="dialog-body">
      <div className={hideHeading ? 'sr-only' : 'dialog-heading'}>
        <div><h2 id={id}>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>
        {!hideHeading && <IconButton title="Fechar" icon={X} disabled={busy} onClick={onClose}/>}
      </div>
      {children}
    </div>
  </dialog>
}

export function DialogActions({ onClose, submit, busy, disabled, danger, icon, cancel = 'Cancelar', error }: {
  onClose: () => void; submit: string; busy?: boolean; disabled?: boolean; danger?: boolean
  icon?: LucideIcon; cancel?: string; error?: string
}) {
  return <>
    <ErrorText>{error}</ErrorText>
    <footer className="dialog-actions">
      <Button kind="quiet" disabled={busy} onClick={onClose}>{cancel}</Button>
      <Button kind={danger ? 'danger' : 'primary'} type="submit" busy={busy} disabled={disabled} icon={icon}>{submit}</Button>
    </footer>
  </>
}

export function SearchField({ value, onChange, label, placeholder }: {
  value: string; onChange: (text: string) => void; label: string; placeholder?: string
}) {
  return <div className="search-field">
    <Search/><input aria-label={label} type="search" placeholder={placeholder || label} autoComplete="off"
      value={value} onChange={e => onChange(e.target.value)}/>
  </div>
}

export function Heading({ title, description, children, kicker, pose = 'face', mood = 'idle' }: {
  title: string; description?: string; children?: ReactNode; kicker?: string; pose?: Pose | false; mood?: Mood
}) {
  return <header className={'heading' + (pose ? ' with-moki' : '')}>
    {pose && <span className="heading-moki"><Moki pose={pose} mood={mood}/></span>}
    <div>{kicker && <div className="eyebrow">{kicker}</div>}<h1>{title}</h1>{description && <p>{description}</p>}</div>
    {children && <div className="actions">{children}</div>}
  </header>
}

export function SectionTitle({ title, icon: Icon, count, children }: {
  title: string; icon?: LucideIcon; count?: number; children?: ReactNode
}) {
  return <div className="section-title">
    <h2>{Icon && <Icon/>}{title}{count != null && <span className="count">{count}</span>}</h2>
    {children}
  </div>
}

export function Hint({ text }: { text: string }) {
  // The tip lives in data-tip (rendered via CSS) and title, never as a text node,
  // so it never leaks into a wrapping label's accessible name.
  return <span className="hint-i" aria-hidden="true" title={text} data-tip={text}><Info/></span>
}

export function Mark({ project }: { project: Project }) {
  const n = Array.from(project.id).reduce((sum, c) => sum + c.charCodeAt(0), 0) % 5
  return <i className={`project-mark color-${n}`} aria-hidden="true"/>
}

export function CopyText({ value, label = 'Copiar' }: { value: string; label?: string }) {
  const [state, setState] = useState<'idle' | 'success' | 'error'>('idle')
  useEffect(() => {
    if (state === 'idle') return
    const timer = window.setTimeout(() => setState('idle'), 2300)
    return () => clearTimeout(timer)
  }, [state])
  return <span className="copy-text">
    <IconButton small title={state === 'success' ? 'Copiado' : label} icon={state === 'success' ? Check : Copy}
      onClick={() => {
        if (!navigator.clipboard) { setState('error'); return }
        void navigator.clipboard.writeText(value).then(() => setState('success'), () => setState('error'))
      }}/>
    {state !== 'idle' && <span role="status">{state === 'success' ? 'Copiado' : 'Copie manualmente'}</span>}
  </span>
}

export function Digest({ value }: { value: string }) {
  return <div className="digest"><code>{value}</code><CopyText value={value} label="Copiar SHA-256"/></div>
}

export function Source({ value, children }: { value: string; children?: ReactNode }) {
  const href = safeLink(value)
  return href
    ? <a href={href} target="_blank" rel="noopener noreferrer nofollow" className="external">{children || value}<ExternalLink/></a>
    : <span>{value}</span>
}

export function Filter<T extends string>({ title, options, value, onChange }: {
  title: string; options: Record<T, string>; value: T; onChange: (option: T) => void
}) {
  return <select aria-label={title} className="filter" value={value} onChange={e => onChange(e.target.value as T)}>
    {(Object.keys(options) as T[]).map(key => <option value={key} key={key}>{options[key]}</option>)}
  </select>
}

export function Key({ children }: { children: ReactNode }) {
  return <kbd>{children}</kbd>
}

