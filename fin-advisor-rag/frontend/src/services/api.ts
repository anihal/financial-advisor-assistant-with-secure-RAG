import axios, { AxiosError } from 'axios';
import type {
  ChatRequest,
  ChatResponse,
  DocumentListOut,
  DocumentOut,
} from '../types';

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
  sendMessage: (data: ChatRequest) =>
    apiClient.post<ChatResponse>('/chat', data),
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
