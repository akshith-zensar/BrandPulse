import { useState } from 'react'
import axios from 'axios'
import { Link } from 'react-router-dom'
import api, { type BrandPulseDraft, type BrandPulseStory, type WritingContext } from '../services/api'

export const teams = { ceat: 'CEAT', kec: 'KEC International', zensar: 'Zensar', raychem: 'Raychem RPG' }
export const root = '/brandpulse/writing'

export function message(err: unknown) {
  const reason = axios.isAxiosError(err) && err.response?.data?.detail
  return typeof reason === 'string' ? reason : 'Could not save or load this item. Check the fields and try again.'
}

export function References({ data }: {data?: WritingContext}) {
  if (!data) return null
  return <details className="rounded-xl border border-gray-200 text-sm text-gray-700 p-3">
    <summary className="cursor-pointer font-medium">Writing sources · {data.method} · {data.examples.length} examples</summary>
    <div className="space-y-3 mt-3 text-xs leading-5">
      <p><strong>Guide {data.guide_version ? 'v' + data.guide_version : ''}</strong> · {data.model}<br/>{data.guide}</p>
      <h5 className="font-semibold">Style examples only</h5>
      {!data.examples.length && <p>No examples used.</p>}
      {data.examples.map((e,i) => <blockquote key={i} className="border-l-2 border-zen-300 pl-3 whitespace-pre-wrap">
        {e.source} · v{e.version}<br/>{e.draft_text}
      </blockquote>)}
      <h5 className="font-semibold">Company facts available to the writer</h5>
      {!data.facts.length && <p>The article was the only factual source.</p>}
      {data.facts.map((f,i) => <p key={i}>{f.content}<br/>{f.source} · v{f.version} · Valid through {f.expires}</p>)}
      <h5 className="font-semibold">Article passages sent to the writer</h5>
      <p className="max-h-48 overflow-auto whitespace-pre-wrap">{data.passages}</p>
    </div>
  </details>
}

export function Reuse({draft}: {draft: BrandPulseDraft}) {
  const [notice, setNotice] = useState('')
  return <details className="rounded-xl border p-3 text-sm">
    <summary className="font-medium cursor-pointer">Use as a future example</summary>
    <form className="space-y-2 mt-3" onSubmit={async e => {
      e.preventDefault()
      const form = new FormData(e.currentTarget)
      try {
        await api.post(root + '/' + draft.business_id + '/library', {
          kind:'example', draft_id:draft.draft_id, content:draft.draft_text,
          source:'Approved post', reviewer:form.get('reviewer'), note:form.get('note'), confirmed:true,
        })
        setNotice('Saved for style only.')
      } catch (err) { setNotice(message(err)) }
    }}>
      <p>Only add this post if you have permission to reuse it for {draft.business_name}.</p>
      <input name="reviewer" aria-label="Approver" className="input" required maxLength={120} placeholder="Approver name"/>
      <input name="note" aria-label="Why it represents the brand" className="input" maxLength={500} placeholder="What makes this a good example?"/>
      <button className="btn-secondary">Confirm and add example</button>
      <p role="status">{notice} <Link className="text-zen-700 underline" to={'/writing?team='+draft.business_id}>Open library</Link></p>
    </form>
  </details>
}

export function MatchReview({story}: {story: BrandPulseStory}) {
  const [flags, setFlags] = useState(story.flags)
  const [error, setError] = useState('')
  if (story.status === 'stopped') return null
  return <details className="text-xs mt-2 text-gray-600">
    <summary className="cursor-pointer">Review business matches · {Object.keys(flags).length} flagged</summary>
    {Object.entries(teams).map(([key, name]) => {
      const matched = story.matches.includes(key)
      const issue = matched ? 'Wrong match' : 'Missed business'
      return <div key={key} className="flex items-center justify-between py-1">
        <span>{name} · {matched ? 'Matched' : 'Skipped'}</span>
        <button className="btn-ghost btn-sm" onClick={async () => {
          try {
            await api.put(root+'/'+key+'/stories/'+story.story_id, {issue:flags[key] ? 'Clear' : issue})
            setFlags(prev => {
              const next = {...prev}
              if (next[key]) delete next[key]
              else next[key] = issue
              return next
            })
            setError('')
          } catch (err) {setError(message(err))}
        }}>{flags[key] ? 'Undo flag · '+issue : 'Flag '+issue.toLowerCase()}</button>
      </div>
    })}
    {error && <p role="alert">{error}</p>}
  </details>
}
