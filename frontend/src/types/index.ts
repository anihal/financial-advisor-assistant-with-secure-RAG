// ---------------------------------------------------------------------------
// Action types (mirrors backend Literal)
// ---------------------------------------------------------------------------
export type ActionType = 'query' | 'summarize' | 'email';

// ---------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------
export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  actionType?: ActionType;
  retrievedChunkIds?: string[];
  auditId?: string;
  timestamp: Date;
  isLoading?: boolean;
  isError?: boolean;
  /** Label of the agent step currently executing (e.g. "Retrieving financial documents"). */
  currentStep?: string;
}

export interface ChatRequest {
  query: string;
  action_type: ActionType;
  document_ids?: string[];
}

export interface ChatResponse {
  answer: string;
  action_type: string;
  retrieved_chunk_ids: string[];
  audit_id: string;
}

// ---------------------------------------------------------------------------
// Documents
// ---------------------------------------------------------------------------
export type DocumentStatus = 'pending' | 'processing' | 'ready' | 'error';

export interface DocumentOut {
  id: string;
  filename: string;
  status: DocumentStatus;
  file_hash: string;
}

export interface DocumentListOut {
  total: number;
  items: DocumentOut[];
}
