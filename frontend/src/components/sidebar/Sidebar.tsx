import { useState, useCallback, useRef, useEffect } from 'react';
import { useChatStore } from '../../stores/chatStore';
import {
  MessageSquarePlus,
  Trash2,
  Settings,
  MessagesSquare,
  Loader2,
  Pencil,
} from 'lucide-react';

export default function Sidebar() {
  const {
    sessions,
    currentSessionId,
    activeStreams,
    createSession,
    selectSession,
    deleteSession,
    renameSession,
    toggleSettings,
  } = useChatStore();

  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameDraft, setRenameDraft] = useState('');
  const renameInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (renamingId) {
      renameInputRef.current?.focus();
      renameInputRef.current?.select();
    }
  }, [renamingId]);

  const startRename = useCallback((e: React.MouseEvent, sessionId: string, title: string) => {
    e.stopPropagation();
    setRenamingId(sessionId);
    setRenameDraft(title);
  }, []);

  const cancelRename = useCallback(() => {
    setRenamingId(null);
    setRenameDraft('');
  }, []);

  const commitRename = useCallback(async () => {
    if (!renamingId) return;
    const next = renameDraft.trim();
    if (!next) {
      cancelRename();
      return;
    }
    const prevTitle = useChatStore.getState().sessions.find((s) => s.id === renamingId)?.title;
    if (next === prevTitle) {
      cancelRename();
      return;
    }
    try {
      await renameSession(renamingId, next);
      cancelRename();
    } catch {
      /* keep editing on failure */
    }
  }, [renamingId, renameDraft, renameSession, cancelRename]);

  const onRenameKeyDown = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        void commitRename();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        cancelRename();
      }
    },
    [commitRename, cancelRename],
  );

  return (
    <aside className="w-64 bg-dark-800 border-r border-dark-700 flex flex-col flex-shrink-0">
      <div className="p-4 border-b border-dark-700">
        <div className="flex items-center gap-2 mb-3">
          <MessagesSquare className="w-5 h-5 text-blue-400" />
          <h1 className="text-lg font-semibold text-dark-50">Orka</h1>
        </div>
        <button
          onClick={() => createSession()}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg transition-colors text-sm"
        >
          <MessageSquarePlus className="w-4 h-4" />
          New Chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {sessions.map((session) => (
          <div
            key={session.id}
            onClick={() => {
              if (renamingId !== session.id) selectSession(session.id);
            }}
            className={`group flex items-center gap-2 px-3 py-2 rounded-lg cursor-pointer transition-colors text-sm ${
              currentSessionId === session.id
                ? 'bg-dark-600 text-dark-50'
                : 'text-dark-300 hover:bg-dark-700 hover:text-dark-100'
            }`}
          >
            {renamingId === session.id ? (
              <input
                ref={renameInputRef}
                value={renameDraft}
                onChange={(e) => setRenameDraft(e.target.value)}
                onKeyDown={onRenameKeyDown}
                onBlur={() => void commitRename()}
                onClick={(e) => e.stopPropagation()}
                className="flex-1 min-w-0 bg-dark-900 border border-dark-500 rounded px-2 py-0.5 text-sm text-dark-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
                aria-label="Chat title"
              />
            ) : (
              <span className="flex-1 truncate flex items-center gap-2 min-w-0">
                {activeStreams[session.id] && (
                  <Loader2 className="w-3.5 h-3.5 text-blue-400 animate-spin shrink-0" aria-hidden />
                )}
                <span className="truncate">{session.title}</span>
              </span>
            )}
            {renamingId !== session.id && (
              <button
                type="button"
                onClick={(e) => startRename(e, session.id, session.title)}
                className={`p-1 hover:text-blue-400 transition-all shrink-0 ${
                  currentSessionId === session.id
                    ? 'opacity-100'
                    : 'opacity-0 group-hover:opacity-100'
                }`}
                aria-label="Rename chat"
              >
                <Pencil className="w-3.5 h-3.5" />
              </button>
            )}
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                if (renamingId === session.id) cancelRename();
                deleteSession(session.id);
              }}
              className={`p-1 hover:text-red-400 transition-all shrink-0 ${
                currentSessionId === session.id
                  ? 'opacity-100'
                  : 'opacity-0 group-hover:opacity-100'
              }`}
              aria-label="Delete chat"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        ))}
        {sessions.length === 0 && (
          <p className="text-dark-400 text-sm text-center py-8">No conversations yet</p>
        )}
      </div>

      <div className="p-2 border-t border-dark-700">
        <button
          onClick={toggleSettings}
          className="w-full flex items-center gap-2 px-3 py-2 text-dark-300 hover:text-dark-100 hover:bg-dark-700 rounded-lg transition-colors text-sm"
        >
          <Settings className="w-4 h-4" />
          Settings
        </button>
      </div>
    </aside>
  );
}
