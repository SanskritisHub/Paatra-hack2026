import { toast } from 'sonner'
import { ApiError } from './api-error'

const ERROR_TOAST_ID = 'paatra-error'

function requestIdLine(id: string | null) {
  if (!id) return null
  return (
    <span className="mt-1 block">
      <span lang="en">Request ID: </span>
      <span className="font-mono text-xs break-all select-all">{id}</span>
    </span>
  )
}

/** Plain Hindi + English error toast. Network / 5xx get a Retry action. */
export function notifyError(err: unknown, retry?: () => void) {
  const e = err instanceof ApiError ? err : new ApiError(String(err), 0, null)
  let title: string
  let body: string
  if (e.status === 0) {
    title = 'इंटरनेट से जुड़ नहीं पाए · Could not connect'
    body = 'आपका जवाब सुरक्षित है, दोबारा भेजें। · Your answer is kept; please try again.'
  } else if (e.isRetryable) {
    title = 'सर्वर में दिक्कत आई · Something went wrong on our side'
    body = 'आपका जवाब सुरक्षित है, दोबारा भेजें। · Your answer is kept; please try again.'
  } else if (e.status === 413) {
    title = 'रिकॉर्डिंग बहुत बड़ी है · Recording is too large'
    body = 'छोटा जवाब (30 सेकंड से कम) रिकॉर्ड करें। · Please record a shorter answer (under 30 s).'
  } else if (e.status === 415) {
    title = 'यह आवाज़ फ़ॉर्मैट नहीं चलता · Audio format not supported'
    body = 'कृपया बटन दबाकर या लिखकर जवाब दें। · Please answer with the buttons or by typing.'
  } else {
    title = 'यह जवाब भेजा नहीं जा सका · That answer could not be sent'
    body = e.detail ?? 'कृपया जवाब जाँचकर फिर भेजें। · Please check your answer and send again.'
  }

  toast.error(title, {
    id: ERROR_TOAST_ID,
    description: (
      <span>
        {body}
        {requestIdLine(e.requestId)}
      </span>
    ),
    action: retry && e.isRetryable ? { label: 'फिर कोशिश करें · Retry', onClick: retry } : undefined,
    duration: e.isRetryable ? 20_000 : 10_000,
  })
}

export function dismissError() {
  toast.dismiss(ERROR_TOAST_ID)
}
