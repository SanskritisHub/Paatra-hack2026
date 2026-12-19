// In-browser mock of the Paatra backend, used when VITE_MOCK=true.
// Journey: consent -> 3 button questions -> members -> 1 number question -> results.
// The scheme content is DEMO DATA for development and screenshots only, not the live rules engine.
// Type "error" in any text box to simulate a 503 and test the error toast + retry.

import type {
  ChatMessage,
  CheckedDocument,
  ChoiceOption,
  DebugInfo,
  DocIssue,
  DocState,
  DocumentCheck,
  DocumentsState,
  DebugTurn,
  InputSpec,
  MemberInput,
  Relation,
  Results,
  Sex,
  TurnRequest,
  TurnResponse,
} from './api-types'
import type { PaatraApi } from './api'
import { ApiError } from './api-error'

// ---------------------------------------------------------------- audio (a soft chime as a stand-in for TTS)

let toneUrl: string | null = null
function getToneUrl(): string {
  if (toneUrl) return toneUrl
  const rate = 16000
  const seconds = 1.4
  const n = Math.floor(rate * seconds)
  const buf = new ArrayBuffer(44 + n * 2)
  const v = new DataView(buf)
  const str = (o: number, s: string) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)))
  str(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); str(8, 'WAVE'); str(12, 'fmt ')
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true)
  str(36, 'data'); v.setUint32(40, n * 2, true)
  const half = seconds / 2
  for (let i = 0; i < n; i++) {
    const t = i / rate
    const f = t < half ? 523.25 : 659.25
    const env = Math.min(1, (t % half) * 40) * Math.exp(-4 * (t % half))
    v.setInt16(44 + i * 2, Math.sin(2 * Math.PI * f * t) * 0.22 * env * 32767, true)
  }
  toneUrl = URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }))
  return toneUrl
}

// ---------------------------------------------------------------- helpers

const rid = () => `req_${Math.random().toString(16).slice(2, 14).padEnd(12, '0')}`
const mid = () => `m_${Math.random().toString(36).slice(2, 10)}`
const now = () => new Date().toISOString()
const wait = (ms: number) => new Promise((r) => setTimeout(r, ms))
const jitter = (base: number) => Math.round(base * (0.8 + Math.random() * 0.4))

function bot(text_hi: string, text_en: string): ChatMessage {
  return { id: mid(), role: 'bot', text_hi, text_en, audio_url: getToneUrl(), at: now() }
}
function user(text_hi: string, text_en: string | null = null): ChatMessage {
  return { id: mid(), role: 'user', text_hi, text_en, audio_url: null, at: now() }
}

/** Illustrative unit costs for the debug panel (mock only). */
const COST = {
  ttsPerChar: 0.0015, // Sarvam TTS, ~₹15 per 10k characters
  sttPerSecond: 30 / 3600, // Sarvam STT, ~₹30 per hour
  llmPerCall: 0.0021, // Groq, small extraction prompt
}

// ---------------------------------------------------------------- script

const YES_NO: ChoiceOption[] = [
  { value: 'yes', label_hi: 'हाँ', label_en: 'Yes' },
  { value: 'no', label_hi: 'नहीं', label_en: 'No' },
  { value: 'unsure', label_hi: 'पता नहीं', label_en: 'Not sure' },
]

interface Step {
  fact: string
  reason: string
  candidates: { fact: string; score: number }[]
  hi: string
  en: string
  input: InputSpec
}

const RELATIONS: { value: Relation; label_hi: string; label_en: string; default_sex: Sex | null }[] = [
  { value: 'self', label_hi: 'स्वयं', label_en: 'Self', default_sex: null },
  { value: 'husband', label_hi: 'पति', label_en: 'Husband', default_sex: 'M' },
  { value: 'wife', label_hi: 'पत्नी', label_en: 'Wife', default_sex: 'F' },
  { value: 'son', label_hi: 'बेटा', label_en: 'Son', default_sex: 'M' },
  { value: 'daughter', label_hi: 'बेटी', label_en: 'Daughter', default_sex: 'F' },
  { value: 'father', label_hi: 'पिता', label_en: 'Father', default_sex: 'M' },
  { value: 'mother', label_hi: 'माँ', label_en: 'Mother', default_sex: 'F' },
  { value: 'father_in_law', label_hi: 'ससुर', label_en: 'Father-in-law', default_sex: 'M' },
  { value: 'mother_in_law', label_hi: 'सास', label_en: 'Mother-in-law', default_sex: 'F' },
  { value: 'daughter_in_law', label_hi: 'बहू', label_en: 'Daughter-in-law', default_sex: 'F' },
  { value: 'son_in_law', label_hi: 'दामाद', label_en: 'Son-in-law', default_sex: 'M' },
  { value: 'grandson', label_hi: 'पोता / नाती', label_en: 'Grandson', default_sex: 'M' },
  { value: 'granddaughter', label_hi: 'पोती / नातिन', label_en: 'Granddaughter', default_sex: 'F' },
  { value: 'brother', label_hi: 'भाई', label_en: 'Brother', default_sex: 'M' },
  { value: 'sister', label_hi: 'बहन', label_en: 'Sister', default_sex: 'F' },
  { value: 'other', label_hi: 'अन्य', label_en: 'Other', default_sex: null },
]

const STEPS: Step[] = [
  {
    fact: 'area_type',
    reason: 'Splits rural vs urban income limits for pensions and PMAY-G; asked first because it gates 4 schemes.',
    candidates: [
      { fact: 'area_type', score: 0.91 },
      { fact: 'ration_card_type', score: 0.84 },
      { fact: 'income_tax_payer', score: 0.62 },
    ],
    hi: 'आपका परिवार कहाँ रहता है?',
    en: 'Where does your family live?',
    input: {
      kind: 'buttons',
      allow_voice: true,
      allow_text: true,
      options: [
        { value: 'rural', label_hi: 'गाँव', label_en: 'Village' },
        { value: 'urban', label_hi: 'शहर या कस्बा', label_en: 'Town or city' },
      ],
    },
  },
  {
    fact: 'ration_card_type',
    reason: 'Ration card type is strong evidence for food and health schemes; resolves 3 undecided rules.',
    candidates: [
      { fact: 'ration_card_type', score: 0.88 },
      { fact: 'income_tax_payer', score: 0.64 },
      { fact: 'annual_income', score: 0.58 },
    ],
    hi: 'आपके परिवार के पास कौन-सा राशन कार्ड है?',
    en: 'Which ration card does your family have?',
    input: {
      kind: 'buttons',
      allow_voice: true,
      allow_text: true,
      options: [
        { value: 'aay', label_hi: 'अंत्योदय कार्ड', label_en: 'Antyodaya (AAY) card' },
        { value: 'phh', label_hi: 'पात्र गृहस्थी कार्ड', label_en: 'Priority household card' },
        { value: 'none', label_hi: 'कोई कार्ड नहीं', label_en: 'No card' },
        { value: 'unsure', label_hi: 'पता नहीं', label_en: 'Not sure' },
      ],
    },
  },
  {
    fact: 'income_tax_payer',
    reason: 'An income-tax payer in the family excludes several schemes at once; cheap yes/no question.',
    candidates: [
      { fact: 'income_tax_payer', score: 0.71 },
      { fact: 'household_members', score: 0.69 },
      { fact: 'annual_income', score: 0.55 },
    ],
    hi: 'क्या परिवार में कोई इनकम टैक्स भरता है या सरकारी नौकरी में है?',
    en: 'Does anyone in the family pay income tax or have a government job?',
    input: { kind: 'buttons', allow_voice: true, allow_text: true, options: YES_NO },
  },
  {
    fact: 'household_members',
    reason: 'Ages and relations decide pensions, girl-child and LPG schemes per person.',
    candidates: [
      { fact: 'household_members', score: 0.95 },
      { fact: 'annual_income', score: 0.6 },
    ],
    hi: 'अब परिवार के सदस्य जोड़ें: हर व्यक्ति का रिश्ता, उम्र और लिंग।',
    en: "Now add your family members: each person's relation, age and sex.",
    input: { kind: 'members', relations: RELATIONS },
  },
  {
    fact: 'annual_income',
    reason: 'Last open threshold: pension income limit (rural ₹46,080 / urban ₹56,460) and girl-child scheme (₹3 lakh).',
    candidates: [{ fact: 'annual_income', score: 0.82 }],
    hi: 'पूरे परिवार की सालाना आमदनी लगभग कितनी है? (सभी कमाई जोड़कर)',
    en: "Roughly what is the whole family's yearly income? (all earnings combined)",
    input: { kind: 'number', min: 0, max: 1000000, unit_hi: 'रुपये प्रति वर्ष', unit_en: '₹ per year', allow_voice: true },
  },
]

const CONSENT: Extract<InputSpec, { kind: 'consent' }> = {
  kind: 'consent',
  options: [
    { value: 'yes', label_hi: 'हाँ, आगे बढ़ें', label_en: 'Yes, continue' },
    { value: 'no', label_hi: 'नहीं, अभी नहीं', label_en: 'No, not now' },
  ],
}

const SSPY = { url: 'https://sspy-up.gov.in/', title: 'समाज कल्याण विभाग, उ.प्र. — SSPY पोर्टल' }
const ONE_PENSION = 'एक व्यक्ति को एक समय में एक ही पेंशन मिलती है (वृद्धावस्था या निराश्रित महिला पेंशन)।'

const RESULTS: Results = {
  top: [
    {
      scheme_id: 'up_old_age_pension',
      name_hi: 'वृद्धावस्था पेंशन योजना',
      name_en: 'UP Old Age Pension',
      level: 'state',
      member: { id: 'p2', relation: 'mother', relation_hi: 'माँ', age: 67 },
      status: 'eligible',
      rank: 1,
      priority_score: 0.92,
      benefit_hi: '₹1,000 हर महीने, सीधे बैंक खाते में',
      benefit_en: '₹1,000 per month, paid directly into the bank account',
      annual_value_inr: 12000,
      why_hi: ['उम्र 60 साल से ज़्यादा है (67 साल)', 'गाँव में सालाना आमदनी ₹46,080 की सीमा के अंदर है', 'परिवार में कोई इनकम टैक्स नहीं भरता'],
      documents_hi: ['आधार कार्ड', 'उम्र का प्रमाण (आधार / परिवार रजिस्टर)', 'आय प्रमाण पत्र', 'बैंक पासबुक', 'पासपोर्ट साइज़ फ़ोटो'],
      how_to_apply_hi: 'sspy-up.gov.in पर ऑनलाइन, या नज़दीकी जन सेवा केंद्र (CSC) से आवेदन करें।',
      actions_hi: [],
      conflicts_hi: [ONE_PENSION],
      source_url: SSPY.url,
      source_title: SSPY.title,
      last_checked: '2026-12-18',
      verification: 'two_person_checked',
    },
    {
      scheme_id: 'pm_jay',
      name_hi: 'आयुष्मान भारत (PM-JAY)',
      name_en: 'Ayushman Bharat PM-JAY',
      level: 'central',
      member: null,
      status: 'undecided',
      rank: 2,
      priority_score: 0.81,
      benefit_hi: 'हर साल प्रति परिवार ₹5 लाख तक का मुफ़्त इलाज, सूचीबद्ध अस्पतालों में',
      benefit_en: 'Cashless treatment up to ₹5 lakh per family per year at empanelled hospitals',
      annual_value_inr: null,
      why_hi: ['आपकी बताई जानकारी योजना की शर्तों से मिलती है', 'पक्का पता सरकारी लाभार्थी सूची से ही चलेगा'],
      documents_hi: ['आधार कार्ड', 'राशन कार्ड'],
      how_to_apply_hi: 'नाम सूची में हो तो CSC या किसी सूचीबद्ध अस्पताल में आयुष्मान कार्ड बनवाएँ।',
      actions_hi: ['beneficiary.nha.gov.in पर या नज़दीकी CSC पर परिवार का नाम सूची में जाँचें।'],
      conflicts_hi: [],
      source_url: 'https://pmjay.gov.in/',
      source_title: 'आयुष्मान भारत PM-JAY — राष्ट्रीय स्वास्थ्य प्राधिकरण',
      last_checked: '2026-12-18',
      verification: 'single_check_pending_second',
    },
    {
      scheme_id: 'pmuy',
      name_hi: 'प्रधानमंत्री उज्ज्वला योजना',
      name_en: 'PM Ujjwala Yojana (LPG)',
      level: 'central',
      member: { id: 'p1', relation: 'self', relation_hi: 'स्वयं', age: 38 },
      status: 'eligible',
      rank: 3,
      priority_score: 0.74,
      benefit_hi: 'महिला के नाम पर बिना जमा राशि का LPG कनेक्शन, पहली रिफ़िल और चूल्हा मुफ़्त',
      benefit_en: 'Deposit-free LPG connection in the woman’s name, with first refill and stove free',
      annual_value_inr: null,
      why_hi: ['आवेदक 18 साल से ज़्यादा उम्र की महिला हैं', 'परिवार के पास अंत्योदय कार्ड है'],
      documents_hi: ['आधार कार्ड', 'राशन कार्ड', 'बैंक पासबुक'],
      how_to_apply_hi: 'pmuy.gov.in पर या नज़दीकी LPG वितरक के पास आवेदन करें।',
      actions_hi: [],
      conflicts_hi: ['घर में पहले से किसी के नाम LPG कनेक्शन हो तो यह नहीं मिलेगा।'],
      source_url: 'https://pmuy.gov.in/',
      source_title: 'प्रधानमंत्री उज्ज्वला योजना — पेट्रोलियम मंत्रालय',
      last_checked: '2026-12-17',
      verification: 'two_person_checked',
    },
    {
      scheme_id: 'up_kanya_sumangala',
      name_hi: 'मुख्यमंत्री कन्या सुमंगला योजना',
      name_en: 'UP Kanya Sumangala Yojana',
      level: 'state',
      member: { id: 'p3', relation: 'daughter', relation_hi: 'बेटी', age: 8 },
      status: 'eligible',
      rank: 4,
      priority_score: 0.69,
      benefit_hi: 'बेटी की पढ़ाई के अलग-अलग पड़ावों पर कुल ₹25,000, 6 किस्तों में',
      benefit_en: '₹25,000 in total, paid in 6 instalments at different stages of the girl’s education',
      annual_value_inr: null,
      why_hi: ['परिवार में बेटी है (8 साल)', 'परिवार की सालाना आमदनी ₹3 लाख से कम है'],
      documents_hi: ['बेटी का जन्म प्रमाण पत्र', 'आधार कार्ड', 'आय प्रमाण पत्र', 'स्कूल में दाख़िले का प्रमाण', 'बैंक पासबुक'],
      how_to_apply_hi: 'mksy.up.gov.in पर ऑनलाइन आवेदन करें।',
      actions_hi: [],
      conflicts_hi: [],
      source_url: 'https://mksy.up.gov.in/',
      source_title: 'मुख्यमंत्री कन्या सुमंगला योजना — महिला कल्याण विभाग, उ.प्र.',
      last_checked: '2026-12-16',
      verification: 'single_check_pending_second',
    },
  ],
  others: [
    {
      scheme_id: 'pmgkay',
      name_hi: 'मुफ़्त राशन (PMGKAY)',
      name_en: 'Free food grain (PMGKAY)',
      level: 'central',
      member: null,
      status: 'eligible',
      rank: null,
      priority_score: 0.55,
      benefit_hi: 'राशन कार्ड पर हर महीने मुफ़्त अनाज',
      benefit_en: 'Free food grain every month on the ration card',
      annual_value_inr: null,
      why_hi: ['परिवार के पास अंत्योदय राशन कार्ड है'],
      documents_hi: ['राशन कार्ड', 'आधार कार्ड'],
      how_to_apply_hi: 'अपनी उचित दर की दुकान (कोटेदार) से राशन लें।',
      actions_hi: [],
      conflicts_hi: [],
      source_url: 'https://nfsa.gov.in/',
      source_title: 'राष्ट्रीय खाद्य सुरक्षा पोर्टल',
      last_checked: '2026-12-15',
      verification: 'two_person_checked',
    },
    {
      scheme_id: 'pmay_g',
      name_hi: 'प्रधानमंत्री आवास योजना – ग्रामीण',
      name_en: 'PM Awas Yojana – Gramin',
      level: 'central',
      member: null,
      status: 'undecided',
      rank: null,
      priority_score: 0.48,
      benefit_hi: 'पक्का घर बनाने के लिए ₹1.20 लाख (मैदानी क्षेत्र)',
      benefit_en: '₹1.20 lakh to build a pucca house (plain areas)',
      annual_value_inr: null,
      why_hi: ['परिवार गाँव में रहता है', 'पक्का घर होने की जानकारी नहीं मिली'],
      documents_hi: ['आधार कार्ड', 'बैंक पासबुक', 'जॉब कार्ड (मनरेगा)'],
      how_to_apply_hi: 'ग्राम पंचायत / ब्लॉक कार्यालय से संपर्क करें।',
      actions_hi: ['ग्राम पंचायत में आवास सूची में परिवार का नाम जाँचें।'],
      conflicts_hi: [],
      source_url: 'https://pmayg.nic.in/',
      source_title: 'प्रधानमंत्री आवास योजना – ग्रामीण',
      last_checked: '2026-12-15',
      verification: 'single_check_pending_second',
    },
  ],
  upcoming: [
    {
      scheme_id: 'up_old_age_pension',
      name_hi: 'वृद्धावस्था पेंशन योजना',
      name_en: 'UP Old Age Pension',
      member: { id: 'p4', relation: 'father', relation_hi: 'पिता', age: 57 },
      years: 3,
      condition_hi: '60 साल की उम्र पूरी होने पर, अगर आमदनी सीमा के अंदर रहे',
    },
  ],
  not_eligible_count: 3,
  rules_version: 'mock-2026.12',
  disclaimer_hi:
    'डेमो डेटा। यह जानकारी सिर्फ़ मार्गदर्शन के लिए है; अंतिम फ़ैसला सरकारी विभाग करेगा। आवेदन से पहले आधिकारिक वेबसाइट पर शर्तें ज़रूर जाँचें।',
  disclaimer_en:
    'Demo data. This is guidance only; the final decision rests with the government department. Please check the conditions on the official website before applying.',
  summary_audio_url: null,
}

// ---------------------------------------------------------------- state

interface MockState {
  stage: 'consent' | number | 'results' | 'deleted'
  turns: DebugTurn[]
  docNotice?: boolean
  docs?: CheckedDocument[]
  uploads?: number
}

let state: MockState = { stage: 'consent', turns: [] }

// ---------------------------------------------------------------- document check (canned: each upload shows the next case)

const DOC_MEMBERS = [
  { id: 'm1', label_hi: 'आप (34 वर्ष)', label_en: 'you (34)' },
  { id: 'm2', label_hi: 'पति (38 वर्ष)', label_en: 'your husband (38)' },
  { id: 'm3', label_hi: 'सास (67 वर्ष)', label_en: 'your mother-in-law (67)' },
]

const DOC_CASES: Omit<CheckedDocument, 'id' | 'member_id' | 'member_hi' | 'member_en' | 'at' | 'state'>[] = [
  { doc_type: 'aadhaar', doc_hi: 'आधार कार्ड', doc_en: 'Aadhaar card', name_hi: 'कमला देवी', name_en: 'Kamla Devi', birth: '10-05-1992', sex: 'F', aadhaar_last4: '4821' },
  { doc_type: 'bank_passbook', doc_hi: 'बैंक पासबुक', doc_en: 'bank passbook', name_hi: null, name_en: 'Kamala Devi', birth: null, sex: null, aadhaar_last4: null },
  { doc_type: 'pan', doc_hi: 'पैन कार्ड', doc_en: 'PAN card', name_hi: null, name_en: 'SUNITA SHARMA', birth: '10-05-1993', sex: null, aadhaar_last4: null },
]

function mockIssues(docs: CheckedDocument[]): DocIssue[] {
  const by = (t: string) => docs.find((d) => d.doc_type === t)
  const aadhaar = by('aadhaar')
  const out: DocIssue[] = []
  const pan = by('pan')
  if (aadhaar && pan) {
    out.push({
      code: 'name_mismatch', severity: 'problem', member_id: pan.member_id, doc_ids: [aadhaar.id, pan.id], action: null,
      text_hi: `${pan.member_hi}: आधार कार्ड पर नाम “Kamla Devi” है, पर पैन कार्ड पर “SUNITA SHARMA”। ये अलग नाम लगते हैं — क्या दोनों दस्तावेज़ इन्हीं के हैं?`,
      text_en: `${pan.member_en}: the Aadhaar says “Kamla Devi” but the PAN says “SUNITA SHARMA”. These look like different names.`,
    })
  }
  const passbook = by('bank_passbook')
  if (aadhaar && passbook) {
    out.push({
      code: 'name_differs', severity: 'warning', member_id: passbook.member_id, doc_ids: [aadhaar.id, passbook.id], action: null,
      text_hi: `${passbook.member_hi}: आधार कार्ड पर “Kamla Devi”, बैंक पासबुक पर “Kamala Devi” — नाम की स्पेलिंग अलग है। बैंक पासबुक में नाम आधार जैसा अपनी बैंक शाखा में ठीक करवाएँ।`,
      text_en: `${passbook.member_en}: the Aadhaar says “Kamla Devi”, the passbook “Kamala Devi” — the spelling is different. Get the passbook corrected at your bank branch.`,
    })
  }
  if (aadhaar?.member_id === 'm3') {
    out.push({
      code: 'age_mismatch', severity: 'warning', member_id: 'm3', doc_ids: [aadhaar.id],
      action: { kind: 'use_doc_age', member_id: 'm3', age: 34 },
      text_hi: 'सास (67 वर्ष): आपने उम्र 67 वर्ष बताई थी, पर आधार कार्ड के अनुसार 34 वर्ष है।',
      text_en: 'Your mother-in-law: you told us 67, but by the Aadhaar the age is 34.',
    })
  }
  return out
}

function mockDocuments(): DocumentsState {
  const docs = state.docs ?? []
  const issues = mockIssues(docs)
  const stateOf = (id: string): DocState =>
    issues.some((i) => i.severity === 'problem' && i.doc_ids.includes(id))
      ? 'problem'
      : issues.some((i) => i.severity === 'warning' && i.doc_ids.includes(id))
        ? 'warning'
        : 'ok'
  const has = (t: string) => docs.some((d) => d.doc_type === t)
  return {
    notice_accepted: Boolean(state.docNotice),
    members: DOC_MEMBERS,
    checked: docs.map((d) => ({ ...d, state: stateOf(d.id) })),
    issues,
    missing: [
      ...(has('aadhaar') ? [] : [{ member_id: 'm3', who_hi: 'सास (67 वर्ष)', who_en: 'your mother-in-law (67)', doc_hi: 'आधार कार्ड', doc_en: 'Aadhaar card', types: ['aadhaar' as const], schemes_hi: ['वृद्धावस्था पेंशन योजना (उ.प्र.)'] }]),
      { member_id: null, who_hi: 'परिवार में किसी का', who_en: 'anyone in the family', doc_hi: 'आय प्रमाण पत्र', doc_en: 'income certificate', types: ['income_certificate'], schemes_hi: ['वृद्धावस्था पेंशन योजना (उ.प्र.)'] },
    ],
    not_genuine_hi: 'हम यह नहीं जाँच सकते कि दस्तावेज़ असली है या नहीं — हम सिर्फ़ छपी जानकारी मिलाते हैं।',
    not_genuine_en: "We can't tell whether a document is genuine — we only compare what is printed on it.",
  }
}

function mockUpload(memberId: string): DocumentCheck {
  const n = state.uploads ?? 0
  state.uploads = n + 1
  if (n % 4 === 3) {
    return {
      status: 'retake', doc: null, issues: [],
      text_hi: 'फ़ोटो ठीक से नहीं पढ़ी जा सकी (फ़ोटो धुंधली है)। दस्तावेज़ को समतल जगह पर रखें और दिन की रोशनी में सीधी फ़ोटो लें।',
      text_en: 'The photo could not be read properly (the photo is blurred). Put the document flat and take the photo in daylight.',
    }
  }
  const m = DOC_MEMBERS.find((x) => x.id === memberId) ?? DOC_MEMBERS[0]
  const doc: CheckedDocument = { ...DOC_CASES[n % 4], id: `d${n}`, member_id: m.id, member_hi: m.label_hi, member_en: m.label_en, at: now(), state: 'ok' }
  state.docs = [...(state.docs ?? []).filter((d) => !(d.member_id === m.id && d.doc_type === doc.doc_type)), doc]
  const docs = mockDocuments()
  const mine = docs.issues.filter((i) => i.doc_ids.includes(doc.id))
  const shown = docs.checked.find((d) => d.id === doc.id) ?? doc
  return {
    status: 'checked', doc: shown, issues: mine,
    text_hi: mine.length ? `${m.label_hi} का ${doc.doc_hi} जाँचा — ${mine.length} बात ठीक करनी है।` : `${m.label_hi} का ${doc.doc_hi} जाँचा — कोई गड़बड़ी नहीं मिली।`,
    text_en: mine.length ? `Checked ${m.label_en}'s ${doc.doc_en} — ${mine.length} to fix.` : `Checked ${m.label_en}'s ${doc.doc_en} — nothing wrong found.`,
  }
}

function currentInput(): InputSpec {
  if (state.stage === 'consent') return CONSENT
  if (state.stage === 'results' || state.stage === 'deleted') return { kind: 'none' }
  return STEPS[state.stage].input
}

function progress() {
  const total = STEPS.length
  if (state.stage === 'consent') return { asked: 0, remaining_estimate: total, max_questions: 8 }
  if (state.stage === 'results' || state.stage === 'deleted') return { asked: total, remaining_estimate: 0, max_questions: 8 }
  return { asked: state.stage, remaining_estimate: total - state.stage, max_questions: 8 }
}

function debug(): DebugInfo {
  const step = typeof state.stage === 'number' ? STEPS[state.stage] : null
  return {
    planner: step
      ? { fact: step.fact, reason: step.reason, candidates: step.candidates }
      : state.stage === 'results'
        ? { fact: null, reason: 'All rules decided or blocked on facts a family cannot answer; showing results.', candidates: [] }
        : null,
    turns: [...state.turns],
    session_cost_inr: Number(state.turns.reduce((s, t) => s + t.cost_inr, 0).toFixed(4)),
  }
}

function log(requestId: string, stage: string, vendor: string | null, ms: number, cost: number) {
  state.turns.push({ request_id: requestId, at: now(), stage, vendor, duration_ms: ms, cost_inr: Number(cost.toFixed(4)) })
}

function respond(requestId: string, messages: ChatMessage[], results: Results | null = null): TurnResponse {
  for (const m of messages) {
    if (m.role === 'bot') log(requestId, 'tts', 'sarvam', jitter(420), m.text_hi.length * COST.ttsPerChar)
  }
  return {
    state:
      state.stage === 'consent' ? 'AWAIT_CONSENT' : state.stage === 'results' ? 'RESULTS' : state.stage === 'deleted' ? 'DELETED' : 'PROFILING',
    messages,
    input: currentInput(),
    progress: progress(),
    results,
    documents: state.stage === 'results' ? mockDocuments() : null,
    request_id: requestId,
    debug: debug(),
  }
}

function resultsNow(): Results {
  return { ...RESULTS, summary_audio_url: getToneUrl() }
}

function askCurrent(): ChatMessage[] {
  if (typeof state.stage !== 'number') return []
  const s = STEPS[state.stage]
  return [bot(s.hi, s.en)]
}

function advance(requestId: string, echo: ChatMessage): TurnResponse {
  log(requestId, 'rules', null, jitter(6), 0)
  if (typeof state.stage === 'number' && state.stage < STEPS.length - 1) {
    state.stage += 1
    log(requestId, 'plan', null, jitter(3), 0)
    return respond(requestId, [echo, ...askCurrent()])
  }
  state.stage = 'results'
  const msg = bot(
    'आपके जवाबों के आधार पर ये योजनाएँ आपके परिवार के काम आ सकती हैं। नीचे देखें।',
    'Based on your answers, these schemes may help your family. See below.',
  )
  const results: Results = { ...RESULTS, summary_audio_url: getToneUrl() }
  const res = respond(requestId, [echo, msg], results)
  log(requestId, 'tts_summary', 'sarvam', jitter(900), 260 * COST.ttsPerChar)
  return { ...res, debug: debug() }
}

function relLabel(r: Relation) {
  return RELATIONS.find((x) => x.value === r) ?? { label_hi: r, label_en: r }
}
const SEX_HI: Record<Sex, string> = { F: 'महिला', M: 'पुरुष', O: 'अन्य' }

function membersEcho(members: MemberInput[]): ChatMessage {
  const hi = members.map((m) => `${relLabel(m.relation).label_hi} (${m.age}, ${SEX_HI[m.sex]})`).join(', ')
  const en = members.map((m) => `${relLabel(m.relation).label_en} (${m.age}, ${m.sex})`).join(', ')
  return user(`${members.length} सदस्य: ${hi}`, `${members.length} members: ${en}`)
}

function matchOption(text: string, options: ChoiceOption[]): ChoiceOption | undefined {
  const t = text.trim().toLowerCase()
  if (!t) return undefined
  return options.find(
    (o) =>
      o.value.toLowerCase() === t ||
      o.label_hi.toLowerCase().includes(t) ||
      t.includes(o.label_hi.toLowerCase()) ||
      o.label_en.toLowerCase().includes(t) ||
      t.includes(o.label_en.toLowerCase()),
  )
}

function handle(req: TurnRequest, requestId: string): TurnResponse {
  if (req.kind === 'text' && /^(error|त्रुटि)$/i.test(req.text.trim())) {
    throw new ApiError('HTTP 503', 503, requestId, 'Simulated server error (mock)')
  }

  if (state.stage === 'consent') {
    const value = req.kind === 'button' ? req.value : req.kind === 'text' ? (matchOption(req.text, CONSENT.options)?.value ?? '') : ''
    const opt = CONSENT.options.find((o) => o.value === value)
    if (value === 'yes' && opt) {
      log(requestId, 'consent', null, jitter(4), 0)
      state.stage = 0
      return respond(requestId, [
        user(opt.label_hi, opt.label_en),
        bot('धन्यवाद! चलिए शुरू करते हैं।', "Thank you! Let's begin."),
        ...askCurrent(),
      ])
    }
    return respond(requestId, [
      user(opt?.label_hi ?? 'नहीं', opt?.label_en ?? 'No'),
      bot(
        'कोई बात नहीं। जब आप तैयार हों, "हाँ" दबाएँ। आपकी कोई जानकारी सेव नहीं की गई है।',
        'No problem. Tap "Yes" when you are ready. Nothing about you has been saved.',
      ),
    ])
  }

  if (typeof state.stage !== 'number') {
    return respond(requestId, [bot('नतीजे ऊपर दिखाए गए हैं।', 'Your results are shown above.')])
  }

  const input = STEPS[state.stage].input
  switch (req.kind) {
    case 'button': {
      if (input.kind !== 'buttons') break
      const opt = input.options.find((o) => o.value === req.value)
      if (!opt) break
      return advance(requestId, user(opt.label_hi, opt.label_en))
    }
    case 'text': {
      if (input.kind !== 'buttons') break
      log(requestId, 'extract', 'groq', jitter(280), COST.llmPerCall)
      const opt = matchOption(req.text, input.options)
      if (!opt) {
        return respond(requestId, [
          user(req.text),
          bot('माफ़ कीजिए, मैं समझ नहीं पाया। कृपया नीचे से कोई विकल्प चुनें।', "Sorry, I didn't catch that. Please pick an option below."),
          ...askCurrent(),
        ])
      }
      return advance(requestId, user(req.text, `understood as: ${opt.label_en}`))
    }
    case 'number': {
      if (input.kind !== 'number') break
      return advance(requestId, user(`₹${req.value.toLocaleString('en-IN')} ${input.unit_hi}`, `₹${req.value.toLocaleString('en-IN')} ${input.unit_en}`))
    }
    case 'members': {
      if (input.kind !== 'members') break
      return advance(requestId, membersEcho(req.members))
    }
  }
  throw new ApiError('HTTP 422', 422, requestId, 'Answer does not match the current question (mock)')
}

export const mockApi: PaatraApi = {
  async startSession() {
    await wait(jitter(450))
    const requestId = rid()
    if (state.stage === 'deleted') state = { stage: 'consent', turns: [] }
    if (state.stage !== 'consent') {
      // resume: replay the current question
      return respond(requestId, askCurrent(), state.stage === 'results' ? { ...RESULTS, summary_audio_url: getToneUrl() } : null)
    }
    return respond(requestId, [
      bot(
        'नमस्ते! मैं पात्र हूँ। कुछ आसान सवालों से मैं बताऊँगा कि आपके परिवार को कौन-सी सरकारी योजनाएँ मिल सकती हैं।',
        "Hello! I'm Paatra. With a few simple questions I'll show which government schemes your family may be eligible for.",
      ),
      bot(
        'शुरू करने से पहले: आपके जवाब सिर्फ़ इसी जाँच के लिए इस्तेमाल होंगे। आप कभी भी "मेरा डेटा मिटाएँ" दबाकर सब मिटा सकते हैं। क्या हम आगे बढ़ें?',
        'Before we start: your answers are used only for this check. You can erase everything any time with "Delete my data". Shall we continue?',
      ),
    ])
  },

  async sendTurn(req) {
    await wait(jitter(req.kind === 'text' ? 900 : 650))
    return handle(req, rid())
  },

  async sendVoice(audio) {
    await wait(jitter(1400))
    const requestId = rid()
    const seconds = Math.max(1, Math.round(audio.size / 4000)) // ~32 kbps
    log(requestId, 'stt', 'sarvam', jitter(650), seconds * COST.sttPerSecond)
    const input = currentInput()
    let req: TurnRequest
    if (input.kind === 'consent') req = { kind: 'button', value: 'yes' }
    else if (input.kind === 'buttons') req = { kind: 'button', value: input.options[0].value }
    else if (input.kind === 'number') req = { kind: 'number', value: 36000 }
    else throw new ApiError('HTTP 422', 422, requestId, 'Voice is not available for this question (mock)')
    if (input.kind === 'buttons') log(requestId, 'extract', 'groq', jitter(280), COST.llmPerCall)
    return handle(req, requestId)
  },

  async previewVoice(audio) {
    await wait(jitter(900))
    const requestId = rid()
    const seconds = Math.max(1, Math.round(audio.size / 4000))
    log(requestId, 'stt', 'sarvam', jitter(650), seconds * COST.sttPerSecond)
    const input = currentInput()
    if (input.kind === 'consent' || input.kind === 'buttons') {
      const o = input.options[0]
      return { transcript: `${o.label_hi} (नमूना आवाज़)`, understood: true, proposal: { kind: input.kind, value: o.value }, request_id: requestId }
    }
    return { transcript: 'नमूना आवाज़ · sample voice', understood: false, proposal: { kind: input.kind }, request_id: requestId }
  },

  async deleteSession() {
    await wait(jitter(400))
    state = { stage: 'deleted', turns: [] }
    return { deleted: true }
  },

  async acceptDocNotice() {
    await wait(jitter(300))
    state.docNotice = true
    return respond(rid(), [], resultsNow())
  },

  async uploadDocument(_image, _filename, memberId) {
    await wait(jitter(1600))
    const requestId = rid()
    if (!state.docNotice) throw new ApiError('HTTP 409', 409, requestId, 'Please read the note about photos first.')
    log(requestId, 'doc_read', 'groq', jitter(1300), 0.15)
    const check = mockUpload(memberId)
    return { ...respond(requestId, [], resultsNow()), document_check: check }
  },

  async deleteDocument(id) {
    await wait(jitter(300))
    state.docs = (state.docs ?? []).filter((d) => d.id !== id)
    return respond(rid(), [], resultsNow())
  },

  async useDocumentAge() {
    await wait(jitter(700))
    const requestId = rid()
    return respond(requestId, [bot('ठीक है — उम्र दस्तावेज़ के अनुसार बदल दी। (नमूना)', 'Okay — age changed to the document’s. (mock)')], resultsNow())
  },
}
