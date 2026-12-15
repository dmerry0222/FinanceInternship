import { useCallback, useEffect, useState } from 'react'

/** Remembers a table's search, sort and filters between visits, in the browser's localStorage. */
export type TableView = {
  q: string
  sort: { key: string; dir: 'asc' | 'desc' } | null
  filters: Record<string, string[]>   // column key -> checked values
  text: Record<string, string>        // column key -> "contains" text
}
export const EMPTY_VIEW: TableView = { q: '', sort: null, filters: {}, text: {} }

const load = (id: string): TableView => {
  try { return { ...EMPTY_VIEW, ...JSON.parse(localStorage.getItem(`fin.view.${id}`) || '{}') } } catch { return EMPTY_VIEW }
}

export const isFiltered = (v: TableView) =>
  !!v.q || Object.values(v.filters).some((a) => a.length) || Object.values(v.text).some(Boolean)

export function useViewState(id: string): [TableView, (patch: Partial<TableView>) => void, () => void] {
  const [view, setView] = useState<TableView>(() => load(id))
  useEffect(() => { localStorage.setItem(`fin.view.${id}`, JSON.stringify(view)) }, [id, view])
  const patch = useCallback((p: Partial<TableView>) => setView((v) => ({ ...v, ...p })), [])
  const clear = useCallback(() => setView((v) => ({ ...EMPTY_VIEW, sort: v.sort })), [])
  return [view, patch, clear]
}
