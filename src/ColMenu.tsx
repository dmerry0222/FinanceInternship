import { useEffect, useRef, useState } from 'react'

export type SortDir = 'asc' | 'desc'
const LONG_LIST = 10   // option lists longer than this get a find-in-list box

function CheckList({ label, options, selected, onChange, optionLabel }: {
  label: string; options: string[]; selected?: Set<string>; onChange?: (s: Set<string>) => void; optionLabel?: (v: string) => string
}) {
  const [find, setFind] = useState('')
  const lab = optionLabel ?? ((v: string) => v || '(blank)')
  const toggle = (v: string) => {
    const next = new Set(selected)
    if (next.has(v)) next.delete(v); else next.add(v)
    onChange?.(next)
  }
  return (
    <>
      {options.length > LONG_LIST && <input className="input colmenu-find" placeholder="Find in list" aria-label={`Find in ${label} list`} value={find} onChange={(e) => setFind(e.target.value)} />}
      <div className="colmenu-list">
        {options.filter((v) => !find || lab(v).toLowerCase().includes(find.toLowerCase())).map((v) => (
          <label key={v}><input type="checkbox" checked={selected?.has(v) ?? false} onChange={() => toggle(v)} />{lab(v)}</label>
        ))}
        {options.length === 0 && <span className="muted" style={{ padding: '4px 10px' }}>No values</span>}
      </div>
    </>
  )
}

/** A column header that opens a popup: sort ascending or descending, then a checkbox filter (or a "contains" box). */
export default function ColMenu({ label, title, align, sort, onSort, options, selected, onChange, optionLabel, text, onText }: {
  label: string; title?: string; align?: 'num'
  sort?: SortDir | null; onSort?: (d: SortDir) => void
  options?: string[]; selected?: Set<string>; onChange?: (s: Set<string>) => void
  optionLabel?: (v: string) => string
  text?: string; onText?: (s: string) => void
}) {
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null)
  const menu = useRef<HTMLDivElement>(null)
  const filtered = (!!selected && selected.size > 0) || !!text

  useEffect(() => {
    if (!pos) return
    const away = (e: Event) => { if (!menu.current?.contains(e.target as Node)) setPos(null) }
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setPos(null) }
    document.addEventListener('mousedown', away)
    document.addEventListener('scroll', away, true)
    document.addEventListener('keydown', key)
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('scroll', away, true); document.removeEventListener('keydown', key) }
  }, [pos])

  const open = (e: React.MouseEvent<HTMLButtonElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    setPos(pos ? null : { x: Math.max(8, Math.min(r.left, window.innerWidth - 240)), y: r.bottom + 4 })
  }

  return (
    <>
      <button type="button" className={`colbtn ${align === 'num' ? 'num' : ''} ${sort || filtered ? 'active' : ''}`} onClick={open} title={title} aria-haspopup="menu" aria-expanded={!!pos}>
        {label}
        <span className="colmark" aria-hidden="true">{sort === 'asc' ? '↑' : sort === 'desc' ? '↓' : filtered ? '●' : '▾'}</span>
        {filtered && <span className="sr-only"> (filtered)</span>}
      </button>
      {pos && (
        <div className="colmenu" ref={menu} style={{ left: pos.x, top: pos.y }} role="menu">
          {onSort && (
            <>
              <button type="button" role="menuitem" className={sort === 'asc' ? 'on' : ''} onClick={() => { onSort('asc'); setPos(null) }}>↑ Sort ascending</button>
              <button type="button" role="menuitem" className={sort === 'desc' ? 'on' : ''} onClick={() => { onSort('desc'); setPos(null) }}>↓ Sort descending</button>
            </>
          )}
          {onSort && (options || onText) && <hr />}
          {onText && <input className="input colmenu-find" autoFocus placeholder="Contains" aria-label={`${label} contains`} value={text ?? ''} onChange={(e) => onText(e.target.value)} />}
          {options && <CheckList label={label} options={options} selected={selected} onChange={onChange} optionLabel={optionLabel} />}
          {(options || onText) && <button type="button" className="colmenu-clear" disabled={!filtered} onClick={() => { onChange?.(new Set()); onText?.('') }}>Clear filter</button>}
        </div>
      )}
    </>
  )
}
