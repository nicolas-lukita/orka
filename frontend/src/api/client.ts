const API_BASE = '/api';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options?.headers },
    ...options,
  });
  if (!res.ok) {
    const err = await res.text();
    throw new Error(`API error ${res.status}: ${err}`);
  }
  return res.json();
}

export const api = {
  getSessions: () => request<any[]>('/sessions'),

  createSession: (title = 'New Chat') =>
    request<any>('/sessions', {
      method: 'POST',
      body: JSON.stringify({ title }),
    }),

  getSession: (id: string) => request<any>(`/sessions/${id}`),

  deleteSession: (id: string) =>
    request<any>(`/sessions/${id}`, { method: 'DELETE' }),

  updateSession: (id: string, title: string) =>
    request<any>(`/sessions/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),

  chat: (message: string, sessionId?: string) =>
    request<any>('/chat', {
      method: 'POST',
      body: JSON.stringify({ message, session_id: sessionId }),
    }),

  getDocuments: () => request<any[]>('/documents'),

  uploadDocument: async (file: File) => {
    const form = new FormData();
    form.append('file', file);
    const res = await fetch(`${API_BASE}/documents`, {
      method: 'POST',
      body: form,
    });
    if (!res.ok) throw new Error(`Upload failed: ${res.status}`);
    return res.json();
  },

  deleteDocument: (id: string) =>
    request<any>(`/documents/${id}`, { method: 'DELETE' }),

  getAgentSettings: () => request<any>('/settings/agents'),

  updateAgentSettings: (update: Record<string, string>) =>
    request<any>('/settings/agents', {
      method: 'PUT',
      body: JSON.stringify(update),
    }),
};
