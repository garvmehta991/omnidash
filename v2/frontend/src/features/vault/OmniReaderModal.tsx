import React, { useEffect, useMemo, useRef, useState } from 'react';
import katex from 'katex';
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Maximize2,
  Minimize2,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { keyRegistry } from '../../core/keyregistry';
import { apiFetch, loadLocalVendorScript } from '../../lib/api';
import { Button, WorkspaceSkeleton } from '../../components/ui/Primitives';

interface VaultFilePayload {
  path: string;
  filename: string;
  ext: string;
  size: number;
  is_text?: boolean;
  is_pdf?: boolean;
  is_image?: boolean;
  is_audio?: boolean;
  is_video?: boolean;
  is_csv?: boolean;
  is_json?: boolean;
  is_html?: boolean;
  is_code?: boolean;
  content?: string;
  raw_url?: string;
}

interface PdfPageProxy {
  getViewport: (opts: { scale: number }) => { width: number; height: number };
  render: (ctx: {
    canvasContext: CanvasRenderingContext2D;
    viewport: { width: number; height: number };
  }) => { promise: Promise<void>; cancel?: () => void };
}

interface PdfDocProxy {
  numPages: number;
  getPage: (num: number) => Promise<PdfPageProxy>;
  destroy?: () => Promise<void>;
}

declare global {
  interface Window {
    marked?: { parse: (src: string, opts?: Record<string, unknown>) => string };
    hljs?: {
      highlight: (code: string, opts: { language: string; ignoreIllegals?: boolean }) => { value: string };
      highlightAuto: (code: string) => { value: string };
      getLanguage: (lang: string) => unknown;
      highlightElement?: (el: HTMLElement) => void;
    };
    pdfjsLib?: {
      GlobalWorkerOptions: { workerSrc: string };
      getDocument: (src: { url: string }) => { promise: Promise<PdfDocProxy>; destroy?: () => void };
    };
  }
}

const CODE_EXTS = new Set([
  'py', 'js', 'ts', 'tsx', 'jsx', 'cpp', 'hpp', 'c', 'h', 'java', 'rs', 'go',
  'sh', 'sql', 'yaml', 'yml', 'css', 'xml', 'toml',
]);

function renderMarkdownWithKatex(raw: string): string | null {
  if (!window.marked || !window.DOMPurify) return null;
  const stash: string[] = [];
  const placeholder = (expr: string, displayMode: boolean) => {
    let html = expr;
    try {
      html = katex.renderToString(expr, { displayMode, throwOnError: false });
    } catch {
      html = expr;
    }
    const idx = stash.push(html) - 1;
    return `@@KATEX_TOKEN_${idx}@@`;
  };

  const masked = raw
    .replace(/\$\$([\s\S]+?)\$\$/g, (_, e: string) => placeholder(e.trim(), true))
    .replace(/\$([^$\n]+?)\$/g, (_, e: string) => placeholder(e.trim(), false));

  const parsedHtml = window.marked.parse(masked, { gfm: true, breaks: true });
  const restored = parsedHtml.replace(
    /@@KATEX_TOKEN_(\d+)@@/g,
    (_, idxStr: string) => stash[Number(idxStr)] || ''
  );

  return window.DOMPurify.sanitize(restored);
}

function parseCsvRows(text: string): string[][] {
  return text
    .split(/\r?\n/)
    .filter((l) => l.length > 0)
    .slice(0, 500)
    .map((line) => line.split(',').map((c) => c.trim().replace(/^"|"$/g, '')));
}

interface OmniReaderModalProps {
  filePath: string | null;
  workspaceRoot?: string | null;
  onClose: () => void;
}

export const OmniReaderModal: React.FC<OmniReaderModalProps> = ({
  filePath,
  workspaceRoot,
  onClose,
}) => {
  const [data, setData] = useState<VaultFilePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fullscreen, setFullscreen] = useState(false);

  const [libsReady, setLibsReady] = useState(false);
  const [pdfPage, setPdfPage] = useState(1);
  const [pdfPages, setPdfPages] = useState(0);
  const [pdfZoom, setPdfZoom] = useState(1.2);
  const pdfDocRef = useRef<PdfDocProxy | null>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const mdRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!filePath) return;
    keyRegistry.pushScope('reader');
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopPropagation();
        onClose();
      } else if (e.key === 'ArrowRight') {
        setPdfPage((p) => (pdfPages > 0 ? Math.min(pdfPages, p + 1) : p));
      } else if (e.key === 'ArrowLeft') {
        setPdfPage((p) => (p > 1 ? p - 1 : p));
      } else if (e.key === '+' || e.key === '=') {
        setPdfZoom((z) => Math.min(2.5, Math.round((z + 0.15) * 100) / 100));
      } else if (e.key === '-') {
        setPdfZoom((z) => Math.max(0.6, Math.round((z - 0.15) * 100) / 100));
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => {
      window.removeEventListener('keydown', onKey, true);
      keyRegistry.popScope('reader');
    };
  }, [filePath, onClose, pdfPages]);

  useEffect(() => {
    if (!filePath) {
      setData(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    setPdfPage(1);
    setPdfPages(0);

    const endpoint = workspaceRoot
      ? `/api/v2/vault/workspace-file?root=${encodeURIComponent(workspaceRoot)}&rel=${encodeURIComponent(filePath)}`
      : `/api/v2/vault/file?path=${encodeURIComponent(filePath)}`;

    apiFetch<VaultFilePayload>(endpoint)
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to open file');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [filePath, workspaceRoot]);

  const ext = (data?.ext || filePath?.split('.').pop() || '').toLowerCase();
  const isMarkdown = ext === 'md' || ext === 'markdown';
  const isPdf = Boolean(data?.is_pdf) || ext === 'pdf';
  const isImage = Boolean(data?.is_image) || ['png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'].includes(ext);
  const isAudio = Boolean(data?.is_audio) || ['wav', 'mp3', 'ogg', 'm4a'].includes(ext);
  const isVideo = Boolean(data?.is_video) || ['mp4', 'webm'].includes(ext);
  const isCsv = Boolean(data?.is_csv) || ext === 'csv';
  const isJson = Boolean(data?.is_json) || ext === 'json';
  const isHtml = Boolean(data?.is_html) || ext === 'html' || ext === 'htm';
  const isCode = !isMarkdown && !isHtml && !isCsv && !isJson && (Boolean(data?.is_code) || CODE_EXTS.has(ext));

  useEffect(() => {
    if (!data) return;
    let active = true;
    const tasks: Promise<void>[] = [];
    if (isMarkdown || isCode) {
      tasks.push(
        loadLocalVendorScript('/vendor/dompurify.min.js', () => Boolean(window.DOMPurify)),
        loadLocalVendorScript('/vendor/highlight.min.js', () => Boolean(window.hljs))
      );
    }
    if (isMarkdown) {
      tasks.push(loadLocalVendorScript('/vendor/marked.min.js', () => Boolean(window.marked)));
    }
    if (isPdf) {
      tasks.push(loadLocalVendorScript('/vendor/pdfjs/pdf.min.js', () => Boolean(window.pdfjsLib)));
    }
    Promise.all(tasks)
      .then(() => {
        if (active) setLibsReady(true);
      })
      .catch(() => {
        if (active) setLibsReady(true);
      });
    return () => {
      active = false;
    };
  }, [data, isCode, isMarkdown, isPdf]);

  const rawUrl = useMemo(() => {
    if (data?.raw_url && (data.raw_url.startsWith('/vault/') || data.raw_url.startsWith('/api/v2/vault/'))) {
      return data.raw_url;
    }
    if (filePath) return `/vault/${filePath.replace(/^\/+/, '')}`;
    return '';
  }, [data, filePath]);

  // PDF loader
  useEffect(() => {
    if (!isPdf || !libsReady || !rawUrl || !window.pdfjsLib) return;
    window.pdfjsLib.GlobalWorkerOptions.workerSrc = '/vendor/pdfjs/pdf.worker.min.js';
    let cancelled = false;
    const task = window.pdfjsLib.getDocument({ url: rawUrl });
    task.promise
      .then((doc) => {
        if (cancelled) {
          doc.destroy?.().catch(() => undefined);
          return;
        }
        pdfDocRef.current = doc;
        setPdfPages(doc.numPages);
      })
      .catch(() => {
        if (!cancelled) setError('Could not render PDF document');
      });

    return () => {
      cancelled = true;
      pdfDocRef.current?.destroy?.().catch(() => undefined);
      pdfDocRef.current = null;
    };
  }, [isPdf, libsReady, rawUrl]);

  // Render active PDF page
  useEffect(() => {
    const doc = pdfDocRef.current;
    const canvas = canvasRef.current;
    if (!isPdf || !doc || !canvas || pdfPage < 1 || pdfPages < 1) return;
    let cancelled = false;

    doc.getPage(pdfPage).then((page) => {
      if (cancelled) return;
      const viewport = page.getViewport({ scale: pdfZoom });
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;
      page.render({ canvasContext: ctx, viewport }).promise.catch(() => undefined);
    });

    return () => {
      cancelled = true;
    };
  }, [isPdf, pdfPage, pdfPages, pdfZoom]);

  const markdownHtml = useMemo(() => {
    if (!isMarkdown || !data?.content || !libsReady) return null;
    return renderMarkdownWithKatex(data.content);
  }, [data?.content, isMarkdown, libsReady]);

  useEffect(() => {
    const el = mdRef.current;
    if (!el || !markdownHtml || !window.hljs?.highlightElement) return;
    el.querySelectorAll('pre code').forEach((node) => {
      try {
        window.hljs?.highlightElement?.(node as HTMLElement);
      } catch {
        // ignore
      }
    });
  }, [markdownHtml]);

  const codeHtml = useMemo(() => {
    if (!isCode || data?.content === undefined || !libsReady || !window.hljs || !window.DOMPurify) {
      return null;
    }
    try {
      const val = window.hljs.getLanguage(ext)
        ? window.hljs.highlight(data.content, { language: ext, ignoreIllegals: true }).value
        : window.hljs.highlightAuto(data.content).value;
      return window.DOMPurify.sanitize(val);
    } catch {
      return null;
    }
  }, [data?.content, ext, isCode, libsReady]);

  if (!filePath) return null;

  return (
    <div
      className="fixed inset-0 z-[1040] flex items-center justify-center bg-black/75 backdrop-blur-sm p-2 sm:p-6"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={`flex flex-col rounded-[24px] bg-[var(--surface)] border border-[var(--line-hi)] shadow-[0_20px_60px_rgba(0,0,0,0.7)] overflow-hidden ${
          fullscreen ? 'w-full h-full' : 'w-full max-w-5xl h-[88vh]'
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5 border-b border-[var(--line)] bg-[var(--surface-2)]">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-[var(--text)] truncate">
              {data?.filename || filePath.split('/').pop()}
            </h2>
            <p className="text-xs text-[var(--text-dim)] truncate">{filePath}</p>
          </div>

          <div className="flex items-center gap-2">
            {isPdf && pdfPages > 0 && (
              <div className="inline-flex items-center gap-1 rounded-full bg-[var(--surface)] border border-[var(--line-hi)] px-2 py-1 text-xs">
                <button
                  type="button"
                  onClick={() => setPdfPage((p) => Math.max(1, p - 1))}
                  className="p-1 text-[var(--text-muted)] hover:text-[var(--text)] cursor-pointer"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                </button>
                <span className="font-time tabular px-1.5 text-[var(--text)]">
                  {pdfPage}/{pdfPages}
                </span>
                <button
                  type="button"
                  onClick={() => setPdfPage((p) => Math.min(pdfPages, p + 1))}
                  className="p-1 text-[var(--text-muted)] hover:text-[var(--text)] cursor-pointer"
                >
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
                <span className="text-[var(--line-hi)]">|</span>
                <button
                  type="button"
                  onClick={() => setPdfZoom((z) => Math.max(0.6, z - 0.15))}
                  className="p-1 text-[var(--text-muted)] hover:text-[var(--text)] cursor-pointer"
                >
                  <ZoomOut className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setPdfZoom((z) => Math.min(2.5, z + 0.15))}
                  className="p-1 text-[var(--text-muted)] hover:text-[var(--text)] cursor-pointer"
                >
                  <ZoomIn className="h-3.5 w-3.5" />
                </button>
              </div>
            )}

            {rawUrl && (
              <a
                href={rawUrl}
                download
                className="inline-flex items-center gap-1.5 rounded-full bg-[var(--sec-soft)] px-3 py-1.5 text-xs font-medium text-[var(--sec-text-accent)] hover:bg-[var(--sec-soft)]"
              >
                <Download className="h-3.5 w-3.5" />
                Download
              </a>
            )}
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setFullscreen((v) => !v)}
              aria-label="Toggle fullscreen"
            >
              {fullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
            </Button>
            <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close reader">
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>

        {/* Viewer Body */}
        <div className="flex-1 overflow-auto p-6 bg-[var(--bg)]">
          {loading && <WorkspaceSkeleton label="Loading file…" rows={5} />}
          {error && <div className="py-12 text-center text-sm text-[var(--danger)]">{error}</div>}

          {!loading && !error && data && (
            <>
              {isPdf && (
                <div className="flex justify-center">
                  <canvas ref={canvasRef} className="rounded-xl shadow-lg max-w-full" />
                </div>
              )}

              {isImage && rawUrl && (
                <div className="flex justify-center">
                  <img
                    src={rawUrl}
                    alt={data.filename}
                    className="max-h-[75vh] rounded-xl object-contain"
                  />
                </div>
              )}

              {isAudio && rawUrl && (
                <div className="py-12 flex justify-center">
                  <audio controls src={rawUrl} className="w-full max-w-md" />
                </div>
              )}

              {isVideo && rawUrl && (
                <div className="flex justify-center">
                  <video controls src={rawUrl} className="max-h-[75vh] rounded-xl max-w-full" />
                </div>
              )}

              {isHtml && rawUrl && (
                <iframe
                  title={data.filename}
                  src={rawUrl}
                  sandbox=""
                  className="w-full h-[72vh] rounded-xl border border-[var(--line)] bg-white"
                />
              )}

              {isMarkdown && (
                <div className="mx-auto max-w-3xl">
                  {markdownHtml ? (
                    <div
                      ref={mdRef}
                      className="md-prose"
                      dangerouslySetInnerHTML={{ __html: markdownHtml }}
                    />
                  ) : (
                    <pre className="whitespace-pre-wrap font-mono text-sm text-[var(--text)]">
                      {data.content}
                    </pre>
                  )}
                </div>
              )}

              {isCode && (
                <pre className="rounded-2xl bg-[var(--surface)] border border-[var(--line)] p-5 font-mono text-sm leading-relaxed overflow-x-auto">
                  {codeHtml ? (
                    <code dangerouslySetInnerHTML={{ __html: codeHtml }} />
                  ) : (
                    <code>{data.content}</code>
                  )}
                </pre>
              )}

              {isCsv && (
                <div className="overflow-x-auto rounded-2xl border border-[var(--line)]">
                  <table className="w-full text-left text-xs">
                    <tbody>
                      {parseCsvRows(data.content || '').map((row, rIdx) => (
                        <tr
                          key={rIdx}
                          className={
                            rIdx === 0
                              ? 'bg-[var(--surface-2)] font-semibold text-[var(--text)]'
                              : 'border-t border-[var(--line)] text-[var(--text-muted)]'
                          }
                        >
                          {row.map((cell, cIdx) => (
                            <td key={cIdx} className="px-3 py-2">
                              {cell}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {isJson && (
                <pre className="rounded-2xl bg-[var(--surface)] border border-[var(--line)] p-5 font-mono text-sm text-[var(--text)] overflow-x-auto">
                  {(() => {
                    try {
                      return JSON.stringify(JSON.parse(data.content || ''), null, 2);
                    } catch {
                      return data.content;
                    }
                  })()}
                </pre>
              )}

              {!isPdf &&
                !isImage &&
                !isAudio &&
                !isVideo &&
                !isHtml &&
                !isMarkdown &&
                !isCode &&
                !isCsv &&
                !isJson && (
                  <pre className="whitespace-pre-wrap font-mono text-sm text-[var(--text)]">
                    {data.content || 'Binary file — use Download above to open locally.'}
                  </pre>
                )}
            </>
          )}
        </div>
      </div>
    </div>
  );
};
