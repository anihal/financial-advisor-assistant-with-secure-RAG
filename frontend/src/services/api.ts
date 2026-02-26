import axios, { AxiosError } from 'axios';
import type {
  ChatRequest,
  ChatResponse,
  DocumentListOut,
  DocumentOut,
} from '../types';

// ---------------------------------------------------------------------------
// SSE event shapes emitted by the backend /chat endpoint
// ---------------------------------------------------------------------------
export interface StepEvent  { type: 'step';  step: string; label: string }
export interface TokenEvent { type: 'token'; content: string }
export interface DoneEvent  { type: 'done';  audit_id: string; action_type: string; retrieved_chunk_ids: string[] }
export interface ErrorEvent { type: 'error'; detail: string }
export type ChatStreamEvent = StepEvent | TokenEvent | DoneEvent | ErrorEvent;

export interface StreamCallbacks {
  onStep:  (step: string, label: string) => void;
  onToken: (content: string) => void;
  onDone:  (result: DoneEvent) => void;
  onError: (detail: string) => void;
}

// ---------------------------------------------------------------------------
// Axios instance
// ---------------------------------------------------------------------------
// In dev, Vite proxies `/api` → `http://localhost:8000` (vite.config.ts).
// In production (Docker), set VITE_API_URL=http://backend:8000/api/v1.
const BASE_URL =
  (import.meta.env.VITE_API_URL as string | undefined) ?? '/api/v1';

export const apiClient = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 120_000, // 2 min — LLM calls can be slow on Ollama
});

// ---------------------------------------------------------------------------
// Global response interceptor — normalise error messages
// ---------------------------------------------------------------------------
apiClient.interceptors.response.use(
  (res) => res,
  (err: AxiosError<{ detail?: string }>) => {
    const detail =
      err.response?.data?.detail ?? err.message ?? 'Unknown error';
    return Promise.reject(new Error(String(detail)));
  },
);

// ---------------------------------------------------------------------------
// Chat API
// ---------------------------------------------------------------------------
export const chatApi = {
  /** Legacy non-streaming call kept for reference / tests. */
  sendMessage: (data: ChatRequest) =>
    apiClient.post<ChatResponse>('/chat', data),

  /**
   * Open an SSE connection to POST /chat and dispatch events to `callbacks`.
   * Uses the native Fetch API + ReadableStream because EventSource only
   * supports GET requests.
   *
   * Returns an AbortController so the caller can cancel the stream early.
   */
  streamMessage: (data: ChatRequest, callbacks: StreamCallbacks): AbortController => {
    const controller = new AbortController();

    (async () => {
      let response: Response;
      try {
        response = await fetch(`${BASE_URL}/chat`, {
          method:  'POST',
          headers: { 'Content-Type': 'application/json' },
          body:    JSON.stringify(data),
          signal:  controller.signal,
        });
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          callbacks.onError((err as Error).message ?? 'Network error');
        }
        return;
      }

      if (!response.ok || !response.body) {
        callbacks.onError(`HTTP ${response.status}: ${response.statusText}`);
        return;
      }

      const reader  = response.body.getReader();
      const decoder = new TextDecoder();
      let   buffer  = '';

      // eslint-disable-next-line no-constant-condition
      while (true) {
        let done: boolean;
        let value: Uint8Array | undefined;
        try {
          ({ done, value } = await reader.read());
        } catch {
          break; // Stream aborted or closed
        }
        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        // SSE frames are separated by double newline.
        const frames = buffer.split('\n\n');
        buffer = frames.pop() ?? '';   // Keep the incomplete trailing chunk

        for (const frame of frames) {
          const line = frame.trim();
          if (!line.startsWith('data: ')) continue;
          const jsonStr = line.slice(6).trim();
          if (!jsonStr) continue;

          let event: ChatStreamEvent;
          try {
            event = JSON.parse(jsonStr) as ChatStreamEvent;
          } catch {
            console.error('[SSE] Failed to parse event:', jsonStr);
            continue;
          }

          switch (event.type) {
            case 'step':  callbacks.onStep(event.step, event.label);  break;
            case 'token': callbacks.onToken(event.content);           break;
            case 'done':  callbacks.onDone(event);                    break;
            case 'error': callbacks.onError(event.detail);            break;
          }
        }
      }
    })();

    return controller;
  },
};

// ---------------------------------------------------------------------------
// Documents API
// ---------------------------------------------------------------------------
export const documentsApi = {
  list: () => apiClient.get<DocumentListOut>('/documents'),

  upload: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return apiClient.post<DocumentOut>('/documents/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
  },

  remove: (id: string) => apiClient.delete<{ deleted: boolean; id: string }>(`/documents/${id}`),
};
