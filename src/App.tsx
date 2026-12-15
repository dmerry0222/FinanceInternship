import { useEffect, useMemo, useState } from 'react'
import DataTable, { type Column } from './DataTable'

type Job = {
  id: string; title: string; employer: string; industry: string; area: string; fit: string
  location: string; mode: string; start: string; term: string; posted: string; updated: string
  pay_min: number | null; pay_max: number | null; pay_per: string; employment: string
  expires: string; about: string; description: string
  apply_url: string; handshake_url: string
}
type Data = { generated: string; count: number; rows: Job[] }

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** 2026-12-08 -> "Dec 8, 2026" (built from the parts, so the time zone cannot shift the day). */
const fmtDate = (iso: string) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  return m ? `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])}, ${m[1]}` : ''
}
const money = (n: number) => (n >= 1000 ? `$${Math.round(n / 1000)}k` : `$${n}`)
const pay = (r: Job) => {
  if (r.pay_min == null && r.pay_max == null) return ''
  const per = /hour/i.test(r.pay_per) ? '/hr' : /annual|year/i.test(r.pay_per) ? '/yr' : ''
  const f = (n: number) => (per === '/hr' ? `$${n}` : money(n))
  const a = r.pay_min ?? r.pay_max!, b = r.pay_max ?? r.pay_min!
  return (a === b ? f(a) : `${f(a)} to ${f(b)}`) + per
}

const makeColumns = (open: (r: Job) => void): Column<Job>[] => [
  { key: 'employer', header: 'Employer', get: (r) => r.employer, filter: 'text', className: 'w-employer' },
  {
    key: 'title', header: 'Job title', get: (r) => r.title, filter: 'text', className: 'w-role',
    render: (r) => <a className="plain-link" href={r.handshake_url} target="_blank" rel="noopener noreferrer" title={r.handshake_url}>{r.title}</a>,
  },
  { key: 'area', header: 'Area', get: (r) => r.area },
  { key: 'start', header: 'Start date', get: (r) => fmtDate(r.start), sortValue: (r) => r.start || null, filter: false },
  { key: 'expires', header: 'Apply by', title: 'Application deadline, when the posting lists one', get: (r) => fmtDate(r.expires), sortValue: (r) => r.expires || null, filter: false },
  { key: 'location', header: 'Location', get: (r) => r.location, filter: 'text' },
  { key: 'mode', header: 'Work mode', get: (r) => r.mode },
  { key: 'pay', header: 'Pay', get: (r) => pay(r), sortValue: (r) => r.pay_min ?? r.pay_max, filter: false },
  { key: 'apply', header: 'Apply', title: "The employer's own application page, when the posting has one", get: (r) => (r.apply_url ? 'Employer site' : ''), filter: false, sortable: false,
    render: (r) => r.apply_url ? <a className="plain-link" href={r.apply_url} target="_blank" rel="noopener noreferrer">Employer site</a> : null },
  {
    key: 'about', header: 'Description', title: 'Click to read the posting description', get: (r) => r.about, filter: 'text', sortable: false, className: 'w-about',
    render: (r) => r.about
      ? <a className="plain-link" href={r.handshake_url} title="Read the description" onClick={(e) => { e.preventDefault(); open(r) }}>{r.about}</a>
      : <span className="muted">See Handshake</span>,
  },
]

function Details({ job, onClose }: { job: Job; onClose: () => void }) {
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', key)
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', key); document.body.style.overflow = '' }
  }, [onClose])
  const facts: [string, string][] = [
    ['Employer', job.employer], ['Apply by', fmtDate(job.expires)], ['Posted', fmtDate(job.posted)],
    ['Start', fmtDate(job.start) || job.term], ['Location', job.location], ['Work mode', job.mode], ['Pay', pay(job)],
  ].filter(([, v]) => v) as [string, string][]
  return (
    <div className="backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
        <div className="modal-head">
          <h2 id="modal-title">{job.title}</h2>
          <button type="button" className="modal-x" onClick={onClose} aria-label="Close">×</button>
        </div>
        <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
        <div className="modal-body">{job.description || job.about || 'No description is on file. Open the posting in Handshake.'}</div>
        <div className="modal-foot">
          <a className="plain-link" href={job.handshake_url} target="_blank" rel="noopener noreferrer">{job.handshake_url}</a>
          {job.apply_url && <a className="plain-link" href={job.apply_url} target="_blank" rel="noopener noreferrer">Employer site</a>}
        </div>
      </div>
    </div>
  )
}

export default function App() {
  const [data, setData] = useState<Data | null>(null)
  const [err, setErr] = useState('')
  const [job, setJob] = useState<Job | null>(null)
  useEffect(() => {
    fetch(`${import.meta.env.BASE_URL}internships.json`).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.json() })
      .then(setData).catch((e) => setErr(String(e.message || e)))
  }, [])
  const rows = useMemo(() => data?.rows ?? [], [data])
  const columns = useMemo(() => makeColumns(setJob), [])
  // A column with nothing in it for any row is left out (it comes back by itself once the data has values).
  const shownColumns = useMemo(() => columns.filter((c) => rows.some((r) => { const v = c.get(r); return v !== null && v !== undefined && v !== '' })), [columns, rows])

  return (
    <main className="page">
      <h1>Finance internships</h1>
      <div className="rule" />
      <p className="lede">
        Internships posted to Handshake for Suffolk students that look like finance roles.
        Use the column headers to sort and filter. Handshake links need your Suffolk sign-in.
        {data && <> Updated {fmtDate(data.generated)}.</>}
      </p>
      {err && <p role="alert" className="notice">The list could not be loaded ({err}).</p>}
      {!data && !err && <p className="muted">Loading</p>}
      {data && <DataTable tableId="finance-internships" rows={rows} columns={shownColumns} rowKey={(r) => r.id} searchPlaceholder="Search employer, role, location" />}
      {job && <Details job={job} onClose={() => setJob(null)} />}
    </main>
  )
}
