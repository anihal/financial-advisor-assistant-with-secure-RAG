import { useState } from 'react';
import { Check, Copy } from 'lucide-react';
import type { Message } from '../../types';
import TypingIndicator from './TypingIndicator';

const ACTION_LABELS: Record<string, string> = {
  query:     'Q&A',
  summarize: 'SUMMARY',
  email:     'EMAIL DRAFT',
};

interface Props {
  message: Message;
}

export default function MessageBubble({ message }: Props) {
  const [copied, setCopied] = useState(false);
  const isUser = message.role === 'user';

  const handleCopy = async () => {
    await navigator.clipboard.writeText(message.content);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const timestamp = message.timestamp.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });

  // ── User bubble ───────────────────────────────────────────────────────────
  if (isUser) {
    return (
      <div className="flex justify-end animate-fade-in">
        <div className="max-w-[72%]">
          <div className="bg-accent text-white px-4 py-2.5 rounded-sm text-sm leading-relaxed">
            {message.content}
          </div>
          <p className="text-right text-2xs text-slate-600 mt-1 mr-0.5 tabular-nums">
            {timestamp}
          </p>
        </div>
      </div>
    );
  }

  // ── Assistant bubble ──────────────────────────────────────────────────────
  return (
    <div className="flex justify-start animate-fade-in">
      <div className="max-w-[80%] w-full">
        {/* Header row */}
        <div className="flex items-center gap-2 mb-1.5">
          {/* GS-style FA monogram */}
          <div className="w-5 h-5 bg-navy-700 border border-navy-600 flex items-center justify-center rounded-sm flex-shrink-0">
            <span className="text-2xs font-bold text-slate-300 leading-none">FA</span>
          </div>
          <span className="label-caps text-slate-600">Financial Advisor</span>
          {message.actionType && (
            <span className="text-2xs font-mono text-accent border border-accent-muted px-1.5 py-0.5 rounded-sm">
              {ACTION_LABELS[message.actionType] ?? message.actionType.toUpperCase()}
            </span>
          )}
        </div>

        {/* Bubble */}
        <div
          className={`
            px-4 py-3 rounded-sm text-sm leading-relaxed border
            ${message.isError
              ? 'bg-red-950/40 border-red-900/60 text-red-300'
              : 'bg-navy-800 border-navy-700 text-slate-200'}
          `}
        >
          {message.isLoading ? (
            <TypingIndicator />
          ) : (
            <pre className="whitespace-pre-wrap font-sans break-words">
              {message.content}
            </pre>
          )}
        </div>

        {/* Footer row */}
        {!message.isLoading && (
          <div className="flex items-center justify-between mt-1.5 px-0.5">
            <span className="text-2xs text-slate-600 tabular-nums">{timestamp}</span>

            <div className="flex items-center gap-3">
              {message.retrievedChunkIds && message.retrievedChunkIds.length > 0 && (
                <span className="text-2xs text-slate-600">
                  {message.retrievedChunkIds.length} source
                  {message.retrievedChunkIds.length !== 1 ? 's' : ''}
                </span>
              )}
              {!message.isError && (
                <button
                  onClick={handleCopy}
                  className="text-slate-600 hover:text-slate-300 transition-colors"
                  aria-label="Copy response"
                >
                  {copied ? <Check size={12} /> : <Copy size={12} />}
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
