import { useEffect, useMemo, useState } from 'react'
import ColMenu from './ColMenu'
import { isFiltered, useViewState } from './viewState'

/** One column of the table. Change `header` to rename it, `render` to change what a cell shows.
 *  - get: the plain value (sorting, searching, filtering, and display when there is no `render`)
 *  - filter: 'select' (checkboxes, default), 'text' ("contains") or false
 *  - sortValue: sort by something other than `get` (blanks sort last either way) */
export type Column<T> = {
  key: string; header: string; title?: string
  get: (r: T) => string | number | null | undefined
  render?: (r: T) => React.ReactNode
  values?: (r: T) => string[]
  sortValue?: (r: T) => string | number | null
  filter?: 'select' | 'text' | false
  sortable?: boolean
  className?: string
}

const cmp = (x: string | number, y: string | number) =>
  typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })
const blank = (v: unknown) => v === null || v === undefined || v === ''

export default function DataTable<T>({ tableId, rows, columns, rowKey, searchPlaceholder = 'Search', limit = 200, emptyText = 'Nothing matches these filters.', toolbar }: {
  tableId: string; rows: T[]; columns: Column<T>[]; rowKey: (r: T) => string | number
  searchPlaceholder?: string; limit?: number; emptyText?: string; toolbar?: React.ReactNode
}) {
  const [view, patch, clear] = useViewState(tableId)
  const [shown, setShown] = useState(limit)
  const valsOf = (c: Column<T>, r: T) => (c.values ? c.values(r) : [String(c.get(r) ?? '')])

  const out = useMemo(() => {
    const q = view.q.trim().toLowerCase()
    const sel = columns.filter((c) => view.filters[c.key]?.length)
    const txt = columns.filter((c) => view.text[c.key])
    let list = rows.filter((r) =>
      sel.every((c) => { const want = view.filters[c.key], have = valsOf(c, r); return have.some((v) => want.includes(v)) }) &&
      txt.every((c) => String(c.get(r) ?? '').toLowerCase().includes(view.text[c.key].toLowerCase())) &&
      (!q || columns.some((c) => String(c.get(r) ?? '').toLowerCase().includes(q))))
    const sc = view.sort && columns.find((c) => c.key === view.sort!.key)
    if (sc) {
      const f = sc.sortValue ?? ((r: T) => sc.get(r) ?? null), m = view.sort!.dir === 'asc' ? 1 : -1
      list = [...list].sort((a, b) => {
        const x = f(a), y = f(b)
        if (blank(x) || blank(y)) return blank(x) && blank(y) ? 0 : blank(x) ? 1 : -1   // blanks last in either direction
        return cmp(x as string | number, y as string | number) * m
      })
    }
    return list
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, columns, view])

  // Checkbox choices come from ALL rows, so ticking one never hides the others.
  const options = useMemo(() => {
    const o: Record<string, string[]> = {}
    for (const c of columns) if (c.filter !== false && c.filter !== 'text') o[c.key] = [...new Set(rows.flatMap((r) => valsOf(c, r)))].sort(cmp)
    return o
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, columns])

  useEffect(() => { setShown(limit) }, [view, limit])

  return (
    <div className="dt-page">
      <div className="filters">
        <input className="input" style={{ width: 260 }} placeholder={searchPlaceholder} aria-label="Search" value={view.q} onChange={(e) => patch({ q: e.target.value })} />
        {toolbar}
        <div className="grow" />
        {isFiltered(view) && <button className="linkbtn" onClick={clear}>Clear filters</button>}
      </div>
      <div className="table-wrap">
        <table className="t">
          <thead><tr>
            {columns.map((c) => {
              const sort = view.sort?.key === c.key ? view.sort.dir : null
              const isText = c.filter === 'text'
              return (
                <th key={c.key} className={c.className ?? ''}>
                  <ColMenu label={c.header} title={c.title ?? c.header} sort={sort}
                    onSort={c.sortable === false ? undefined : (dir) => patch({ sort: { key: c.key, dir } })}
                    options={c.filter === false || isText ? undefined : options[c.key]} selected={new Set(view.filters[c.key] ?? [])}
                    onChange={(s) => patch({ filters: { ...view.filters, [c.key]: [...s] } })}
                    text={view.text[c.key]} onText={isText ? (t) => patch({ text: { ...view.text, [c.key]: t } }) : undefined} />
                </th>
              )
            })}
          </tr></thead>
          <tbody>
            {out.slice(0, shown).map((r) => (
              <tr key={rowKey(r)}>
                {columns.map((c) => <td key={c.key} className={c.className ?? ''} title={c.render ? undefined : String(c.get(r) ?? '')}>{c.render ? c.render(r) : (c.get(r) ?? '')}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {out.length === 0 && <p className="muted" style={{ padding: 14 }}>{emptyText}</p>}
        {out.length > shown && <p style={{ margin: '10px 14px 14px' }}><button className="btn" onClick={() => setShown(shown + 500)}>Show more ({(out.length - shown).toLocaleString()} left)</button></p>}
      </div>
      <div className="status">{out.length.toLocaleString()} of {rows.length.toLocaleString()} shown</div>
    </div>
  )
}
