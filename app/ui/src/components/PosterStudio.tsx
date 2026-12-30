import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { Download, ImagePlus, LoaderCircle } from 'lucide-react'
import api, { type BrandPulseDraft } from '../services/api'

function openingLine(draft: BrandPulseDraft) {
  const line = draft.draft_text.trim().split(/[\n.!?](?:\s|$)/)[0].trim()
  if (line && line.length <= 90) return line
  const title = draft.story_title.trim()
  return title.length <= 90 ? title : title.slice(0, 90).replace(/\s+\S*$/, '')
}

export default function PosterStudio({ draft }: { draft: BrandPulseDraft }) {
  const storageKey = 'poster-job-' + draft.draft_id
  const active = useRef<AbortController | null>(null)
  const [queue, setQueue] = useState('')
  const [pending, setPending] = useState(() => sessionStorage.getItem(storageKey))
  const [open, setOpen] = useState(false)
  const [headline, setHeadline] = useState(() => openingLine(draft))
  const [preview, setPreview] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [mode, setMode] = useState<'sdxl' | 'template'>('sdxl')

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])

  useEffect(() => () => active.current?.abort(), [])

  function pause() {
    active.current?.abort()
    setBusy(false)
    setQueue('')
  }

  async function generate() {
    const controller = new AbortController()
    active.current = controller
    const signal = controller.signal
    let job = mode === 'sdxl' ? pending : null
    setBusy(true)
    setError('')
    try {
      while (!signal.aborted) {
        const result = await api.post<Blob>(`/brandpulse/drafts/${draft.draft_id}/poster`, {
          headline: headline.trim(), background: mode, job_id: job,
        }, { responseType: 'blob', signal })
        if (signal.aborted) return
        if (result.status !== 202) {
          if (mode === 'sdxl') {
            sessionStorage.removeItem(storageKey)
            setPending(null)
          }
          setPreview(URL.createObjectURL(result.data))
          return
        }
        const status = JSON.parse(await result.data.text())
        if (signal.aborted) return
        job = status.job_id
        sessionStorage.setItem(storageKey, status.job_id)
        setPending(status.job_id)
        const minutes = Math.ceil(status.wait_seconds / 60)
        setQueue(minutes > 0 ? `AI Horde estimates about ${minutes} min. You can pause and check later in this tab.` : 'Waiting for an SDXL worker…')
        await new Promise(resolve => setTimeout(resolve, minutes > 3 ? 20000 : 5000))
      }
    } catch (err) {
      if (signal.aborted) return
      let message = 'Could not generate the poster. Please try again.'
      if (axios.isAxiosError(err) && err.response?.data instanceof Blob) {
        const data = await err.response.data.text()
        try {
          const detail = JSON.parse(data).detail
          if (typeof detail === 'string') message = detail
          if (mode === 'sdxl' && err.response.status === 502) {
            setPending(null)
            sessionStorage.removeItem(storageKey)
          }
        } catch { /* Keep the default message for proxy errors. */ }
      }
      setError(message)
    } finally {
      if (!signal.aborted) pause()
    }
  }

  if (!open) return <button type="button" className="btn-primary" onClick={() => setOpen(true)}>
    <ImagePlus size={16} /> Create poster
  </button>

  return (
    <section className="space-y-4 border-t border-gray-200 pt-4">
      <div className="flex justify-between items-center">
        <h4 className="section-title">LinkedIn poster</h4>
        <span className="text-xs text-gray-500">1080 × 1080 PNG</span>
      </div>
      <label className="block text-sm font-medium text-gray-700">
        Poster headline
        <input className="input mt-1" value={headline} maxLength={90} disabled={busy}
          onChange={e => { setHeadline(e.target.value); setPreview(''); setError('') }} />
        <span className="text-xs font-normal text-gray-500">{headline.length}/90 · Your approved post stays unchanged.</span>
      </label>
      <label className="block text-sm font-medium text-gray-700">
        Background
        <select className="input mt-1" value={mode} disabled={busy}
          onChange={e => { setMode(e.target.value === 'sdxl' ? 'sdxl' : 'template'); setPreview(''); setError('') }}>
          <option value="sdxl">AI photo · SDXL via AI Horde</option>
          <option value="template">Local graphic · No external services</option>
        </select>
      </label>
      <p className="text-xs text-gray-600">
        {mode === 'sdxl'
          ? 'Groq uses the approved post to select a scene when configured. AI Horde receives only a generic scene description. Queue times vary and can exceed 30 minutes.'
          : 'Pillow creates a graphic using your business colours on the BrandPulse server.'}
      </p>
      <button type="button" className="btn-primary" onClick={generate} disabled={busy || !headline.trim()}>
        {busy ? <LoaderCircle size={16} className="animate-spin" /> : <ImagePlus size={16} />}
        {busy ? 'Creating poster…' : pending && mode === 'sdxl' ? 'Check queued poster' : preview ? 'Regenerate poster' : 'Generate poster'}
      </button>
      {busy && queue && <div role="status" className="text-xs text-gray-600">
        {queue}
        <button type="button" onClick={pause} className="btn-ghost">Pause checking</button>
      </div>}
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
      {preview && (
        <div className="space-y-3">
          <img src={preview} alt={draft.business_name + ' poster preview: ' + headline} className="w-full max-w-md rounded-xl" />
          <p className="text-xs text-gray-600">Check the image, headline and branding before sharing. Draft approval covers the text only.</p>
          <a href={preview} download={draft.business_id + '-poster.png'} className="btn-secondary">
            <Download size={16} /> Download PNG
          </a>
        </div>
      )}
    </section>
  )
}
