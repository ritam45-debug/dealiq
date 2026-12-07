"use client";

import { useRef, useState } from "react";
import { Building2, FileText, Send, UploadCloud } from "lucide-react";
import type { Citation, DocumentSummary, IntelligenceAskResult } from "@/lib/api";
import { askIntelligence, embedDocument, uploadDocument } from "@/lib/api";
import { ProvenanceBadge } from "@/components/ProvenanceBadge";
import { Empty, ErrorState, Loading } from "@/components/States";
import { useApi } from "@/lib/useApi";

const EXAMPLES = ["What does the filing say about revenue growth?", "What risks does the company disclose?"];

function CitationChip({ c }: { c: Citation }) {
  return (
    <span
      className="inline-flex items-center gap-1 rounded border border-rule px-1.5 py-0.5 text-[12px] text-ink-2"
      title={`${c.file_name} — similarity ${c.similarity.toFixed(2)}`}
    >
      <FileText className="h-3 w-3" aria-hidden />
      {c.file_name}, p. {c.page_number}
    </span>
  );
}

function DocumentRow({ doc, onEmbed, embedding, embedded }: { doc: DocumentSummary; onEmbed: () => void; embedding: boolean; embedded: boolean }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-md border border-rule bg-panel px-3 py-2.5">
      <div className="min-w-0">
        <p className="truncate font-medium text-ink">{doc.file_name}</p>
        <p className="text-[13px] text-ink-3">
          {doc.page_count} {doc.page_count === 1 ? "page" : "pages"} · {doc.parse_status}
          {doc.company_id && ` · company ${doc.company_id}`}
        </p>
      </div>
      <button
        type="button"
        onClick={onEmbed}
        disabled={embedding || embedded}
        className="shrink-0 rounded border border-rule-strong px-2.5 py-1 text-[13px] text-ink-2 hover:text-ink disabled:opacity-50"
      >
        {embedded ? "Indexed" : embedding ? "Indexing…" : "Index for search"}
      </button>
    </div>
  );
}

export default function IntelligencePage() {
  const documents = useApi<DocumentSummary[]>("/api/v1/documents");
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [embeddingId, setEmbeddingId] = useState<string | null>(null);
  const [embeddedIds, setEmbeddedIds] = useState<Set<string>>(new Set());

  const [question, setQuestion] = useState("");
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [answer, setAnswer] = useState<IntelligenceAskResult | null>(null);
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);

  async function handleUpload(file: File) {
    setUploading(true);
    setUploadError(null);
    try {
      await uploadDocument(file);
      documents.retry();
    } catch (e) {
      setUploadError((e as Error).message);
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function handleEmbed(id: string) {
    setEmbeddingId(id);
    try {
      await embedDocument(id);
      setEmbeddedIds((s) => new Set(s).add(id));
    } catch (e) {
      setUploadError((e as Error).message);
    } finally {
      setEmbeddingId(null);
    }
  }

  async function runAsk(text: string) {
    const trimmed = text.trim();
    if (!trimmed) return;
    setSubmitted(trimmed);
    setAsking(true);
    setAskError(null);
    try {
      const r = await askIntelligence(trimmed);
      setAnswer(r);
    } catch (e) {
      setAskError((e as Error).message);
      setAnswer(null);
    } finally {
      setAsking(false);
    }
  }

  return (
    <div className="max-w-3xl space-y-6">
      <header>
        <p className="flex items-center gap-2 text-sm text-ink-2">
          <Building2 className="h-4 w-4" aria-hidden /> Module 2 of 8
        </p>
        <h1 className="mt-1 text-[34px] font-semibold">Company Intelligence</h1>
        <p className="mt-2 max-w-[68ch] text-ink-2">
          Upload a filing or report as a PDF, index it, then ask questions about it. Every answer is
          grounded in the retrieved pages only — if nothing relevant was found, DEALIQ says so rather
          than guessing, and every claim links back to the page it came from.
        </p>
      </header>

      <section className="rounded-md border border-rule bg-panel p-4">
        <h2 className="text-[15px] font-semibold text-ink-2">Documents</h2>
        <div className="mt-3 flex items-center gap-3">
          <input
            ref={fileInput}
            type="file"
            accept="application/pdf"
            className="hidden"
            id="pdf-upload"
            onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])}
          />
          <label
            htmlFor="pdf-upload"
            className="inline-flex cursor-pointer items-center gap-2 rounded bg-accent px-3 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
          >
            <UploadCloud className="h-4 w-4" aria-hidden />
            {uploading ? "Uploading…" : "Upload PDF"}
          </label>
          <p className="text-[13px] text-ink-3">Stored in Postgres; nothing leaves this instance except the embedding call to Gemini.</p>
        </div>
        {uploadError && <div className="mt-3"><ErrorState message={uploadError} /></div>}

        <div className="mt-4 space-y-2">
          {documents.status === "loading" && <Loading label="Loading documents" />}
          {documents.status === "error" && <ErrorState message={documents.error} onRetry={documents.retry} />}
          {documents.status === "ready" && documents.data.length === 0 && (
            <Empty title="No documents uploaded yet">Upload a PDF filing or report to start asking questions about it.</Empty>
          )}
          {documents.status === "ready" &&
            documents.data.map((d) => (
              <DocumentRow
                key={d.id}
                doc={d}
                onEmbed={() => handleEmbed(d.id)}
                embedding={embeddingId === d.id}
                embedded={embeddedIds.has(d.id)}
              />
            ))}
        </div>
      </section>

      <section className="rounded-md border border-rule bg-panel p-4">
        <h2 className="text-[15px] font-semibold text-ink-2">Ask a question</h2>
        <div className="mt-2 flex gap-2">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && runAsk(question)}
            placeholder="e.g. What does the filing say about revenue growth?"
            className="flex-1 rounded border border-rule-strong bg-panel-sunk px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
          <button
            type="button"
            onClick={() => runAsk(question)}
            disabled={!question.trim() || asking}
            className="inline-flex items-center gap-1.5 rounded bg-accent px-4 py-2 text-sm font-medium text-accent-ink disabled:opacity-50"
          >
            <Send className="h-4 w-4" aria-hidden /> Ask
          </button>
        </div>
        <div className="mt-2.5 flex flex-wrap gap-1.5">
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => {
                setQuestion(ex);
                runAsk(ex);
              }}
              className="rounded-full border border-rule px-2.5 py-1 text-[12px] text-ink-2 hover:border-rule-strong hover:text-ink"
            >
              {ex}
            </button>
          ))}
        </div>
      </section>

      {asking && <Loading label="Retrieving and answering" />}
      {askError && <ErrorState message={askError} onRetry={() => runAsk(submitted ?? question)} />}
      {!asking && !askError && answer && (
        <section className="rounded-md border border-rule-strong bg-panel p-4">
          <p className="text-[13px] text-ink-3">“{answer.question}”</p>
          <p className="mt-2 text-ink">
            {answer.answer} {answer.provenance && <ProvenanceBadge value={answer.provenance} />}
          </p>
          {answer.citations.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {answer.citations.map((c, i) => <CitationChip key={`${c.document_id}-${c.page_number}-${i}`} c={c} />)}
            </div>
          )}
        </section>
      )}
      {!asking && !askError && !answer && (
        <Empty title="No question asked yet">
          Index a document above, then ask a question — answers cite the exact page they came from.
        </Empty>
      )}
    </div>
  );
}
