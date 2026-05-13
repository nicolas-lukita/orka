import { useState, useRef, useCallback } from 'react';
import { useChatStore } from '../../stores/chatStore';
import { Send, Square } from 'lucide-react';

export default function MessageInput() {
  const [input, setInput] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const { sendMessage, stopStream, currentSessionId, activeStreams } = useChatStore();
  const isStreaming = !!(currentSessionId && activeStreams[currentSessionId]);

  const handleSubmit = useCallback(async () => {
    const trimmed = input.trim();
    if (!trimmed || isStreaming) return;
    setInput('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }
    await sendMessage(trimmed);
  }, [input, isStreaming, sendMessage]);

  const handlePrimaryClick = useCallback(() => {
    if (isStreaming) stopStream();
    else void handleSubmit();
  }, [isStreaming, stopStream, handleSubmit]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value);
    const el = e.target;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 200) + 'px';
  };

  return (
    <div className="border-t border-dark-700 bg-dark-800/50 p-4">
      <div className="max-w-3xl mx-auto flex gap-2">
        <textarea
          ref={textareaRef}
          value={input}
          onChange={handleInput}
          onKeyDown={handleKeyDown}
          placeholder="Send a message..."
          rows={1}
          disabled={isStreaming}
          className="flex-1 bg-dark-700 border border-dark-600 rounded-xl px-4 py-3 text-sm text-dark-100 placeholder-dark-400 resize-none focus:outline-none focus:ring-2 focus:ring-blue-500/50 focus:border-blue-500/50 disabled:opacity-50 transition-all"
        />
        <button
          type="button"
          onClick={handlePrimaryClick}
          disabled={!isStreaming && !input.trim()}
          title={isStreaming ? 'Stop' : 'Send'}
          className={`px-4 py-3 rounded-xl transition-colors text-white ${
            isStreaming
              ? 'bg-red-600 hover:bg-red-500'
              : 'bg-blue-600 hover:bg-blue-500 disabled:bg-dark-600 disabled:text-dark-400'
          }`}
        >
          {isStreaming ? (
            <Square className="w-4 h-4 fill-current" />
          ) : (
            <Send className="w-4 h-4" />
          )}
        </button>
      </div>
    </div>
  );
}
