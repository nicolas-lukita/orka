import { useChatStore, selectAgentActivities } from '../../stores/chatStore';
import { Bot, Wrench, CheckCircle, Loader2, X, Maximize2, Minimize2 } from 'lucide-react';

export default function AgentPanel() {
  const {
    currentSessionId,
    activeStreams,
    agentPanelExpanded,
    toggleAgentPanel,
    toggleAgentPanelExpand,
  } = useChatStore();
  const agentActivities = useChatStore((s) => selectAgentActivities(s, s.currentSessionId));
  const isLiveRun =
    !!(currentSessionId && activeStreams[currentSessionId]?.agentActivities?.length);

  return (
    <div className="h-full min-h-0 flex flex-col bg-dark-800">
      <div className="flex items-center justify-between gap-2 px-3 py-3 border-b border-dark-700 shrink-0">
        <div className="min-w-0">
          <h3 className="text-sm font-medium text-dark-200">Agent Activity</h3>
          {!isLiveRun && agentActivities.length > 0 && (
            <p className="text-[11px] text-dark-500 mt-0.5">Last run for this chat (saved)</p>
          )}
        </div>
        <div className="flex items-center gap-0.5 shrink-0">
          <button
            type="button"
            onClick={toggleAgentPanelExpand}
            className="p-2 rounded text-dark-400 hover:text-dark-100 hover:bg-dark-700 transition-colors"
            title={agentPanelExpanded ? 'Narrow panel' : 'Expand panel'}
            aria-label={agentPanelExpanded ? 'Narrow panel' : 'Expand panel'}
          >
            {agentPanelExpanded ? (
              <Minimize2 className="w-4 h-4" />
            ) : (
              <Maximize2 className="w-4 h-4" />
            )}
          </button>
          <button
            type="button"
            onClick={toggleAgentPanel}
            className="p-2 rounded text-dark-400 hover:text-dark-200 hover:bg-dark-700 transition-colors"
            aria-label="Close panel"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden p-3 space-y-3">
        {agentActivities.map((activity, i) => (
          <div
            key={i}
            className="bg-dark-700/50 rounded-lg border border-dark-600/50 overflow-hidden"
          >
            <div className="flex items-center gap-2 px-3 py-2 border-b border-dark-600/30 shrink-0">
              <div
                className={`w-6 h-6 rounded flex items-center justify-center shrink-0 ${
                  activity.status === 'running'
                    ? 'bg-yellow-600/20'
                    : activity.status === 'done'
                      ? 'bg-emerald-600/20'
                      : 'bg-red-600/20'
                }`}
              >
                {activity.status === 'running' ? (
                  <Loader2 className="w-3.5 h-3.5 text-yellow-400 animate-spin" />
                ) : activity.status === 'done' ? (
                  <CheckCircle className="w-3.5 h-3.5 text-emerald-400" />
                ) : (
                  <Bot className="w-3.5 h-3.5 text-red-400" />
                )}
              </div>
              <span className="text-sm font-medium text-dark-200 capitalize truncate">
                {activity.agent}
              </span>
              <span
                className={`text-xs px-1.5 py-0.5 rounded shrink-0 ${
                  activity.status === 'running'
                    ? 'bg-yellow-600/20 text-yellow-400'
                    : activity.status === 'done'
                      ? 'bg-emerald-600/20 text-emerald-400'
                      : 'bg-red-600/20 text-red-400'
                }`}
              >
                {activity.status}
              </span>
            </div>

            {activity.task && (
              <div className="px-3 py-2 text-xs text-dark-300 border-b border-dark-600/20 whitespace-pre-wrap break-words">
                <span className="text-dark-500">Task: </span>
                {activity.task}
              </div>
            )}

            {activity.toolCalls.length > 0 && (
              <div className="px-3 py-2 space-y-2 border-b border-dark-600/20 last:border-b-0">
                {activity.toolCalls.map((tc, j) => (
                  <div key={j} className="text-xs space-y-1">
                    <div className="flex items-center gap-1.5 text-dark-300">
                      <Wrench className="w-3 h-3 shrink-0" />
                      <span className="font-mono break-all">{tc.tool}</span>
                    </div>
                    {tc.input && (
                      <div className="ml-5 pl-2 border-l border-dark-600 text-dark-400 font-mono text-[11px] whitespace-pre-wrap break-words max-h-72 overflow-y-auto">
                        {tc.input}
                      </div>
                    )}
                    {tc.result && (
                      <div className="ml-5 pl-2 border-l border-emerald-700/40 text-emerald-400/90 font-mono text-[11px] whitespace-pre-wrap break-words max-h-72 overflow-y-auto">
                        {tc.result}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {activity.response && (
              <div className="px-3 py-2 text-xs text-dark-300 max-h-[min(70vh,32rem)] overflow-y-auto whitespace-pre-wrap break-words">
                {activity.response}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
