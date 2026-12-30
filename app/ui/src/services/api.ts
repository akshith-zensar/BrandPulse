import axios from 'axios'

// In dev, Vite proxies /api -> VITE_API_URL. In production, the nginx container
// proxies /api -> BACKEND_URL. The app always calls the relative /api/v1 base.
const api = axios.create({
  baseURL: '/api/v1',
  timeout: 90_000, // LLM chains can take 30-60s under load
})

export interface SessionResponse {
  session_id: string
  current_step: string
  step_status: string
  messages: { role: string; agent?: string; content: string }[]
  collected: Record<string, unknown>
}

export interface WritingContext {
  guide: string
  guide_version?: number
  method: string
  model?: string
  passages: string
  examples: {draft_text: string; version: number; source: string}[]
  facts: {content: string; version: number; source: string; expires: string}[]
}

export interface BrandPulseDraft {
  writing?: WritingContext
  draft_id: string
  story_id: string
  story_title: string
  story_content: string
  source_url: string | null
  business_id: string
  business_name: string
  relevance_reason: string
  initial_text: string
  draft_text: string
  status: 'pending_review' | 'changes_requested' | 'approved' | 'rejected' | 'expired'
  use_by: string
  reviewer_note: string | null
  created_at: string
}

export interface BrandPulseStory {
  matches: string[]
  flags: Record<string, string>
  story_id: string
  title: string
  source_url: string | null
  status: 'processed' | 'stopped' | 'no_match' | 'processing'
  stop_reason: string | null
  created_at: string
  draft_count: number
}

export interface BrandPulseOverview {
  ai_configured: boolean
  news_search_configured: boolean
  businesses: { business_id: string; name: string; tone_guidance: string; topics: string[] }[]
  stats: {
    stories: number
    pending_review: number
    approved: number
    stopped: number
    expired: number
  }
  drafts: BrandPulseDraft[]
  stories: BrandPulseStory[]
}

export interface AddedStory {
  story_id: string
  title: string
  source_url: string | null
  status: BrandPulseStory['status']
  stop_reason: string | null
  duplicate: boolean
  drafts: BrandPulseDraft[]
}

export interface NewsArticle {
  title: string
  source_url: string
  publisher: string
  published_at: string
  summary: string
  best_match_score: number
  business_matches: NewsBusinessMatch[]
}

export interface NewsBusinessMatch {
  business_id: string
  business_name: string
  score: number
  matched: boolean
  reason: string
}

export interface NewsSearchResponse {
  source: string
  articles: NewsArticle[]
}

export const checkHealth = () => api.get<{ status: string }>('/health')

export const getBrandPulseOverview = () => api.get<BrandPulseOverview>('/brandpulse/overview')

export const addBrandPulseStory = (payload: { title: string; source_url: string; content: string }) =>
  api.post<AddedStory>('/brandpulse/stories', {
    title: payload.title || undefined,
    source_url: payload.source_url || undefined,
    content: payload.content,
  })

export const searchLatestNews = () => api.get<NewsSearchResponse>('/brandpulse/news/search')

export const generateDraftsFromNews = (article: Pick<NewsArticle, 'title' | 'source_url'>) =>
  api.post<AddedStory>('/brandpulse/news/generate', article)

export const reviewBrandPulseDraft = (
  draftId: string,
  payload: {
    action: 'edit' | 'approve' | 'request_changes' | 'reject'
    draft_text?: string
    note?: string
    reviewer?: string
  },
) => api.patch<BrandPulseDraft>(`/brandpulse/drafts/${draftId}/review`, payload)

export const startSession = (message: string, context?: Record<string, unknown>) =>
  api.post<SessionResponse>('/example/start', { message, context })

export const resumeSession = (session_id: string, message: string) =>
  api.post<SessionResponse>('/example/resume', { session_id, message })

export const getSession = (session_id: string) =>
  api.get<SessionResponse>(`/example/${session_id}`)

export default api
