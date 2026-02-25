import { Shield } from 'lucide-react';
import useStore from '../../store/useStore';
import type { ActionType } from '../../types';

const ACTION_COLOR: Record<ActionType | string, string> = {
  query:     'text-accent border-accent-muted',
  summarize: 'text-emerald-400 border-emerald-900',
  email:     'text-amber-400 border-amber-900/50',
};

export default function AuditLog() {
  const messages = useStore((s) => s.messages);

  // Derive audit entries from the in-memory message store.
  // Each user→assistant pair becomes one audit record.
  const entries = messages
    .filter((m) => m.role === 'assistant' && !m.isLoading && m.auditId)
    .slice()
    .reverse();

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <header className="flex-shrink-0 flex items-center gap-3 px-6 py-3 border-b border-navy-700 bg-navy-900">
        <Shield size={15} className="text-slate-500" />
        <div>
          <h1 className="text-sm font-semibold text-slate-100 tracking-wide">
            Audit Log
          </h1>
          <p className="text-2xs text-slate-500 mt-0.5">
            Immutable record of all agent interactions
          </p>
        </div>
      </header>

      {/* Entries */}
      <div className="flex-1 overflow-y-auto px-6 py-5">
        {entries.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-center">
            <Shield size={28} className="text-navy-600" />
            <p className="text-sm text-slate-600 max-w-xs leading-relaxed">
              No interactions recorded in this session yet. Start a conversation to
              populate the audit log.
            </p>
          </div>
        ) : (
          <div className="space-y-2">
            {entries.map((msg) => {
              const actionType = (msg.actionType ?? 'query') as ActionType;
              const colorClass = ACTION_COLOR[actionType] ?? ACTION_COLOR.query;

              // Find the matching user message immediately before this assistant message
              const msgIdx = messages.findIndex((m) => m.id === msg.id);
              const userMsg = msgIdx > 0 ? messages[msgIdx - 1] : null;

              return (
                <div
                  key={msg.auditId}
                  className="bg-navy-800 border border-navy-700 rounded-sm px-4 py-3 space-y-2"
                >
                  {/* Row 1: meta */}
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-2xs font-mono border rounded-sm px-1.5 py-0.5 ${colorClass}`}
                    >
                      {actionType.toUpperCase()}
                    </span>
                    <span className="text-2xs text-slate-600 tabular-nums">
                      {msg.timestamp.toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                        second: '2-digit',
                      })}
                    </span>
                  </div>

                  {/* Row 2: user query */}
                  {userMsg && (
                    <div>
                      <p className="label-caps text-slate-600 mb-0.5">Query</p>
                      <p className="text-xs text-slate-400 line-clamp-2">
                        {userMsg.content}
                      </p>
                    </div>
                  )}

                  {/* Row 3: response preview */}
                  <div>
                    <p className="label-caps text-slate-600 mb-0.5">Response</p>
                    <p className="text-xs text-slate-400 line-clamp-2">{msg.content}</p>
                  </div>

                  {/* Row 4: sources */}
                  {msg.retrievedChunkIds && msg.retrievedChunkIds.length > 0 && (
                    <div className="flex items-center gap-1.5 pt-0.5 border-t border-navy-700">
                      <span className="label-caps text-slate-600">Sources</span>
                      <span className="text-2xs text-slate-500 tabular-nums">
                        {msg.retrievedChunkIds.length} chunk
                        {msg.retrievedChunkIds.length !== 1 ? 's' : ''} retrieved
                      </span>
                    </div>
                  )}

                  {/* Row 5: audit ID */}
                  <p className="text-2xs font-mono text-navy-500 truncate">
                    audit:{msg.auditId}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
