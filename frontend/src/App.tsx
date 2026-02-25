import { useState } from 'react';
import { BarChart2, MessageSquare, Shield } from 'lucide-react';
import AuditLog from './components/AuditLog/AuditLog';
import Chat from './components/ChatInterface/Chat';
import Uploader from './components/DocumentUpload/Uploader';

type View = 'chat' | 'audit';

// ---------------------------------------------------------------------------
// Sidebar nav button
// ---------------------------------------------------------------------------
interface NavButtonProps {
  icon: React.ReactNode;
  label: string;
  active: boolean;
  onClick: () => void;
}

function NavButton({ icon, label, active, onClick }: NavButtonProps) {
  return (
    <button
      onClick={onClick}
      className={`
        w-full flex items-center gap-2.5 px-3 py-2 rounded-sm text-xs font-medium
        transition-colors text-left
        ${active
          ? 'bg-accent-subtle text-accent border border-accent-muted'
          : 'text-slate-500 hover:text-slate-300 hover:bg-navy-800 border border-transparent'}
      `}
    >
      {icon}
      {label}
    </button>
  );
}

// ---------------------------------------------------------------------------
// App
// ---------------------------------------------------------------------------
export default function App() {
  const [activeView, setActiveView] = useState<View>('chat');

  return (
    <div className="h-full flex overflow-hidden">
      {/* ── Sidebar ──────────────────────────────────────────────────────── */}
      <aside className="w-72 flex-shrink-0 flex flex-col border-r border-navy-700 bg-navy-900 overflow-hidden">

        {/* Logo */}
        <div className="flex-shrink-0 px-5 py-4 border-b border-navy-700">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 bg-accent flex items-center justify-center rounded-sm flex-shrink-0">
              <BarChart2 size={15} className="text-white" />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-slate-100 tracking-wide truncate">
                FinAdvisor
              </p>
              <p className="text-2xs text-slate-500 tracking-widest uppercase">
                Secure RAG · Private
              </p>
            </div>
          </div>
        </div>

        {/* Knowledge Base / Uploader */}
        <div className="flex-1 overflow-y-auto p-4 space-y-1">
          <p className="label-caps px-0.5 mb-2">Knowledge Base</p>
          <Uploader />
        </div>

        {/* Navigation */}
        <div className="flex-shrink-0 border-t border-navy-700 p-3 space-y-1">
          <p className="label-caps px-0.5 mb-2">Navigation</p>
          <NavButton
            icon={<MessageSquare size={13} />}
            label="Chat"
            active={activeView === 'chat'}
            onClick={() => setActiveView('chat')}
          />
          <NavButton
            icon={<Shield size={13} />}
            label="Audit Log"
            active={activeView === 'audit'}
            onClick={() => setActiveView('audit')}
          />
        </div>

        {/* Footer — connection status */}
        <div className="flex-shrink-0 border-t border-navy-700 px-5 py-3">
          <div className="flex items-center gap-1.5">
            <span className="status-dot bg-status-ready animate-pulse-slow" />
            <span className="text-2xs text-slate-600">Connected to backend</span>
          </div>
        </div>
      </aside>

      {/* ── Main area ─────────────────────────────────────────────────────── */}
      <main className="flex-1 flex flex-col overflow-hidden bg-navy-950">
        {activeView === 'chat'  && <Chat />}
        {activeView === 'audit' && <AuditLog />}
      </main>
    </div>
  );
}
