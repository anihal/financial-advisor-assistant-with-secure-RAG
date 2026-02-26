import { useState } from 'react';
import { Check, Copy } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Message } from '../../types';
import TypingIndicator from './TypingIndicator';

// ---------------------------------------------------------------------------
// Step indicator — shown while the agent is executing a named node
// ---------------------------------------------------------------------------
function StepIndicator({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2.5 px-1 py-0.5" aria-label={label} aria-live="polite">
      {/* Spinning ring */}
      <span
        className="w-3.5 h-3.5 rounded-full border-2 border-slate-600 border-t-accent flex-shrink-0"
        style={{ animation: 'stepSpin 0.8s linear infinite' }}
      />
      <span className="text-xs text-slate-400 font-mono tracking-wide">
        {label}&hellip;
      </span>
      <style>{`
        @keyframes stepSpin {
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
}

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
            message.currentStep
              ? <StepIndicator label={message.currentStep} />
              : <TypingIndicator />
          ) : (
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                p: ({ children }) => (
                  <p className="mb-3 last:mb-0 leading-relaxed">{children}</p>
                ),
                ul: ({ children }) => (
                  <ul className="mb-3 last:mb-0 list-disc list-outside pl-5 space-y-1">
                    {children}
                  </ul>
                ),
                ol: ({ children }) => (
                  <ol className="mb-3 last:mb-0 list-decimal list-outside pl-5 space-y-1">
                    {children}
                  </ol>
                ),
                li: ({ children }) => (
                  <li className="leading-relaxed">{children}</li>
                ),
                table: ({ children }) => (
                  <div className="overflow-x-auto mb-3 last:mb-0">
                    <table className="w-full border-collapse border border-navy-600 text-xs">
                      {children}
                    </table>
                  </div>
                ),
                thead: ({ children }) => (
                  <thead className="bg-navy-700">{children}</thead>
                ),
                tbody: ({ children }) => (
                  <tbody className="divide-y divide-navy-600">{children}</tbody>
                ),
                tr: ({ children }) => (
                  <tr className="even:bg-navy-750">{children}</tr>
                ),
                th: ({ children }) => (
                  <th className="border border-navy-600 px-3 py-2 text-left font-semibold text-slate-200 whitespace-nowrap">
                    {children}
                  </th>
                ),
                td: ({ children }) => (
                  <td className="border border-navy-600 px-3 py-2 text-slate-300">
                    {children}
                  </td>
                ),
                code: ({ children, className }) => {
                  const isBlock = className?.includes('language-');
                  return isBlock ? (
                    <code className="block bg-navy-950 border border-navy-600 rounded-sm px-3 py-2 text-xs font-mono text-slate-300 overflow-x-auto mb-3 last:mb-0 whitespace-pre">
                      {children}
                    </code>
                  ) : (
                    <code className="bg-navy-700 text-slate-200 text-xs font-mono px-1 py-0.5 rounded-sm">
                      {children}
                    </code>
                  );
                },
                strong: ({ children }) => (
                  <strong className="font-semibold text-slate-100">{children}</strong>
                ),
                em: ({ children }) => (
                  <em className="italic text-slate-300">{children}</em>
                ),
                hr: () => <hr className="border-navy-600 my-3" />,
                h1: ({ children }) => (
                  <h1 className="text-base font-semibold text-slate-100 mb-2 mt-3 first:mt-0">
                    {children}
                  </h1>
                ),
                h2: ({ children }) => (
                  <h2 className="text-sm font-semibold text-slate-100 mb-2 mt-3 first:mt-0">
                    {children}
                  </h2>
                ),
                h3: ({ children }) => (
                  <h3 className="text-sm font-medium text-slate-200 mb-1.5 mt-2.5 first:mt-0">
                    {children}
                  </h3>
                ),
              }}
            >
              {message.content}
            </ReactMarkdown>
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
