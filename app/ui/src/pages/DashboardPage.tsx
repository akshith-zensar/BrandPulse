import { FormEvent, useEffect, useMemo, useState } from 'react'
import axios from 'axios'
import { MatchReview, References, Reuse } from '../components/WritingTools'
import PosterStudio from '../components/PosterStudio'
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Clock3,
  FileText,
  Inbox,
  LoaderCircle,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  ThumbsDown,
} from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import {
  addBrandPulseStory,
  generateDraftsFromNews,
  getBrandPulseOverview,
  reviewBrandPulseDraft,
  searchLatestNews,
  type BrandPulseDraft,
  type BrandPulseOverview,
  type NewsArticle,
} from '../services/api'

type QueueFilter = 'open' | 'pending_review' | 'changes_requested' | 'completed'

const PAGE_DETAILS: Record<string, { title: string; description: string }> = {
  '/': {
    title: 'Overview',
    description: 'A quick summary of stories and drafts across your workspace.',
  },
  '/news': {
    title: 'Find recent news',
    description: 'Search current articles, compare their fit, and prepare a draft.',
  },
  '/stories/new': {
    title: 'Add a story',
    description: 'Paste an article to check its fit and prepare drafts.',
  },
  '/review': {
    title: 'Draft review',
    description: 'Review AI-prepared suggestions and record your decision.',
  },
  '/approved': {
    title: 'Approved drafts',
    description: 'Browse posts that have already been approved.',
  },
  '/stories': {
    title: 'Recent stories',
    description: 'See the latest articles and their processing results.',
  },
}

const EMPTY_OVERVIEW: BrandPulseOverview = {
  ai_configured: false,
  news_search_configured: false,
  businesses: [],
  stats: { stories: 0, pending_review: 0, approved: 0, stopped: 0, expired: 0 },
  drafts: [],
  stories: [],
}

function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    return typeof detail === 'string' ? detail : error.message
  }
  return error instanceof Error ? error.message : 'Something went wrong.'
}

function statusLabel(status: BrandPulseDraft['status']): string {
  return {
    pending_review: 'Waiting for review',
    changes_requested: 'Changes requested',
    approved: 'Approved',
    rejected: 'Rejected',
    expired: 'Expired',
  }[status]
}

function statusClass(status: BrandPulseDraft['status']): string {
  if (status === 'approved') return 'status-approved'
  if (status === 'rejected' || status === 'expired') return 'status-rejected'
  if (status === 'changes_requested') return 'status-active'
  return 'status-review'
}

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}

export default function DashboardPage() {
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const requestedPath = pathname.replace(/\/+$/, '') || '/'
  const activePath = PAGE_DETAILS[requestedPath] ? requestedPath : '/'
  const pageDetails = PAGE_DETAILS[activePath]
  const [overview, setOverview] = useState<BrandPulseOverview>(EMPTY_OVERVIEW)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [searchingNews, setSearchingNews] = useState(false)
  const [generatingArticle, setGeneratingArticle] = useState<string | null>(null)
  const [savingReview, setSavingReview] = useState(false)
  const [title, setTitle] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [content, setContent] = useState('')
  const [selectedDraftId, setSelectedDraftId] = useState<string | null>(null)
  const [draftText, setDraftText] = useState('')
  const [reviewNote, setReviewNote] = useState('')
  const [isEditing, setIsEditing] = useState(false)
  const [filter, setFilter] = useState<QueueFilter>('open')
  const [newsArticles, setNewsArticles] = useState<NewsArticle[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const refresh = async (keepSelection = true) => {
    const response = await getBrandPulseOverview()
    const next = response.data
    setOverview(next)
    if (!keepSelection || !next.drafts.some(draft => draft.draft_id === selectedDraftId)) {
      setSelectedDraftId(next.drafts.find(draft => draft.status === 'pending_review')?.draft_id ?? next.drafts[0]?.draft_id ?? null)
    }
    return next
  }

  useEffect(() => {
    getBrandPulseOverview()
      .then(response => {
        setOverview(response.data)
        const firstDraft = response.data.drafts.find(draft => draft.status === 'pending_review') ?? response.data.drafts[0]
        setSelectedDraftId(firstDraft?.draft_id ?? null)
      })
      .catch(cause => setError(`Could not load the workspace: ${errorMessage(cause)}`))
      .finally(() => setLoading(false))
  }, [])

  const selectedDraft = overview.drafts.find(draft => draft.draft_id === selectedDraftId) ?? null
  useEffect(() => {
    setDraftText(selectedDraft?.draft_text ?? '')
    setReviewNote(selectedDraft?.reviewer_note ?? '')
    setIsEditing(false)
  }, [selectedDraftId, selectedDraft?.draft_text, selectedDraft?.reviewer_note])

  const filteredDrafts = useMemo(() => overview.drafts.filter(draft => {
    if (filter === 'open') return ['pending_review', 'changes_requested'].includes(draft.status)
    if (filter === 'completed') return ['approved', 'rejected', 'expired'].includes(draft.status)
    return draft.status === filter
  }), [filter, overview.drafts])
  const approvedDrafts = useMemo(() => overview.drafts
    .filter(draft => draft.status === 'approved')
    .sort((left, right) => Date.parse(right.created_at) - Date.parse(left.created_at)),
  [overview.drafts])
  const selectedApprovedDraft = approvedDrafts.find(draft => draft.draft_id === selectedDraftId) ?? approvedDrafts[0] ?? null

  const submitStory = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (submitting) return
    setSubmitting(true)
    setError('')
    setNotice('')
    try {
      const response = await addBrandPulseStory({ title, source_url: sourceUrl, content })
      const result = response.data
      await refresh(false)
      setTitle('')
      setSourceUrl('')
      setContent('')
      if (result.drafts.length > 0) {
        setSelectedDraftId(result.drafts[0].draft_id)
        navigate('/review')
        setNotice(result.duplicate
          ? 'This story was already added. Showing its existing drafts.'
          : `AI created ${result.drafts.length} LinkedIn-style draft${result.drafts.length === 1 ? '' : 's'} for review.`)
      } else if (result.status === 'stopped') {
        setNotice(result.stop_reason ?? 'This story was stopped by the sensitive-story check.')
      } else {
        setNotice(result.duplicate
          ? 'This story was already added and did not produce drafts.'
          : 'No pilot business matched this story, so no drafts were created.')
      }
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSubmitting(false)
    }
  }

  const runNewsSearch = async () => {
    if (searchingNews) return
    setSearchingNews(true)
    setError('')
    setNotice('')
    try {
      const response = await searchLatestNews()
      setNewsArticles(response.data.articles)
      setNotice(response.data.articles.length
        ? `Found ${response.data.articles.length} recent news result${response.data.articles.length === 1 ? '' : 's'} from ${response.data.source}.`
        : 'No recent results found. Try again later or paste an article below.')
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSearchingNews(false)
    }
  }

  const generateFromNews = async (article: NewsArticle) => {
    if (generatingArticle) return
    setGeneratingArticle(article.source_url)
    setError('')
    setNotice('')
    try {
      const response = await generateDraftsFromNews(article)
      const result = response.data
      await refresh(false)
      if (result.drafts.length) {
        setSelectedDraftId(result.drafts[0].draft_id)
        navigate('/review')
        setNotice(result.duplicate
          ? 'This article has already been processed. Showing its existing drafts.'
          : `AI created ${result.drafts.length} LinkedIn-style draft${result.drafts.length === 1 ? '' : 's'} for review.`)
      } else if (result.status === 'stopped') {
        setNotice(result.stop_reason ?? 'This article was stopped by the sensitive-story check.')
      } else {
        setNotice('The article did not match the pilot businesses, so no drafts were created.')
      }
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setGeneratingArticle(null)
    }
  }

  const submitReview = async (action: 'edit' | 'approve' | 'request_changes' | 'reject') => {
    if (!selectedDraft || savingReview) return
    if (action === 'request_changes' && !reviewNote.trim()) {
      setError('Add a short note describing the changes you want.')
      return
    }
    setSavingReview(true)
    setError('')
    setNotice('')
    try {
      await reviewBrandPulseDraft(selectedDraft.draft_id, {
        action,
        draft_text: action === 'request_changes' || action === 'approve' || action === 'edit' ? draftText : undefined,
        note: reviewNote,
      })
      await refresh()
      setNotice({
        edit: 'Your edits have been saved.',
        approve: 'Draft approved. Continue with your team’s normal publishing process.',
        request_changes: 'Changes requested and recorded.',
        reject: 'Draft rejected and recorded.',
      }[action])
      if (action === 'approve' || action === 'reject') setFilter('open')
    } catch (cause) {
      setError(errorMessage(cause))
    } finally {
      setSavingReview(false)
    }
  }

  const statCards = [
    { label: 'Stories received', value: overview.stats.stories, icon: FileText, color: 'text-zen-600 bg-zen-50' },
    { label: 'Waiting for review', value: overview.stats.pending_review, icon: Clock3, color: 'text-amber-600 bg-amber-50' },
    { label: 'Approved drafts', value: overview.stats.approved, icon: CheckCircle2, color: 'text-emerald-600 bg-emerald-50' },
    { label: 'Stories stopped', value: overview.stats.stopped, icon: ShieldCheck, color: 'text-rose-600 bg-rose-50' },
  ]

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="page-header">
        <div>
          <h2 className="page-title text-2xl">{pageDetails.title}</h2>
          <p className="text-sm text-gray-500 mt-1">{pageDetails.description}</p>
        </div>
        <button className="btn-secondary btn-sm" onClick={() => refresh().catch(cause => setError(errorMessage(cause)))} disabled={loading}>
          <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
          Refresh
        </button>
      </div>

      {(error || notice) && (
        <div className={`rounded-xl border p-3 text-sm flex items-start gap-2 ${
          error ? 'border-rose-200 bg-rose-50 text-rose-700' : 'border-emerald-200 bg-emerald-50 text-emerald-800'
        }`}>
          {error ? <AlertTriangle size={17} className="mt-0.5 shrink-0" /> : <Check size={17} className="mt-0.5 shrink-0" />}
          <span>{error || notice}</span>
        </div>
      )}

      {!overview.ai_configured && ['/news', '/stories/new'].includes(activePath) && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          AI writing is not configured yet. Add your Groq API key as <code>GROQ_API_KEY</code> in <code>app/.env</code>, then restart the API.
        </div>
      )}
      {!overview.news_search_configured && activePath === '/news' && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          News search is not configured yet. Add <code>TAVILY_API_KEY</code> to <code>app/.env</code>, then restart the API.
        </div>
      )}

      <div className={['/review', '/approved'].includes(activePath) ? 'grid grid-cols-1 xl:grid-cols-12 gap-6 items-start' : 'max-w-5xl'}>
        <div className={['/review', '/approved'].includes(activePath) ? 'xl:col-span-5 space-y-5' : 'space-y-5'}>
          {activePath === '/' && (
          <>
          <section className="card p-5">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="font-semibold text-gray-900">Overview</h3>
                <p className="text-xs text-gray-500 mt-1">A quick look at the stories and drafts in your workspace.</p>
              </div>
              <span className="w-9 h-9 rounded-xl bg-zen-50 flex items-center justify-center text-zen-700"><FileText size={17} /></span>
            </div>
            <div className="grid grid-cols-2 gap-3">
              {statCards.map(({ label, value, icon: Icon, color }) => (
                <div className="rounded-xl border border-gray-100 p-3" key={label}>
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-xs leading-4 text-gray-500">{label}</span>
                    <span className={`w-7 h-7 rounded-lg grid place-items-center ${color}`}><Icon size={14} /></span>
                  </div>
                  <div className="mt-2 text-xl font-bold text-gray-900">{loading ? '—' : value}</div>
                </div>
              ))}
            </div>
          </section>
          <section className="card p-5">
            <h3 className="font-semibold text-gray-900">Start a task</h3>
            <p className="text-xs text-gray-500 mt-1">Choose where you want to go next.</p>
            <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-3">
              <button type="button" className="btn-secondary justify-center" onClick={() => navigate('/news')}>
                <Search size={15} />Find news
              </button>
              <button type="button" className="btn-secondary justify-center" onClick={() => navigate('/stories/new')}>
                <Plus size={15} />Add a story
              </button>
              <button type="button" className="btn-secondary justify-center" onClick={() => navigate('/review')}>
                <Inbox size={15} />Review drafts
              </button>
            </div>
          </section>
          </>
          )}

          {activePath === '/news' && (
          <section className="card p-5 space-y-4">
            <div className="flex items-start gap-3">
              <span className="w-9 h-9 rounded-xl bg-zen-50 flex items-center justify-center text-zen-700"><Search size={17} /></span>
              <div>
                <h3 className="font-semibold text-gray-900">Find recent news</h3>
                <p className="text-xs text-gray-500 mt-0.5">Search recent articles and ask AI to prepare a LinkedIn-style draft for a matching team.</p>
                <p className="text-[11px] text-gray-400 mt-1">Fit scores use topic matches in the headline and summary; the strongest matches appear first.</p>
              </div>
            </div>
            <button type="button" className="btn-primary w-full justify-center" onClick={runNewsSearch} disabled={searchingNews || !overview.news_search_configured}>
              {searchingNews ? <LoaderCircle size={16} className="animate-spin" /> : <Search size={16} />}
              {searchingNews ? 'Searching recent news…' : 'Search latest news'}
            </button>
            {newsArticles.length > 0 && (
              <div className="divide-y divide-gray-100">
                {newsArticles.map(article => (
                  <div key={article.source_url} className="py-3 first:pt-0 last:pb-0">
                    <div className="flex items-start justify-between gap-3">
                      <div className="text-sm font-medium text-gray-800">{article.title}</div>
                      <span className="shrink-0 rounded-full bg-zen-50 px-2 py-1 text-[11px] font-semibold text-zen-700">
                        Fit {article.best_match_score}/100
                      </span>
                    </div>
                    <div className="text-[11px] text-gray-400 mt-1">{article.publisher} · {article.published_at ? formatDate(article.published_at) : 'Publication time unavailable'}</div>
                    {article.summary && <p className="mt-2 text-xs leading-5 text-gray-600">{article.summary}</p>}
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {article.business_matches.map(match => (
                        <span
                          key={match.business_id}
                          title={match.reason}
                          className={`rounded-full px-2 py-1 text-[10px] font-medium ${
                            match.matched
                              ? 'bg-emerald-50 text-emerald-700'
                              : 'bg-gray-100 text-gray-500'
                          }`}
                        >
                          {match.business_name}: {match.score}/100{match.matched ? '' : ' · no match'}
                        </span>
                      ))}
                    </div>
                    <div className="flex items-center justify-between gap-3 mt-2">
                      <a className="text-xs text-zen-700 hover:text-zen-900 inline-flex items-center gap-1" href={article.source_url} target="_blank" rel="noreferrer">
                        Read article <ArrowUpRight size={13} />
                      </a>
                      <button
                        type="button"
                        className="btn-secondary btn-sm"
                        onClick={() => generateFromNews(article)}
                        disabled={!overview.ai_configured || generatingArticle !== null || !article.business_matches.some(match => match.matched)}
                      >
                        {generatingArticle === article.source_url && <LoaderCircle size={14} className="animate-spin" />}
                        {generatingArticle === article.source_url ? 'Preparing…' : 'Create AI draft'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>
          )}

          {activePath === '/stories/new' && (
          <section className="card p-5">
            <div className="flex items-start gap-3 mb-4">
              <span className="w-9 h-9 rounded-xl bg-gradient-zen flex items-center justify-center text-white"><Plus size={18} /></span>
              <div>
                <h3 className="font-semibold text-gray-900">Add a story</h3>
                <p className="text-xs text-gray-500 mt-0.5">Paste article text to create an AI-written LinkedIn-style draft.</p>
              </div>
            </div>
            <form onSubmit={submitStory} className="space-y-3">
              <div>
                <label htmlFor="story-title" className="block text-xs font-semibold text-gray-600 mb-1">Headline <span className="font-normal text-gray-400">optional</span></label>
                <input id="story-title" className="input" value={title} onChange={event => setTitle(event.target.value)} maxLength={500} placeholder="e.g. Monsoon expected to reach Kerala early" />
              </div>
              <div>
                <label htmlFor="story-url" className="block text-xs font-semibold text-gray-600 mb-1">Article link <span className="font-normal text-gray-400">optional</span></label>
                <input id="story-url" className="input" type="url" value={sourceUrl} onChange={event => setSourceUrl(event.target.value)} placeholder="https://news-site.example/story" />
              </div>
              <div>
                <label htmlFor="story-content" className="block text-xs font-semibold text-gray-600 mb-1">Article text</label>
                <textarea
                  id="story-content"
                  className="input min-h-32 resize-y"
                  required
                  minLength={40}
                  maxLength={50000}
                  value={content}
                  onChange={event => setContent(event.target.value)}
                  placeholder="Paste the article text here so AI can prepare a grounded draft. The article link alone is not enough."
                />
                <div className="mt-1 text-[11px] text-gray-400 flex justify-between">
                  <span>At least 40 characters. Full text is needed for the story checks.</span>
                  <span>{content.length.toLocaleString()}</span>
                </div>
              </div>
              <button className="btn-primary w-full justify-center" type="submit" disabled={submitting || content.trim().length < 40}>
                {submitting ? <LoaderCircle size={16} className="animate-spin" /> : <Plus size={16} />}
                {submitting ? 'Checking story…' : 'Check story and create drafts'}
              </button>
              <p className="text-[11px] text-gray-400 text-center">
                Drafts are suggestions for a person to review. BrandPulse does not publish them automatically.
              </p>
            </form>
          </section>
          )}

          {activePath === '/review' && (
          <section className="card overflow-hidden">
            <div className="p-5 border-b border-gray-100">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h3 className="font-semibold text-gray-900">Draft review queue</h3>
                  <p className="text-xs text-gray-500 mt-1">Open items appear first; completed decisions are available in the filter.</p>
                </div>
                <select className="input w-auto min-w-36" value={filter} onChange={event => setFilter(event.target.value as QueueFilter)}>
                  <option value="open">Needs attention</option>
                  <option value="pending_review">Waiting for review</option>
                  <option value="changes_requested">Changes requested</option>
                  <option value="completed">Completed</option>
                </select>
              </div>
            </div>

            {loading ? (
              <div className="p-8 text-center text-sm text-gray-400"><LoaderCircle className="animate-spin inline mr-2" size={16} />Loading drafts…</div>
            ) : filteredDrafts.length === 0 ? (
              <div className="p-8 text-center">
                <FileText size={28} className="mx-auto text-gray-300 mb-2" />
                <div className="text-sm font-medium text-gray-600">No drafts in this view</div>
                <div className="text-xs text-gray-400 mt-1">Add a story to see whether it matches the pilot businesses.</div>
              </div>
            ) : (
              <div className="divide-y divide-gray-100 max-h-[360px] overflow-y-auto">
                {filteredDrafts.map(draft => (
                  <button
                    type="button"
                    key={draft.draft_id}
                    onClick={() => setSelectedDraftId(draft.draft_id)}
                    className={`w-full px-5 py-3 text-left transition-colors ${
                      selectedDraftId === draft.draft_id ? 'bg-zen-50/70' : 'hover:bg-gray-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-gray-800">{draft.business_name}</span>
                          <span className={statusClass(draft.status)}>{statusLabel(draft.status)}</span>
                        </div>
                        <div className="text-xs text-gray-500 mt-1 truncate">{draft.story_title}</div>
                      </div>
                      <ArrowUpRight size={16} className="text-gray-300 shrink-0" />
                    </div>
                  </button>
                ))}
              </div>
            )}
          </section>
          )}

          {activePath === '/approved' && (
          <section className="card overflow-hidden">
            <div className="p-5 border-b border-gray-100 flex items-center justify-between gap-3">
              <div>
                <h3 className="font-semibold text-gray-900">Approved drafts</h3>
                <p className="text-xs text-gray-500 mt-1">Select a post to read the full approved version.</p>
              </div>
              <span className="rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">
                {approvedDrafts.length}
              </span>
            </div>
            {loading ? (
              <div className="p-8 text-center text-sm text-gray-400"><LoaderCircle className="animate-spin inline mr-2" size={16} />Loading approved drafts…</div>
            ) : approvedDrafts.length === 0 ? (
              <div className="p-8 text-center text-sm text-gray-400">Approved drafts will appear here.</div>
            ) : (
              <div className="divide-y divide-gray-100 max-h-[560px] overflow-y-auto">
                {approvedDrafts.map(draft => (
                  <button
                    type="button"
                    key={draft.draft_id}
                    onClick={() => setSelectedDraftId(draft.draft_id)}
                    aria-pressed={selectedApprovedDraft?.draft_id === draft.draft_id}
                    className={`w-full px-5 py-4 text-left transition-colors ${
                      selectedApprovedDraft?.draft_id === draft.draft_id ? 'bg-zen-50/70' : 'hover:bg-gray-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-semibold text-gray-800">{draft.business_name}</span>
                          <span className="status-approved">Approved</span>
                        </div>
                        <div className="text-xs text-gray-500 mt-1 line-clamp-2">{draft.story_title}</div>
                      </div>
                      <ArrowUpRight size={16} className="text-gray-300 shrink-0" />
                    </div>
                  </button>
                ))}
              </div>
            )}
          </section>
          )}

          {activePath === '/stories' && (
          <section className="card p-5">
            <div className="flex items-center justify-between mb-3">
              <h3 className="font-semibold text-gray-900">Recent stories</h3>
              <span className="text-xs text-gray-400">Latest</span>
            </div>
            {overview.stories.length === 0 ? (
              <div className="text-sm text-gray-400 py-5 text-center">Stories you add will appear here.</div>
            ) : (
              <div className="divide-y divide-gray-100">
                {overview.stories.map(story => (
                  <div key={story.story_id} className="py-3 first:pt-1 last:pb-0">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="text-sm font-medium text-gray-800 line-clamp-2">{story.title}</div>
                        <div className="text-[11px] text-gray-400 mt-1">{formatDate(story.created_at)} · {story.draft_count} draft{story.draft_count === 1 ? '' : 's'}</div>
                        {story.stop_reason && <div className="text-xs text-rose-600 mt-1">{story.stop_reason}</div>}
                      </div>
                      <span className={`shrink-0 ${story.status === 'stopped' ? 'status-rejected' : story.status === 'processed' ? 'status-complete' : 'status-pending'}`}>
                        {story.status === 'no_match' ? 'No match' : story.status}
                      </span>
                    </div>
                    <MatchReview story={story} />
                  </div>
                ))}
              </div>
            )}
          </section>
          )}
        </div>

        {activePath === '/review' && (
        <div className="xl:col-span-7 space-y-5">
          {selectedDraft ? (
            <section className="card p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wide text-zen-700">{selectedDraft.business_name}</span>
                    <span className={statusClass(selectedDraft.status)}>{statusLabel(selectedDraft.status)}</span>
                  </div>
                  <h3 className="text-lg font-bold text-gray-900 mt-1">{selectedDraft.story_title}</h3>
                  <p className="text-xs text-gray-500 mt-1">{selectedDraft.relevance_reason}</p>
                </div>
                <div className="text-right text-[11px] text-gray-400">
                  <div>Use by</div>
                  <div className="font-semibold text-gray-600">{formatDate(selectedDraft.use_by)}</div>
                </div>
              </div>

              <References data={selectedDraft.writing} />
              {selectedDraft.source_url && (
                <a className="inline-flex items-center gap-1 text-xs text-zen-700 hover:text-zen-900" href={selectedDraft.source_url} target="_blank" rel="noreferrer">
                  Open original story <ArrowUpRight size={13} />
                </a>
              )}

              <details className="rounded-xl border border-gray-100 bg-gray-50/70 p-3">
                <summary className="cursor-pointer text-xs font-semibold text-gray-600">View pasted article text</summary>
                <p className="mt-3 whitespace-pre-wrap text-xs leading-relaxed text-gray-600">{selectedDraft.story_content}</p>
              </details>

              <div>
                <div className="flex items-center justify-between mb-2">
                  <label htmlFor="draft-text" className="section-title mb-0">Draft copy</label>
                  {!isEditing && ['pending_review', 'changes_requested'].includes(selectedDraft.status) && (
                    <button className="btn-ghost btn-sm" onClick={() => setIsEditing(true)}>Edit draft</button>
                  )}
                </div>
                <textarea
                  id="draft-text"
                  className="input min-h-36 resize-y leading-relaxed"
                  value={draftText}
                  readOnly={!isEditing}
                  onChange={event => setDraftText(event.target.value)}
                />
              </div>

              <div className="rounded-xl border border-amber-100 bg-amber-50/70 p-3 text-xs text-amber-800 flex gap-2">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                <span>AI-prepared suggestion. Check facts and claims against the source before using it. BrandPulse does not publish this draft.</span>
              </div>

              {['pending_review', 'changes_requested'].includes(selectedDraft.status) ? (
                <>
                  <div>
                    <label htmlFor="review-note" className="block text-xs font-semibold text-gray-600 mb-1">
                      Reviewer note <span className="font-normal text-gray-400">required only when requesting changes</span>
                    </label>
                    <textarea id="review-note" className="input min-h-16 resize-y" value={reviewNote} onChange={event => setReviewNote(event.target.value)} placeholder="Add guidance for the marketing team…" />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {isEditing && <button type="button" className="btn-secondary" disabled={savingReview} onClick={() => submitReview('edit')}>Save edits</button>}
                    <button type="button" className="btn-success" disabled={savingReview} onClick={() => submitReview('approve')}><Check size={15} />Approve</button>
                    <button type="button" className="btn-secondary" disabled={savingReview} onClick={() => submitReview('request_changes')}>Request changes</button>
                    <button type="button" className="btn-danger" disabled={savingReview} onClick={() => submitReview('reject')}><ThumbsDown size={15} />Reject</button>
                  </div>
                </>
              ) : (
                <div className="text-xs text-gray-500 border-t border-gray-100 pt-3">
                  This draft is no longer waiting for a decision. Approved content must still go through your team's normal publishing process.
                  {selectedDraft.reviewer_note && <p className="mt-2"><strong>Reviewer note:</strong> {selectedDraft.reviewer_note}</p>}
                </div>
              )}
            </section>
          ) : (
            <section className="card p-10 text-center">
              <FileText size={30} className="mx-auto text-gray-300 mb-3" />
              <h3 className="text-sm font-semibold text-gray-700">Select a draft</h3>
              <p className="text-xs text-gray-400 mt-1">Choose a draft from the queue on the left.</p>
            </section>
          )}
        </div>
        )}
        {activePath === '/approved' && (
        <div className="xl:col-span-7 space-y-5">
          {selectedApprovedDraft ? (
            <section className="card p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-bold uppercase tracking-wide text-zen-700">{selectedApprovedDraft.business_name}</span>
                    <span className="status-approved">Approved</span>
                  </div>
                  <h3 className="text-lg font-bold text-gray-900 mt-1">{selectedApprovedDraft.story_title}</h3>
                  <p className="text-xs text-gray-500 mt-1">{selectedApprovedDraft.relevance_reason}</p>
                </div>
                <div className="text-right text-[11px] text-gray-400">
                  <div>Draft created</div>
                  <div className="font-semibold text-gray-600">{formatDate(selectedApprovedDraft.created_at)}</div>
                </div>
              </div>

              {selectedApprovedDraft.source_url && (
                <a className="inline-flex items-center gap-1 text-xs text-zen-700 hover:text-zen-900" href={selectedApprovedDraft.source_url} target="_blank" rel="noreferrer">
                  Open original story <ArrowUpRight size={13} />
                </a>
              )}

              <div>
                <h4 className="section-title">Approved post</h4>
                <div className="rounded-xl border border-gray-200 bg-white p-5 text-sm leading-7 text-gray-800 whitespace-pre-wrap break-words">
                  {selectedApprovedDraft.draft_text}
                </div>
              </div>

              <References data={selectedApprovedDraft.writing} />
              <Reuse key={selectedApprovedDraft.draft_id} draft={selectedApprovedDraft} />
              <PosterStudio key={selectedApprovedDraft.draft_id} draft={selectedApprovedDraft} />
              {selectedApprovedDraft.reviewer_note && (
                <div className="rounded-xl border border-gray-100 bg-gray-50 p-3 text-xs text-gray-600">
                  <strong>Reviewer note:</strong> {selectedApprovedDraft.reviewer_note}
                </div>
              )}
            </section>
          ) : (
            <section className="card p-10 text-center">
              <FileText size={30} className="mx-auto text-gray-300 mb-3" />
              <h3 className="text-sm font-semibold text-gray-700">Select an approved draft</h3>
              <p className="text-xs text-gray-400 mt-1">Choose a post from the list to read the full approved version.</p>
            </section>
          )}
        </div>
        )}
      </div>
    </div>
  )
}
