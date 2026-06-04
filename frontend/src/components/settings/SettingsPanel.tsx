import { useState, useEffect, useRef } from 'react';
import { useChatStore } from '../../stores/chatStore';
import { api } from '../../api/client';
import { X, Save, Upload, Trash2, FileText } from 'lucide-react';
import { DocumentInfo, AgentSettings } from '../../types';

export default function SettingsPanel() {
  const { toggleSettings } = useChatStore();
  const [settings, setSettings] = useState<AgentSettings | null>(null);
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [models, setModels] = useState({ master: '', researcher: '', coder: '', reviewer: '' });
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadData();
  }, []);

  async function loadData() {
    try {
      const [s, d] = await Promise.all([api.getAgentSettings(), api.getDocuments()]);
      setSettings(s);
      setModels({
        master: s.agents.master || '',
        researcher: s.agents.researcher || '',
        coder: s.agents.coder || '',
        reviewer: s.agents.reviewer || '',
      });
      setDocuments(d);
    } catch (e) {
      console.error('Failed to load settings:', e);
    }
  }

  async function handleSave() {
    setSaving(true);
    try {
      await api.updateAgentSettings(models);
      await loadData();
    } catch (e) {
      console.error('Failed to save:', e);
    }
    setSaving(false);
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      await api.uploadDocument(file);
      await loadData();
    } catch (e) {
      console.error('Upload failed:', e);
    }
    setUploading(false);
    if (fileRef.current) fileRef.current.value = '';
  }

  async function handleDeleteDoc(id: string) {
    try {
      await api.deleteDocument(id);
      setDocuments((d) => d.filter((doc) => doc.id !== id));
    } catch (e) {
      console.error('Delete failed:', e);
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={toggleSettings}>
      <div className="bg-dark-800 rounded-xl border border-dark-700 w-full max-w-lg max-h-[80vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-dark-700">
          <h2 className="text-lg font-semibold text-dark-100">Settings</h2>
          <button onClick={toggleSettings} className="text-dark-400 hover:text-dark-200">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-6">
          <section>
            <h3 className="text-sm font-medium text-dark-200 mb-3">Agent Models</h3>
            <div className="space-y-3">
              {(['master', 'researcher', 'coder', 'reviewer'] as const).map((role) => (
                <div key={role}>
                  <label className="block text-xs text-dark-400 mb-1 capitalize">{role} Agent</label>
                  <input
                    type="text"
                    value={models[role]}
                    onChange={(e) => setModels((m) => ({ ...m, [role]: e.target.value }))}
                    className="w-full bg-dark-700 border border-dark-600 rounded-lg px-3 py-2 text-sm text-dark-100 focus:outline-none focus:ring-2 focus:ring-blue-500/50"
                  />
                </div>
              ))}
              <button
                onClick={handleSave}
                disabled={saving}
                className="flex items-center gap-2 px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:bg-dark-600 text-white text-sm rounded-lg transition-colors"
              >
                <Save className="w-4 h-4" />
                {saving ? 'Saving...' : 'Save Models'}
              </button>
            </div>
          </section>

          {settings && (
            <section>
              <h3 className="text-sm font-medium text-dark-200 mb-2">System Info</h3>
              <div className="text-xs text-dark-400 space-y-1">
                <p>Ollama: {settings.ollama_url}</p>
                <p>Embedding Model: {settings.embedding_model}</p>
                <p>Search Provider: {settings.search_provider}</p>
              </div>
            </section>
          )}

          <section>
            <h3 className="text-sm font-medium text-dark-200 mb-3">Documents (RAG)</h3>
            <div className="space-y-2 mb-3">
              {documents.length === 0 ? (
                <p className="text-xs text-dark-500">No documents uploaded</p>
              ) : (
                documents.map((doc) => (
                  <div key={doc.id} className="flex items-center gap-2 bg-dark-700/50 rounded-lg px-3 py-2">
                    <FileText className="w-4 h-4 text-dark-400 flex-shrink-0" />
                    <div className="flex-1 min-w-0">
                      <p className="text-sm text-dark-200 truncate">{doc.filename}</p>
                      <p className="text-xs text-dark-500">{doc.chunk_count} chunks</p>
                    </div>
                    <button onClick={() => handleDeleteDoc(doc.id)} className="text-dark-400 hover:text-red-400">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
            <input ref={fileRef} type="file" onChange={handleUpload} className="hidden" />
            <button
              onClick={() => fileRef.current?.click()}
              disabled={uploading}
              className="flex items-center gap-2 px-4 py-2 bg-dark-700 hover:bg-dark-600 text-dark-200 text-sm rounded-lg border border-dark-600 transition-colors"
            >
              <Upload className="w-4 h-4" />
              {uploading ? 'Uploading...' : 'Upload Document'}
            </button>
          </section>
        </div>
      </div>
    </div>
  );
}
