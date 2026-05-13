import { useEffect } from 'react';
import { useChatStore, selectAgentActivities } from './stores/chatStore';
import Sidebar from './components/sidebar/Sidebar';
import ChatWindow from './components/chat/ChatWindow';
import AgentPanel from './components/agent-panel/AgentPanel';
import SettingsPanel from './components/settings/SettingsPanel';

export default function App() {
  const { loadSessions, showAgentPanel, showSettings, currentSessionId, agentPanelExpanded } =
    useChatStore();

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const agentActivities = useChatStore((s) => selectAgentActivities(s, s.currentSessionId));
  const hasActivity = agentActivities.length > 0;

  const panelWidthClass = agentPanelExpanded
    ? 'w-[min(44rem,58vw)] min-w-[22rem]'
    : 'w-80 min-w-[18rem]';

  return (
    <div className="flex h-screen overflow-hidden min-h-0">
      <Sidebar />

      <main className="flex flex-1 min-w-0 min-h-0">
        <div className="flex-1 flex flex-col min-w-0 min-h-0">
          <ChatWindow />
        </div>

        {showAgentPanel && hasActivity && (
          <div
            className={`${panelWidthClass} border-l border-dark-700 flex-shrink-0 flex flex-col min-h-0 transition-[width] duration-200 ease-out`}
          >
            <AgentPanel />
          </div>
        )}
      </main>

      {showSettings && <SettingsPanel />}
    </div>
  );
}
