/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** "true" = use the in-browser mock API (src/lib/mock-api.ts) instead of the backend. */
  readonly VITE_MOCK?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
