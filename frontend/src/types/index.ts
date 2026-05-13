export interface Session {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  role: 'user' | 'assistant' | 'system';
  content: string;
  metadata?: Record<string, unknown>;
  created_at?: string;
}

export interface AgentEvent {
  type: string;
  data: Record<string, unknown>;
  timestamp?: number;
}

export interface AgentActivity {
  agent: string;
  status: 'running' | 'done' | 'error';
  task?: string;
  toolCalls: ToolCallEvent[];
  response?: string;
}

export interface ToolCallEvent {
  tool: string;
  input: string;
  result?: string;
}

export interface DocumentInfo {
  id: string;
  filename: string;
  file_type: string;
  chunk_count: number;
  created_at: string;
}

export interface AgentSettings {
  agents: Record<string, string>;
  embedding_model: string;
  ollama_url: string;
  search_provider: string;
}

export interface WSEvent {
  type: string;
  data: Record<string, unknown>;
}
