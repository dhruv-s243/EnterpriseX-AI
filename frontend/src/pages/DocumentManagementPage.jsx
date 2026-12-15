import { useEffect, useState } from "react";
import { Trash2, Upload } from "lucide-react";
import { useAuth } from "../hooks/useAuth";
import { extractErrorMessage, knowledgeApi, unwrapList } from "../services/api";
import { Card, ErrorAlert, LoadingState, PageHeader, StatusBadge } from "../components/UI";

export default function DocumentManagementPage() {
  const { isManagerOrAdmin } = useAuth();
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("SOP");
  const [accessLevel, setAccessLevel] = useState("EMPLOYEE");
  const [equipmentId, setEquipmentId] = useState("");
  const [chunkSize, setChunkSize] = useState(700);
  const [chunkOverlap, setChunkOverlap] = useState(120);
  const [file, setFile] = useState(null);

  const loadDocs = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await knowledgeApi.documents();
      setDocs(unwrapList(res.data));
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to load documents"));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDocs();
  }, []);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("title", title);
      fd.append("doc_type", docType);
      fd.append("access_level", accessLevel);
      fd.append("equipment_id", equipmentId);
      fd.append("chunk_size", String(chunkSize));
      fd.append("chunk_overlap", String(chunkOverlap));
      await knowledgeApi.uploadDocument(fd);
      setTitle("");
      setFile(null);
      await loadDocs();
    } catch (err) {
      setError(extractErrorMessage(err, "Document upload failed"));
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await knowledgeApi.deleteDocument(id);
      await loadDocs();
    } catch (err) {
      setError(extractErrorMessage(err, "Failed to delete document"));
    }
  };

  if (loading) return <LoadingState message="Loading indexed enterprise documents..." />;

  return (
    <div>
      <PageHeader
        title="Document Management"
        subtitle="Upload PDF, DOCX, TXT, CSV, or XLSX files with semantic chunking, deduplication, and version control"
      />

      <ErrorAlert message={error} onRetry={loadDocs} />

      {isManagerOrAdmin && (
        <Card title="Ingest & Index Document" className="mb-6">
          <form onSubmit={handleUpload} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Document Title (same title creates a new version)"
              className="enterprise-input sm:col-span-2"
            />
            <input
              type="file"
              required
              accept=".pdf,.docx,.txt,.csv,.xlsx"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="enterprise-input"
            />
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value)}
              className="enterprise-input"
            >
              <option value="SOP">SOP</option>
              <option value="MANUAL">Technical Manual</option>
              <option value="PROCUREMENT_POLICY">Procurement Policy</option>
              <option value="MAINTENANCE_REPORT">Maintenance Report</option>
              <option value="GENERAL">General</option>
            </select>
            <select
              value={accessLevel}
              onChange={(e) => setAccessLevel(e.target.value)}
              className="enterprise-input"
            >
              <option value="EMPLOYEE">Access: All Employees</option>
              <option value="MANAGER">Access: Managers &amp; Admins</option>
              <option value="ADMIN">Access: Admins Only</option>
            </select>
            <input
              type="text"
              value={equipmentId}
              onChange={(e) => setEquipmentId(e.target.value)}
              placeholder="Equipment ID (optional)"
              className="enterprise-input"
            />
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={100}
                max={4000}
                value={chunkSize}
                onChange={(e) => setChunkSize(Number(e.target.value))}
                className="enterprise-input"
                title="Chunk Size"
              />
              <input
                type="number"
                min={0}
                max={1000}
                value={chunkOverlap}
                onChange={(e) => setChunkOverlap(Number(e.target.value))}
                className="enterprise-input"
                title="Chunk Overlap"
              />
            </div>
            <button type="submit" disabled={uploading} className="enterprise-btn-primary">
              <Upload className="h-4 w-4" />
              {uploading ? "Indexing..." : "Upload & Index"}
            </button>
          </form>
        </Card>
      )}

      <Card title={`Indexed Documents (${docs.length})`}>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase text-slate-500 dark:border-slate-800">
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Version</th>
                <th className="py-2 pr-3">Access</th>
                <th className="py-2 pr-3">Chunks</th>
                <th className="py-2 pr-3">Status</th>
                {isManagerOrAdmin && <th className="py-2">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {docs.map((d) => (
                <tr key={d.id}>
                  <td className="py-2.5 pr-3 font-medium">
                    {d.title}
                    <p className="text-xs text-slate-400">
                      {d.original_filename} ({d.file_type.toUpperCase()})
                    </p>
                  </td>
                  <td className="py-2.5 pr-3 text-xs">{d.doc_type}</td>
                  <td className="py-2.5 pr-3 text-xs">
                    v{d.version_number} {d.is_latest ? "(Latest)" : "(Superseded)"}
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={d.access_level} />
                  </td>
                  <td className="py-2.5 pr-3">{d.chunk_count}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge value={d.status} />
                  </td>
                  {isManagerOrAdmin && (
                    <td className="py-2.5">
                      <button
                        onClick={() => handleDelete(d.id)}
                        className="rounded p-1.5 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                        title="Delete document & vectors"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
