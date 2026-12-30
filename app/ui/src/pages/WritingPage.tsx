import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { FileText, Plus } from 'lucide-react'
import api from '../services/api'
import { message, root, teams } from '../components/WritingTools'

type Kind = 'guide' | 'example' | 'fact'
type Entry = {
  entry_id: string; kind: Kind; content: string; reviewer: string; note: string
  source: string; expires: string | null; version: number; status: string; active: boolean
}
type Workspace = {name: string; starter: string; entries: Entry[]}
type Save = (request: () => Promise<unknown>, success: string) => Promise<boolean>
const labels = {guide:'Writing guide', example:'Style example', fact:'Verified fact'}

export default function WritingPage() {
  const [params,setParams] = useSearchParams()
  const id = params.get('team') ?? ''
  const team = Object.keys(teams).includes(id) ? id : 'ceat'
  return <div className="max-w-6xl space-y-5">
    <div className="flex flex-wrap justify-between items-center gap-3">
      <div><h2 className="font-bold text-2xl text-gray-900">Writing lab</h2>
        <p className="text-sm text-gray-500 mt-1">Manage writing guides, approved style examples and verified facts for each business.</p>
      </div>
      <select className="input max-w-xs" aria-label="Business" value={team} onChange={e=>setParams({team:e.target.value})}>
        {Object.entries(teams).map(([k,v])=><option key={k} value={k}>{v}</option>)}
      </select>
    </div>
    <Team key={team} id={team}/>
  </div>
}

function Team({id}: {id: string}) {
  const url = root+'/'+id
  const [data,setData] = useState<Workspace>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')
  const reload = async () => setData((await api.get<Workspace>(url)).data)
  useEffect(()=>{reload().catch(e=>setError(message(e)))},[url])
  const save: Save = async (request,success) => {
    setBusy(true); setNotice(''); setError('')
    try {
      await request()
      await reload()
      setNotice(success)
      return true
    } catch(e) {setError(message(e)); return false}
    finally {setBusy(false)}
  }
  const active = data?.entries.filter(x=>x.active) ?? []
  const examples = active.filter(x=>x.kind==='example')
  return <>
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
      {[
        ['Writing guide', active.some(x=>x.kind==='guide') ? 'Signed off' : 'Starter'],
        ['Style examples', examples.length+' / 10–15'],
        ['Verified facts', active.filter(x=>x.kind==='fact').length],
      ].map(([label,value])=><div key={label} className="card p-4"><p className="text-xs text-gray-500">{label}</p>
        <strong className="text-xl text-gray-900">{value}</strong></div>)}
    </div>
    {busy && <p role="status" className="text-sm text-zen-700">Working…</p>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {!busy && notice && <p role="status" className="text-sm text-green-700">{notice}</p>}
    {data && <fieldset disabled={busy} className="min-w-0">
      <Library data={data} save={save} url={url}/>
    </fieldset>}
  </>
}

type SectionProps = {data: Workspace; save: Save; url: string}
function Library({data,save,url}: SectionProps) {
  const [editing,setEditing] = useState<Entry>()
  const [kind,setKind] = useState<Kind>('guide')
  const guide = data.entries.find(e=>e.kind==='guide')
  const current = kind==='guide' ? guide : editing
  const choose = (k: Kind, row?: Entry) => {setKind(k); setEditing(row)}
  const count = data.entries.filter(x=>x.kind==='example' && x.active && x.note).length
  return <div className="grid lg:grid-cols-2 gap-5 items-start">
    <form className="card p-5 space-y-3 text-sm" key={current?.entry_id+':'+current?.version+kind}
      onSubmit={async e=>{
        e.preventDefault()
        const form = e.currentTarget
        const fields = Object.fromEntries(new FormData(form))
        const body = {...fields, kind, version:current?.version ?? 0, entry_id:current?.entry_id, confirmed:true}
        if (await save(()=>api.post(url+'/library',body),'Saved for '+data.name+'.')) {
          form.reset()
          setEditing(undefined)
        }
      }}>
      <div className="flex items-center gap-2 font-semibold"><FileText size={17}/>{current ? 'Revise' : 'Add'} {labels[kind].toLowerCase()}</div>
      <select className="input" aria-label="Resource type" value={kind} onChange={e=>choose(e.target.value as Kind)}>
        {Object.entries(labels).map(([k,label])=><option key={k} value={k}>{label}</option>)}
      </select>
      <label className="block">{kind==='guide'?'Audience, wording, length, closing and hashtags':kind==='example'?'Complete approved post':'One verified statement'}
        <textarea className="input mt-1" required name="content" maxLength={4000} rows={8}
          defaultValue={current?.content ?? (kind==='guide'?data.starter:'')}/>
      </label>
      <label className="block">Source or document reference
        <input className="input mt-1" required name="source" maxLength={500} defaultValue={current?.source}/>
      </label>
      {kind==='fact' && <label className="block">Valid through<input required className="input mt-1" type="date" name="expires" defaultValue={current?.expires ?? ''}/></label>}
      {kind==='example' && <label className="block">Why this represents the brand (optional)
        <input name="note" className="input mt-1" maxLength={500} defaultValue={current?.note}/>
      </label>}
      <label className="block">Approver name<input required name="reviewer" maxLength={120} className="input mt-1"/></label>
      <label className="flex gap-2 items-start text-xs text-gray-600"><input type="checkbox" required/>
        I confirm this material is approved for {data.name} and may be used with the writing service.</label>
      <button className="btn-primary">{kind==='guide'?'Sign off guide':'Save approved '+labels[kind].toLowerCase()}</button>
      {editing && <button type="button" className="btn-ghost" onClick={()=>choose(kind)}>Cancel edit</button>}
    </form>
    <section className="card p-5 space-y-4 text-sm">
      <h3 className="font-semibold">{data.name} brand library</h3>
      <p className="text-gray-500">Add 10–15 posts and explain why two stand out. {count} annotated. Only facts can support company claims.</p>
      <div className="flex flex-wrap gap-2">{(['example','fact'] as const).map(k=>
        <button key={k} className="btn-secondary btn-sm" onClick={()=>choose(k)}><Plus size={14}/>{labels[k]}</button>)}</div>
      {!guide?.active && <p className="text-xs text-amber-800 bg-amber-50 p-3 rounded-xl">The starter guide is in use until a reviewer signs off.</p>}
      {data.entries.map(row=><article key={row.entry_id} className="pt-3 border-t space-y-2">
        <div className="flex items-center justify-between"><strong>{labels[row.kind]} · v{row.version}</strong>
          <span className={row.active?'status-approved':'status-pending'}>{row.active?'Active':row.status==='retired'?'Retired':'Expired'}</span></div>
        <p className="whitespace-pre-wrap break-words max-h-48 overflow-auto">{row.content}</p>
        <p className="text-xs text-gray-500 break-words">{row.source} · {row.reviewer}{row.expires && ' · Through '+row.expires}</p>
        {row.note && <p className="text-xs">{row.note}</p>}
        <button className="btn-secondary btn-sm" onClick={()=>choose(row.kind,row)}>Edit</button>
        {row.status!=='retired' && <button className="btn-ghost btn-sm" onClick={async ()=>{
          if (await save(()=>api.delete(url+'/library/'+row.entry_id+'/'+row.version),'Removed from new drafts.')) setEditing(undefined)
        }}>Retire</button>}
      </article>)}
    </section>
  </div>
}
