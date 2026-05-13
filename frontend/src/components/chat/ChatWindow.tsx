import { useEffect, useRef } from 'react';
import { useChatStore, selectAgentActivities } from '../../stores/chatStore';
import MessageBubble from './MessageBubble';
import MessageInput from './MessageInput';
import { Activity } from 'lucide-react';

export default function ChatWindow() {
  const { messages, currentSessionId, toggleAgentPanel, showAgentPanel, activeStreams } =
    useChatStore();
  const isStreaming = !!(currentSessionId && activeStreams[currentSessionId]);
  const agentActivities = useChatStore((s) => selectAgentActivities(s, s.currentSessionId));
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isStreaming]);

  const hasActivity = agentActivities.length > 0;

  if (!currentSessionId) {
    return (
      <div className="flex-1 flex items-center justify-center">
        <div className="text-center">
          <h2 className="text-2xl font-semibold text-dark-200 mb-2">Orka</h2>
          <p className="text-dark-400 mb-6">Multi-Agent AI Orchestration</p>
          <p className="text-dark-500 text-sm">
            Start a new chat or select a conversation from the sidebar
          </p>
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="flex items-center justify-between px-4 py-2 border-b border-dark-700 bg-dark-800/50">
        <span className="text-sm text-dark-300">
          {isStreaming ? 'Agents working...' : 'Ready'}
        </span>
        {hasActivity && (
          <button
            onClick={toggleAgentPanel}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded text-xs transition-colors ${
              showAgentPanel
                ? 'bg-blue-600/20 text-blue-400'
                : 'text-dark-400 hover:text-dark-200 hover:bg-dark-700'
            }`}
          >
            <Activity className="w-3.5 h-3.5" />
            Agent Activity
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-6">
        <div className="max-w-3xl mx-auto space-y-4">
          {messages.map((msg, i) => (
            <MessageBubble key={i} message={msg} />
          ))}
          {isStreaming && (
            <div className="flex items-center gap-2 text-dark-400 text-sm py-2">
              <div className="flex gap-1">
                <span className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                <span className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                <span className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
              </div>
              Thinking...
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <MessageInput />
    </>
  );
}
