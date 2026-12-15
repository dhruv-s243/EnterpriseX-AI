import { useState } from "react";
import { BookOpen, FileText, Search } from "lucide-react";
import { extractErrorMessage, knowledgeApi } from "../services/api";
import { Card, ErrorAlert, PageHeader, StatusBadge } from "../components/UI";

export default function KnowledgeBasePage() {
  const [query, setQuery] = useState("");
  const [docType, setDocType] = useState("");
  const [equipmentId, setEquipmentId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  const handleSearch = async (e) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError("");
    try {
      const payload = { query: query.trim(), top_k: 5 };
      if (docType) payload.doc_type = docType;
      if (equipmentId.trim()) payload.equipment_id = equipmentId.trim();
      const res = await knowledgeApi.search(payload);
      setResult(res.data);
    } catch (err) {
      setError(extractErrorMessage(err, "Knowledge search failed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="Enterprise Knowledge Base (Hybrid RAG)"
        subtitle="Qdrant vector search + BM25 lexical retrieval + Cross-Encoder reranking with RBAC & source citations"
      />

      <ErrorAlert message={error} />

      <Card title="Semantic & Hybrid Knowledge Search" className="mb-6">
        <form onSubmit={handleSearch} className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <input
            type="text"
            required
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search SOPs, hydraulic manuals, spindle torque specs, procurement rules..."
            className="enterprise-input md:col-span-2"
          />
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            className="enterprise-input"
          >
            <option value="">All Document Types</option>
            <option value="SOP">SOP</option>
            <option value="MANUAL">Technical Manual</option>
            <option value="PROCUREMENT_POLICY">Procurement Policy</option>
            <option value="MAINTENANCE_REPORT">Maintenance Report</option>
          </select>
          <div className="flex gap-2">
            <input
              type="text"
              value={equipmentId}
              onChange={(e) => setEquipmentId(e.target.value)}
              placeholder="Equipment ID"
              className="enterprise-input"
            />
            <button type="submit" disabled={loading} className="enterprise-btn-primary shrink-0">
              <Search className="h-4 w-4" />
              {loading ? "..." : "Search"}
            </button>
          </div>
        </form>
      </Card>

      {result && (
        <div className="space-y-4">
          <Card
            title="Grounded RAG Answer"
            action={
              <StatusBadge
                value={result.insufficient_evidence ? "WARNING" : "SUCCESS"}
              />
            }
          >
            <p className="whitespace-pre-wrap text-sm text-slate-700 dark:text-slate-200">
              {result.answer}
            </p>
          </Card>

          <Card title={`Source Citations (${result.citations?.length || 0})`}>
            {result.citations?.length ? (
              <div className="space-y-3">
                {result.citations.map((c) => (
                  <div
                    key={c.citation_index}
                    className="rounded-lg border border-slate-200 p-3.5 text-sm dark:border-slate-800"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 font-semibold">
                        <FileText className="h-4 w-4 text-blue-500" />
                        <span>
                          [{c.citation_index}] {c.title} (v{c.version_number})
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-xs text-slate-500">
                        <span>Rerank: {c.rerank_score}</span>
                        <span>Dense: {c.dense_score}</span>
                        <span>BM25: {c.bm25_score}</span>
                      </div>
                    </div>
                    <p className="mt-1 text-xs text-slate-400">
                      Section: {c.section || "Body"} {c.page_number ? `| Page ${c.page_number}` : ""}
                    </p>
                    <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">{c.excerpt}</p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="py-6 text-center text-sm text-slate-400">
                <BookOpen className="mx-auto mb-2 h-6 w-6" />
                No sufficient matching chunks found for your role &amp; filters.
              </div>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
