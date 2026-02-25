import {
  type DragEvent,
  type ChangeEvent,
  useEffect,
  useRef,
  useState,
} from 'react';
import { CheckCircle2, FileText, Loader2, Trash2, Upload, XCircle } from 'lucide-react';
import { documentsApi } from '../../services/api';
import useStore from '../../store/useStore';
import type { DocumentStatus } from '../../types';

const ALLOWED_TYPES = new Set([
  'application/pdf',
  'text/plain',
  'text/csv',
  'text/markdown',
  'text/x-markdown',
]);

const ALLOWED_EXT = '.pdf,.txt,.csv,.md,.markdown';

// ---------------------------------------------------------------------------
// Status display helpers
// ---------------------------------------------------------------------------
const STATUS_ICON: Record<DocumentStatus, JSX.Element> = {
  ready:      <CheckCircle2 size={11} className="text-status-ready" />,
  processing: <Loader2 size={11} className="text-status-processing animate-spin" />,
  pending:    <Loader2 size={11} className="text-status-pending animate-spin" />,
  error:      <XCircle size={11} className="text-status-error" />,
};

const STATUS_LABEL: Record<DocumentStatus, string> = {
  ready:      'Ready',
  processing: 'Processing',
  pending:    'Pending',
  error:      'Error',
};

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function Uploader() {
  const { documents, selectedDocumentIds, setDocuments, addDocument, removeDocument, toggleDocumentSelection } =
    useStore();

  const [isDragOver, setIsDragOver] = useState(false);
  const [uploadingFiles, setUploadingFiles] = useState<Set<string>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  // ── Load existing documents on mount ────────────────────────────────────
  useEffect(() => {
    documentsApi
      .list()
      .then(({ data }) => setDocuments(data.items))
      .catch(() => {/* backend may not be up yet; fail silently */});
  }, [setDocuments]);

  // ── Upload logic ─────────────────────────────────────────────────────────
  const uploadFile = async (file: File) => {
    setError(null);

    if (!ALLOWED_TYPES.has(file.type) && !file.name.match(/\.(pdf|txt|csv|md|markdown)$/i)) {
      setError(`"${file.name}" is not a supported file type.`);
      return;
    }

    if (file.size > 20 * 1024 * 1024) {
      setError(`"${file.name}" exceeds the 20 MB limit.`);
      return;
    }

    setUploadingFiles((prev) => new Set(prev).add(file.name));

    try {
      const { data } = await documentsApi.upload(file);
      addDocument(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploadingFiles((prev) => {
        const next = new Set(prev);
        next.delete(file.name);
        return next;
      });
    }
  };

  const handleFiles = (files: FileList | null) => {
    if (!files) return;
    Array.from(files).forEach((f) => void uploadFile(f));
  };

  // ── Delete logic ─────────────────────────────────────────────────────────
  const handleDelete = async (id: string, filename: string) => {
    if (!confirm(`Remove "${filename}" from the knowledge base?`)) return;
    try {
      await documentsApi.remove(id);
      removeDocument(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed.');
    }
  };

  // ── Drag and drop ─────────────────────────────────────────────────────────
  const handleDragOver = (e: DragEvent) => {
    e.preventDefault();
    setIsDragOver(true);
  };
  const handleDragLeave = () => setIsDragOver(false);
  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    handleFiles(e.dataTransfer.files);
  };

  const isUploading = uploadingFiles.size > 0;

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="space-y-2">
      {/* Drop zone */}
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => e.key === 'Enter' && inputRef.current?.click()}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        className={`
          relative flex flex-col items-center justify-center gap-2
          border rounded-sm cursor-pointer select-none
          px-3 py-4 text-center transition-colors
          ${isDragOver
            ? 'border-accent bg-accent-subtle'
            : 'border-navy-600 border-dashed hover:border-navy-500 hover:bg-navy-800/50'}
        `}
      >
        {isUploading ? (
          <Loader2 size={18} className="text-accent animate-spin" />
        ) : (
          <Upload size={18} className="text-slate-500" />
        )}
        <div>
          <p className="text-xs text-slate-400 font-medium">
            {isUploading
              ? `Uploading ${uploadingFiles.size} file${uploadingFiles.size !== 1 ? 's' : ''}…`
              : 'Drop files or click to browse'}
          </p>
          <p className="text-2xs text-slate-600 mt-0.5">PDF, TXT, CSV, MD · max 20 MB</p>
        </div>

        <input
          ref={inputRef}
          type="file"
          accept={ALLOWED_EXT}
          multiple
          className="hidden"
          onChange={(e: ChangeEvent<HTMLInputElement>) => handleFiles(e.target.files)}
        />
      </div>

      {/* Error banner */}
      {error && (
        <div className="flex items-start gap-2 bg-red-950/40 border border-red-900/60 rounded-sm px-3 py-2">
          <XCircle size={12} className="text-red-400 mt-0.5 flex-shrink-0" />
          <p className="text-2xs text-red-300 leading-relaxed">{error}</p>
        </div>
      )}

      {/* Document list */}
      {documents.length > 0 && (
        <div className="space-y-px mt-1">
          <p className="label-caps px-0.5 mb-1.5">
            {documents.length} document{documents.length !== 1 ? 's' : ''}
          </p>
          {documents.map((doc) => {
            const selected = selectedDocumentIds.includes(doc.id);
            const statusKey = (doc.status as DocumentStatus) ?? 'pending';
            return (
              <div
                key={doc.id}
                className={`
                  group flex items-center gap-2 rounded-sm px-2 py-1.5
                  border transition-colors cursor-pointer
                  ${selected
                    ? 'bg-accent-subtle border-accent-muted'
                    : 'border-transparent hover:bg-navy-800'}
                `}
                onClick={() => toggleDocumentSelection(doc.id)}
              >
                {/* File icon */}
                <FileText
                  size={13}
                  className={selected ? 'text-accent flex-shrink-0' : 'text-slate-600 flex-shrink-0'}
                />

                {/* Name */}
                <span
                  className="flex-1 text-xs text-slate-300 truncate min-w-0"
                  title={doc.filename}
                >
                  {doc.filename}
                </span>

                {/* Status */}
                <span className="flex items-center gap-1 flex-shrink-0">
                  {STATUS_ICON[statusKey]}
                  <span className="text-2xs text-slate-600 hidden group-hover:inline">
                    {STATUS_LABEL[statusKey]}
                  </span>
                </span>

                {/* Delete */}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    void handleDelete(doc.id, doc.filename);
                  }}
                  className="
                    flex-shrink-0 opacity-0 group-hover:opacity-100
                    text-slate-600 hover:text-red-400 transition-all
                  "
                  aria-label={`Delete ${doc.filename}`}
                >
                  <Trash2 size={11} />
                </button>
              </div>
            );
          })}

          {selectedDocumentIds.length > 0 && (
            <p className="text-2xs text-accent px-0.5 pt-1">
              {selectedDocumentIds.length} selected — chat will search these only
            </p>
          )}
        </div>
      )}
    </div>
  );
}
