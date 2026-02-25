/** Three-dot sequential pulse — shown while the LLM is generating a response. */
export default function TypingIndicator() {
  return (
    <div className="flex items-center gap-1 px-1 py-0.5" aria-label="Generating response">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="w-1.5 h-1.5 rounded-full bg-slate-500"
          style={{
            animation: 'typingDot 1.4s infinite',
            animationDelay: `${i * 0.2}s`,
          }}
        />
      ))}
      <style>{`
        @keyframes typingDot {
          0%, 60%, 100% { opacity: 0.2; transform: scale(0.85); }
          30%            { opacity: 1;   transform: scale(1);    }
        }
      `}</style>
    </div>
  );
}
