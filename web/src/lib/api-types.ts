// Shared contract between the web app and the FastAPI backend (/api/v1/paatra/*).
// The Python mirror lives in fastapi/app/paatra/schemas.py. Change both together.

export type ConversationState = 'AWAIT_CONSENT' | 'PROFILING' | 'RESULTS' | 'DELETED'

export type Relation =
  | 'self' | 'husband' | 'wife' | 'son' | 'daughter' | 'father' | 'mother'
  | 'father_in_law' | 'mother_in_law' | 'daughter_in_law' | 'son_in_law'
  | 'grandson' | 'granddaughter' | 'brother' | 'sister' | 'other'

export type Sex = 'F' | 'M' | 'O'

export interface MemberInput {
  relation: Relation
  age: number // whole years, 0–120
  sex: Sex
}

export interface ChoiceOption {
  value: string
  label_hi: string
  label_en: string
}

/** What the UI should offer for the current question. */
export type InputSpec =
  | { kind: 'consent'; options: ChoiceOption[] }
  | { kind: 'buttons'; options: ChoiceOption[]; allow_voice: boolean; allow_text: boolean }
  /** "Who-all" question: pick one or more people, sent as comma-joined values ("m2,m5"); exclusive options stand alone. */
  | { kind: 'multi'; options: ChoiceOption[]; exclusive: ChoiceOption[]; allow_voice: boolean; allow_text: boolean }
  | { kind: 'number'; min: number; max: number; unit_hi: string; unit_en: string; allow_voice: boolean }
  | { kind: 'members'; relations: { value: Relation; label_hi: string; label_en: string; default_sex: Sex | null }[] }
  | { kind: 'none' }

/**
 * What a spoken answer would fill in for the current question (POST /api/v1/paatra/voice/preview).
 * Nothing is applied: the app fills the answer in, and the person corrects it or sends it as a normal turn.
 */
export interface VoiceProposal {
  kind: InputSpec['kind']
  /** consent / buttons: the option value; multi: "dont_know". */
  value?: string
  /** multi: the member ids picked. */
  values?: string[]
  /** members: the family as heard; sex is null when the person must pick it. */
  members?: { relation: Relation; age: number; sex: Sex | null }[]
}

export interface VoicePreview {
  /** What speech-to-text heard (shown to the person; never logged). Empty when the audio couldn't be read. */
  transcript: string
  understood: boolean
  proposal: VoiceProposal
  error?: string
  request_id: string
}

export interface ChatMessage {
  id: string
  role: 'bot' | 'user'
  text_hi: string
  text_en: string | null
  /** Relative URL to play this message aloud, e.g. /api/v1/paatra/audio/q-abc123. Null if no audio. */
  audio_url: string | null
  at: string // ISO 8601 with offset
}

export interface ResultMember {
  id: string
  relation: Relation
  relation_hi: string
  age: number
}

export type ResultStatus = 'eligible' | 'undecided' | 'not_eligible'

export interface ResultItem {
  scheme_id: string
  name_hi: string
  name_en: string
  level: 'central' | 'state'
  member: ResultMember | null // null = whole household
  status: ResultStatus
  rank: number | null // 1-based within the top list; null if not in top
  priority_score: number
  benefit_hi: string
  benefit_en: string
  annual_value_inr: number | null
  why_hi: string[] // plain-language reasons, from the rule trace
  documents_hi: string[]
  how_to_apply_hi: string
  actions_hi: string[] // e.g. "check your name on the PM-JAY list" for facts a family can't answer
  conflicts_hi: string[] // e.g. "only one of these pensions can be taken at a time"
  source_url: string
  source_title: string
  last_checked: string // YYYY-MM-DD
  verification: 'single_check_pending_second' | 'two_person_checked'
}

export interface UpcomingItem {
  scheme_id: string
  name_hi: string
  name_en: string
  member: ResultMember
  years: number
  condition_hi: string
}

export interface Results {
  top: ResultItem[] // 3–5 items, ranked for the whole family
  others: ResultItem[] // remaining eligible / undecided items
  upcoming: UpcomingItem[]
  not_eligible_count: number
  rules_version: string
  disclaimer_hi: string
  disclaimer_en: string
  summary_audio_url: string | null
}

export interface Progress {
  asked: number
  remaining_estimate: number
  max_questions: number
}

export interface DebugTurn {
  request_id: string
  at: string
  stage: string // e.g. "stt", "extract", "rules", "tts"
  vendor: string | null // "sarvam" | "groq" | "twilio" | null
  duration_ms: number
  cost_inr: number
}

export interface DebugInfo {
  planner: { fact: string | null; reason: string; candidates: { fact: string; score: number }[] } | null
  turns: DebugTurn[]
  session_cost_inr: number
}

export interface TurnResponse {
  state: ConversationState
  messages: ChatMessage[] // new messages since the request (user echo first, then bot)
  input: InputSpec
  progress: Progress
  results: Results | null
  request_id: string
  debug: DebugInfo
}

export type TurnRequest =
  | { kind: 'button'; value: string }
  | { kind: 'text'; text: string }
  | { kind: 'number'; value: number }
  | { kind: 'members'; members: MemberInput[] }

// Endpoints (all JSON unless noted; session is an httpOnly cookie set by the server):
//   POST   /api/v1/paatra/session          -> TurnResponse   (start or resume)
//   POST   /api/v1/paatra/turn             body TurnRequest -> TurnResponse
//   POST   /api/v1/paatra/voice            multipart field "audio" (webm/ogg/wav, <= 1 MB, <= 30 s) -> TurnResponse
//   GET    /api/v1/paatra/audio/{id}       -> audio/wav
//   DELETE /api/v1/paatra/session          -> { deleted: true }
// Every response carries the header X-Request-ID (also in TurnResponse.request_id).
