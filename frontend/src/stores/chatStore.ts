import { create } from 'zustand';
import { Message, Session, AgentActivity, WSEvent } from '../types';
import { api } from '../api/client';
import { createWSConnection } from '../api/websocket';

type WSHandle = ReturnType<typeof createWSConnection>;

interface ActiveStream {
  ws: WSHandle;
  agentActivities: AgentActivity[];
}

interface ChatState {
  sessions: Session[];
  currentSessionId: string | null;
  messages: Message[];
  isLoading: boolean;
  /** WebSocket streams keyed by session id (survives switching the selected chat). */
  activeStreams: Record<string, ActiveStream>;
  /** Last completed / interrupted agent trace per session (kept after the stream closes). */
  agentHistoryBySession: Record<string, AgentActivity[]>;
  showAgentPanel: boolean;
  /** Wider right panel for reading long tool I/O and responses. */
  agentPanelExpanded: boolean;
  showSettings: boolean;

  loadSessions: () => Promise<void>;
  createSession: () => Promise<string>;
  selectSession: (id: string) => Promise<void>;
  deleteSession: (id: string) => Promise<void>;
  renameSession: (id: string, title: string) => Promise<void>;
  sendMessage: (message: string) => Promise<void>;
  stopStream: () => void;
  toggleAgentPanel: () => void;
  toggleAgentPanelExpand: () => void;
  toggleSettings: () => void;
  clearAgentActivities: () => void;
}

const EMPTY_AGENT_ACTIVITIES: AgentActivity[] = [];

/** Live stream rows if any; otherwise last saved trace for that session. */
export function selectAgentActivities(state: ChatState, sessionId: string | null): AgentActivity[] {
  if (!sessionId) return EMPTY_AGENT_ACTIVITIES;
  const live = state.activeStreams[sessionId]?.agentActivities;
  if (live && live.length > 0) return live;
  return state.agentHistoryBySession[sessionId] ?? EMPTY_AGENT_ACTIVITIES;
}

function cloneActivities(acts: AgentActivity[]): AgentActivity[] {
  return acts.map((a) => ({
    ...a,
    toolCalls: a.toolCalls.map((tc) => ({ ...tc })),
  }));
}

function removeStream(
  set: (fn: (s: ChatState) => Partial<ChatState>) => void,
  sessionId: string,
  closedWs: WSHandle,
) {
  set((s) => {
    const ctx = s.activeStreams[sessionId];
    if (!ctx || ctx.ws !== closedWs) return {};
    const { [sessionId]: _, ...rest } = s.activeStreams;
    void _;
    return {
      activeStreams: rest,
      agentHistoryBySession: {
        ...s.agentHistoryBySession,
        [sessionId]: cloneActivities(ctx.agentActivities),
      },
    };
  });
}

function patchStreamAgents(
  set: (fn: (s: ChatState) => Partial<ChatState>) => void,
  sessionId: string,
  updater: (acts: AgentActivity[]) => AgentActivity[],
) {
  set((s) => {
    const ctx = s.activeStreams[sessionId];
    if (!ctx) return {};
    return {
      activeStreams: {
        ...s.activeStreams,
        [sessionId]: { ...ctx, agentActivities: updater(ctx.agentActivities) },
      },
    };
  });
}

export const useChatStore = create<ChatState>((set, get) => ({
  sessions: [],
  currentSessionId: null,
  messages: [],
  isLoading: false,
  activeStreams: {},
  agentHistoryBySession: {},
  showAgentPanel: false,
  agentPanelExpanded: false,
  showSettings: false,

  loadSessions: async () => {
    try {
      const sessions = await api.getSessions();
      set({ sessions });
    } catch (e) {
      console.error('Failed to load sessions:', e);
    }
  },

  createSession: async () => {
    try {
      const session = await api.createSession();
      set((s) => ({ sessions: [session, ...s.sessions] }));
      await get().selectSession(session.id);
      return session.id;
    } catch (e) {
      console.error('Failed to create session:', e);
      throw e;
    }
  },

  selectSession: async (id: string) => {
    try {
      const data = await api.getSession(id);
      set({
        currentSessionId: id,
        messages: data.messages || [],
      });
    } catch (e) {
      console.error('Failed to load session:', e);
    }
  },

  renameSession: async (id: string, title: string) => {
    const trimmed = title.trim();
    if (!trimmed) return;
    try {
      await api.updateSession(id, trimmed);
      set((s) => ({
        sessions: s.sessions.map((sess) =>
          sess.id === id ? { ...sess, title: trimmed } : sess,
        ),
      }));
    } catch (e) {
      console.error('Failed to rename session:', e);
      throw e;
    }
  },

  deleteSession: async (id: string) => {
    const stream = get().activeStreams[id];
    if (stream) stream.ws.close();

    try {
      await api.deleteSession(id);
      set((s) => {
        const { [id]: _, ...restStreams } = s.activeStreams;
        const { [id]: __, ...restHistory } = s.agentHistoryBySession;
        void _;
        void __;
        return {
          activeStreams: restStreams,
          agentHistoryBySession: restHistory,
          sessions: s.sessions.filter((sess) => sess.id !== id),
          currentSessionId: s.currentSessionId === id ? null : s.currentSessionId,
          messages: s.currentSessionId === id ? [] : s.messages,
        };
      });
    } catch (e) {
      console.error('Failed to delete session:', e);
    }
  },

  sendMessage: async (message: string) => {
    const state = get();
    let sessionId = state.currentSessionId;

    if (!sessionId) {
      sessionId = await get().createSession();
    }

    const existing = get().activeStreams[sessionId!];
    if (existing) existing.ws.close();

    set((s) => ({
      messages: [...s.messages, { role: 'user' as const, content: message }],
      showAgentPanel: true,
    }));

    const handle = createWSConnection(
      sessionId!,
      (event: WSEvent) => handleWSEvent(event, sessionId!, set, get),
      () => removeStream(set, sessionId!, handle),
    );

    set((s) => ({
      activeStreams: {
        ...s.activeStreams,
        [sessionId!]: { ws: handle, agentActivities: [] },
      },
    }));

    await new Promise<void>((resolve) => {
      const check = setInterval(() => {
        if (handle.getState() === WebSocket.OPEN) {
          clearInterval(check);
          resolve();
        }
      }, 50);
      setTimeout(() => {
        clearInterval(check);
        resolve();
      }, 3000);
    });

    handle.send(message);
  },

  stopStream: () => {
    const sid = get().currentSessionId;
    if (!sid) return;
    get().activeStreams[sid]?.ws.close();
  },

  toggleAgentPanel: () => set((s) => ({ showAgentPanel: !s.showAgentPanel })),
  toggleAgentPanelExpand: () => set((s) => ({ agentPanelExpanded: !s.agentPanelExpanded })),
  toggleSettings: () => set((s) => ({ showSettings: !s.showSettings })),
  clearAgentActivities: () => {
    const sid = get().currentSessionId;
    if (!sid) return;
    set((s) => {
      const ctx = s.activeStreams[sid];
      if (!ctx) return {};
      return {
        activeStreams: {
          ...s.activeStreams,
          [sid]: { ...ctx, agentActivities: [] },
        },
      };
    });
  },
}));

function handleWSEvent(
  event: WSEvent,
  sessionId: string,
  set: (fn: (s: ChatState) => Partial<ChatState>) => void,
  get: () => ChatState,
) {
  const { type, data } = event;

  switch (type) {
    case 'agent_start': {
      const agent = data.agent as string;
      patchStreamAgents(set, sessionId, (acts) => [
        ...acts,
        {
          agent,
          status: 'running' as const,
          task: data.task as string,
          toolCalls: [],
        },
      ]);
      break;
    }

    case 'tool_call': {
      const agent = data.agent as string;
      patchStreamAgents(set, sessionId, (acts) =>
        acts.map((a) =>
          a.agent === agent
            ? {
                ...a,
                toolCalls: [
                  ...a.toolCalls,
                  {
                    tool: data.tool as string,
                    input: data.input as string,
                  },
                ],
              }
            : a,
        ),
      );
      break;
    }

    case 'tool_result': {
      const agent = data.agent as string;
      const tool = data.tool as string;
      patchStreamAgents(set, sessionId, (acts) =>
        acts.map((a) =>
          a.agent === agent
            ? {
                ...a,
                toolCalls: a.toolCalls.map((tc, i) =>
                  tc.tool === tool && !tc.result && i === a.toolCalls.map((t) => t.tool).lastIndexOf(tool)
                    ? { ...tc, result: data.result as string }
                    : tc,
                ),
              }
            : a,
        ),
      );
      break;
    }

    case 'agent_done': {
      const agent = data.agent as string;
      patchStreamAgents(set, sessionId, (acts) =>
        acts.map((a) =>
          a.agent === agent ? { ...a, status: 'done' as const, response: data.response as string } : a,
        ),
      );
      break;
    }

    case 'final_answer': {
      const content = data.content as string;
      set((s) => {
        if (s.currentSessionId !== sessionId) return {};
        return {
          messages: [...s.messages, { role: 'assistant' as const, content }],
        };
      });
      get().activeStreams[sessionId]?.ws.close();
      get().loadSessions();
      break;
    }

    case 'error': {
      set((s) => {
        if (s.currentSessionId !== sessionId) return {};
        return {
          messages: [...s.messages, { role: 'assistant' as const, content: `Error: ${data.message}` }],
        };
      });
      get().activeStreams[sessionId]?.ws.close();
      break;
    }

    case 'planning':
    case 'status':
    case 'agent_thinking':
      break;

    default:
      console.log('Unknown WS event:', type, data);
  }
}
