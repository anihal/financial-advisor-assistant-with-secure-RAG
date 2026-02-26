import {
  type FormEvent,
  type KeyboardEvent,
  useEffect,
  useRef,
  useState,
} from 'react';
import { ArrowUp, RotateCcw } from 'lucide-react';
import { chatApi } from '../../services/api';
import useStore from '../../store/useStore';
import type { ActionType } from '../../types';
import MessageBubble from './MessageBubble';

// ---------------------------------------------------------------------------
// Action-type pills
// ---------------------------------------------------------------------------
const ACTION_TYPES: { value: ActionType; label: string }[] = [
  { value: 'query',     label: 'Q&A'      },
  { value: 'summarize', label: 'Summarize' },
  { value: 'email',     label: 'Email'     },
];

const PLACEHOLDERS: Record<ActionType, string> = {
  query:     'Ask a question about your financial documents…',
  summarize: 'What would you like summarized?',
  email:     'Describe the email you want to draft for your client…',
};

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function Chat() {
  const {
    messages,
    activeActionType,
    selectedDocumentIds,
    addMessage,
    updateMessage,
    clearMessages,
    setActiveActionType,
  } = useStore();

  const [query, setQuery] = useState('');
  const [isSending, setIsSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Accumulates streamed tokens so we pass a full string to updateMessage
  // (the store patch replaces `content`, not appends to it).
  const streamedContentRef = useRef('');

  // Auto-scroll on new messages.
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  // Auto-resize textarea.
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`;
  }, [query]);

  const handleSubmit = async (e?: FormEvent) => {
    e?.preventDefault();
    const trimmed = query.trim();
    if (!trimmed || isSending) return;

    const userId    = crypto.randomUUID();
    const loadingId = crypto.randomUUID();

    addMessage({ id: userId,    role: 'user',      content: trimmed, timestamp: new Date() });
    addMessage({ id: loadingId, role: 'assistant',  content: '',      timestamp: new Date(), isLoading: true });

    setQuery('');
    setIsSending(true);
    streamedContentRef.current = '';

    const controller = chatApi.streamMessage(
      {
        query:        trimmed,
        action_type:  activeActionType,
        document_ids: selectedDocumentIds.length > 0 ? selectedDocumentIds : undefined,
      },
      {
        // ── Node starts: show step label inside the loading bubble ────────
        onStep: (_step, label) => {
          updateMessage(loadingId, { currentStep: label, isLoading: true });
        },

        // ── LLM tokens: replace step indicator with live text ─────────────
        onToken: (content) => {
          streamedContentRef.current += content;
          updateMessage(loadingId, {
            content:     streamedContentRef.current,
            isLoading:   false,
            currentStep: undefined,
          });
        },

        // ── Stream finished: attach metadata from the done event ──────────
        onDone: (result) => {
          updateMessage(loadingId, {
            actionType:        result.action_type as ActionType,
            retrievedChunkIds: result.retrieved_chunk_ids,
            auditId:           result.audit_id,
            isLoading:         false,
            currentStep:       undefined,
          });
          setIsSending(false);
          textareaRef.current?.focus();
        },

        // ── Backend or network error ───────────────────────────────────────
        onError: (detail) => {
          updateMessage(loadingId, {
            content:     detail || 'An unexpected error occurred. Please try again.',
            isLoading:   false,
            isError:     true,
            currentStep: undefined,
          });
          setIsSending(false);
          textareaRef.current?.focus();
        },
      },
    );

    // Clean up the stream if the component unmounts mid-flight.
    return () => controller.abort();
  };

  // Submit on Enter, newline on Shift+Enter.
  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSubmit();
    }
  };

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="flex flex-col h-full">
      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <header className="flex-shrink-0 flex items-center justify-between px-6 py-3 border-b border-navy-700 bg-navy-900">
        <div>
          <h1 className="text-sm font-semibold text-slate-100 tracking-wide">
            Financial Advisor
          </h1>
          <p className="text-2xs text-slate-500 mt-0.5">
            Responses grounded in your indexed documents
          </p>
        </div>

        {selectedDocumentIds.length > 0 && (
          <div className="flex items-center gap-1.5 text-2xs text-accent border border-accent-muted rounded-sm px-2 py-1">
            <span className="status-dot bg-accent" />
            {selectedDocumentIds.length} doc
            {selectedDocumentIds.length !== 1 ? 's' : ''} scoped
          </div>
        )}

        <button
          onClick={clearMessages}
          className="text-slate-600 hover:text-slate-300 transition-colors ml-4"
          title="Clear conversation"
          aria-label="Clear conversation"
        >
          <RotateCcw size={14} />
        </button>
      </header>

      {/* ── Message list ───────────────────────────────────────────────────── */}
      <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full text-center gap-3">
            <div className="w-12 h-12 bg-navy-800 border border-navy-700 rounded-sm flex items-center justify-center">
              <span className="text-lg font-bold text-slate-500">FA</span>
            </div>
            <p className="text-sm text-slate-500 max-w-xs leading-relaxed">
              Ask questions about your financial documents, request summaries, or
              draft client communications.
            </p>
          </div>
        )}

        {messages.map((msg) => (
          <MessageBubble key={msg.id} message={msg} />
        ))}

        <div ref={bottomRef} />
      </div>

      {/* ── Input area ─────────────────────────────────────────────────────── */}
      <div className="flex-shrink-0 border-t border-navy-700 bg-navy-900 px-4 py-3">
        {/* Action-type selector */}
        <div className="flex items-center gap-1.5 mb-2.5">
          <span className="label-caps mr-1">Mode</span>
          {ACTION_TYPES.map(({ value, label }) => (
            <button
              key={value}
              onClick={() => setActiveActionType(value)}
              className={`
                text-2xs font-medium px-2.5 py-1 rounded-sm border transition-colors
                ${activeActionType === value
                  ? 'bg-accent border-accent text-white'
                  : 'bg-transparent border-navy-600 text-slate-500 hover:border-navy-500 hover:text-slate-300'}
              `}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Textarea + send */}
        <form onSubmit={handleSubmit} className="flex items-end gap-2">
          <textarea
            ref={textareaRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={PLACEHOLDERS[activeActionType]}
            disabled={isSending}
            rows={1}
            className="
              flex-1 resize-none bg-navy-800 border border-navy-600
              text-sm text-slate-100 placeholder-slate-600
              rounded-sm px-3.5 py-2.5 leading-relaxed
              focus:border-accent-muted transition-colors
              disabled:opacity-50 disabled:cursor-not-allowed
            "
          />
          <button
            type="submit"
            disabled={!query.trim() || isSending}
            aria-label="Send message"
            className="
              flex-shrink-0 w-9 h-9 rounded-sm flex items-center justify-center
              bg-accent hover:bg-accent-hover
              disabled:opacity-30 disabled:cursor-not-allowed
              transition-colors
            "
          >
            <ArrowUp size={15} className="text-white" />
          </button>
        </form>

        <p className="text-2xs text-slate-700 mt-2 text-center">
          Shift+Enter for newline · answers cite indexed documents only
        </p>
      </div>
    </div>
  );
}
