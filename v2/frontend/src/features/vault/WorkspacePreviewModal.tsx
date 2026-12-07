import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CalendarPlus,
  CheckSquare,
  ExternalLink,
  FileText,
  FolderOpen,
  Image as ImageIcon,
  ListTodo,
  RefreshCw,
  Save,
  ShieldCheck,
  Square,
} from 'lucide-react';
import { apiFetch, getIstTodayIso, isSafeLinkUrl, loadLocalVendorScript } from '../../lib/api';
import { WorkspaceContextData, WorkspaceTodoItem } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, EmptyState, Input, WorkspaceSkeleton } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { OmniReaderModal } from './OmniReaderModal';

interface WorkspacePreviewModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  courseCode?: string;
  initialVaultPath?: string;
  externalUrl?: string;
  onSaveVaultPath?: (newPath: string) => Promise<void>;
  onTasksUpdated?: () => Promise<void> | void;
}

export const WorkspacePreviewModal: React.FC<WorkspacePreviewModalProps> = ({
  isOpen,
  onClose,
  title,
  subtitle,
  courseCode,
  initialVaultPath = '',
  externalUrl,
  onSaveVaultPath,
  onTasksUpdated,
}) => {
  const { showToast } = useToast();
  const [pathInput, setPathInput] = useState(initialVaultPath);
  const [activePath, setActivePath] = useState(initialVaultPath);
  const [savingPath, setSavingPath] = useState(false);
  const [loading, setLoading] = useState(false);
  const [ctx, setCtx] = useState<WorkspaceContextData | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [tab, setTab] = useState<'overview' | 'files'>('overview');
  const [readerFile, setReaderFile] = useState<string | null>(null);
  const [markdownReady, setMarkdownReady] = useState(() =>
    Boolean(window.marked && window.DOMPurify)
  );
  const [authorizingRoot, setAuthorizingRoot] = useState(false);

  useEffect(() => {
    setPathInput(initialVaultPath);
    setActivePath(initialVaultPath);
    setErrorMsg(null);
    setCtx(null);
  }, [initialVaultPath, isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    Promise.all([
      loadLocalVendorScript('/vendor/marked.min.js', () => Boolean(window.marked)),
      loadLocalVendorScript('/vendor/dompurify.min.js', () => Boolean(window.DOMPurify)),
    ])
      .then(() => setMarkdownReady(true))
      .catch(() => undefined);
  }, [isOpen]);

  const loadWorkspace = useCallback(async (targetPath: string) => {
    const cleaned = targetPath.trim();
    if (!cleaned) {
      setCtx(null);
      setErrorMsg(null);
      return;
    }
    setLoading(true);
    setErrorMsg(null);
    try {
      const res = await apiFetch<WorkspaceContextData & { status: string }>(
        `/api/v2/vault/workspace-context?path=${encodeURIComponent(cleaned)}`
      );
      setCtx(res);
    } catch (err) {
      setCtx(null);
      setErrorMsg(err instanceof Error ? err.message : 'Unable to open workspace folder');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (isOpen && activePath.trim()) {
      loadWorkspace(activePath);
    }
  }, [isOpen, activePath, loadWorkspace]);

  const handleSavePath = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = pathInput.trim();
    setSavingPath(true);
    try {
      if (onSaveVaultPath) {
        await onSaveVaultPath(cleaned);
      }
      setActivePath(cleaned);
      if (cleaned) {
        await loadWorkspace(cleaned);
      } else {
        setCtx(null);
        setErrorMsg(null);
      }
      showToast('Workspace path updated', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save path', 'error');
    } finally {
      setSavingPath(false);
    }
  };

  const handleAllowlistCurrentPath = async () => {
    const raw = pathInput.trim() || activePath.trim();
    if (!raw.startsWith('/') && !raw.startsWith('~/')) return;
    setAuthorizingRoot(true);
    try {
      const existing = await apiFetch<{ roots?: string[] }>('/api/v2/vault/linked-roots');
      const roots = Array.from(new Set([...(existing.roots || []), raw]));
      await apiFetch('/api/v2/vault/linked-roots', {
        method: 'PUT',
        body: JSON.stringify({ roots }),
      });
      if (onSaveVaultPath) {
        await onSaveVaultPath(raw);
      }
      setActivePath(raw);
      await loadWorkspace(raw);
      showToast('Folder allowlisted and linked', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not allowlist folder', 'error');
    } finally {
      setAuthorizingRoot(false);
    }
  };

  const handleToggleTodo = async (todo: WorkspaceTodoItem) => {
    if (!ctx) return;
    try {
      const res = await apiFetch<{ todos?: WorkspaceTodoItem[]; primary_doc?: WorkspaceContextData['primary_doc'] }>(
        '/api/v2/vault/workspace-todo',
        {
          method: 'PATCH',
          body: JSON.stringify({
            path: ctx.path,
            file: todo.file,
            line: todo.line,
            checked: !todo.checked,
          }),
        }
      );
      setCtx((prev) =>
        prev
          ? {
              ...prev,
              todos: res.todos ?? prev.todos,
              primary_doc: res.primary_doc !== undefined ? res.primary_doc : prev.primary_doc,
            }
          : prev
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to toggle TODO', 'error');
    }
  };

  const handlePushTodoToTasks = async (todo: WorkspaceTodoItem) => {
    try {
      await apiFetch('/api/v2/deadlines', {
        method: 'POST',
        body: JSON.stringify({
          title: todo.text,
          course: courseCode || title,
          due_date: getIstTodayIso(),
          add_to_calendar: true,
        }),
      });
      await onTasksUpdated?.();
      showToast('Added to Tasks & Calendar', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to add task', 'error');
    }
  };

  const primaryHtml = useMemo(() => {
    if (!ctx?.primary_doc?.content) return null;
    if (markdownReady && window.marked && window.DOMPurify) {
      try {
        const html = window.marked.parse(ctx.primary_doc.content);
        const rawPurify = window.DOMPurify as unknown as {
          sanitize?: (h: string) => string;
        };
        if (typeof rawPurify.sanitize === 'function') {
          return rawPurify.sanitize(html);
        }
      } catch {
        return null;
      }
    }
    return null;
  }, [ctx?.primary_doc?.content, markdownReady]);

  const showAllowlistAction =
    Boolean(errorMsg) &&
    (errorMsg?.toLowerCase().includes('allowlist') || errorMsg?.toLowerCase().includes('forbidden')) &&
    (pathInput.trim().startsWith('/') || pathInput.trim().startsWith('~/'));

  return (
    <>
      <Modal
        isOpen={isOpen}
        onClose={onClose}
        title={title}
        maxWidthClass="max-w-3xl"
        footer={
          <div className="flex w-full items-center justify-between gap-2">
            <div>
              {externalUrl && isSafeLinkUrl(externalUrl) && (
                <a
                  href={externalUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--sec-text-accent)] hover:underline"
                >
                  Open Drive / External Link <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
            </div>
            <Button variant="ghost" size="sm" onClick={onClose}>
              Close
            </Button>
          </div>
        }
      >
        <div className="space-y-4">
          {subtitle && <p className="text-xs text-[var(--text-dim)] -mt-2">{subtitle}</p>}

          {/* Link Vault Folder Form */}
          <form onSubmit={handleSavePath} className="flex flex-wrap items-center gap-2">
            <Input
              value={pathInput}
              onChange={(e) => setPathInput(e.target.value)}
              placeholder="Vault path (e.g. Class Work/2.2/CSC-204) or allowlisted local folder"
              className="flex-1 min-w-[220px]"
            />
            <Button type="submit" variant="primary" size="sm" disabled={savingPath}>
              <Save className="h-3.5 w-3.5" />
              {savingPath ? 'Saving…' : 'Link Folder'}
            </Button>
            {activePath && (
              <Button
                type="button"
                variant="tonal"
                size="sm"
                onClick={() => loadWorkspace(activePath)}
                disabled={loading}
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
              </Button>
            )}
          </form>

          {!activePath.trim() ? (
            <EmptyState
              icon={<FolderOpen className="h-5 w-5" />}
              title="No folder linked yet"
              description="Enter a relative Vault folder (like 2.2/CSC-204 Operating Systems) or an allowlisted Google Drive / project directory on Linux to view its notes, TODOs, and files in one click."
            />
          ) : loading ? (
            <WorkspaceSkeleton label="Loading workspace context…" rows={4} />
          ) : errorMsg ? (
            <div className="rounded-xl border border-[var(--danger)]/30 bg-[var(--danger-soft)] p-4 text-xs text-[var(--danger)] space-y-2.5">
              <div>{errorMsg}</div>
              {showAllowlistAction && (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={handleAllowlistCurrentPath}
                  disabled={authorizingRoot}
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  {authorizingRoot ? 'Allowlisting…' : 'Allowlist & Link This Local Folder'}
                </Button>
              )}
            </div>
          ) : ctx ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 rounded-xl bg-[var(--surface-1)] border border-[var(--line)] p-1">
                  <button
                    type="button"
                    onClick={() => setTab('overview')}
                    className={`rounded-lg px-3 py-1 text-xs font-medium cursor-pointer ${
                      tab === 'overview'
                        ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                        : 'text-[var(--text-muted)]'
                    }`}
                  >
                    Notes & TODOs ({ctx.todos.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setTab('files')}
                    className={`rounded-lg px-3 py-1 text-xs font-medium cursor-pointer ${
                      tab === 'files'
                        ? 'bg-[var(--sec-accent)] text-[var(--sec-on-accent)]'
                        : 'text-[var(--text-muted)]'
                    }`}
                  >
                    Files ({ctx.files.length})
                  </button>
                </div>
                <Badge tone={ctx.is_external ? 'warning' : 'success'}>
                  {ctx.is_external ? 'Linked Sync Root' : 'Vault Folder'}
                </Badge>
              </div>

              {tab === 'overview' ? (
                <div className="space-y-4 max-h-[55vh] overflow-y-auto overscroll-contain pr-1">
                  {/* Markdown TODO Checkboxes */}
                  {ctx.todos.length > 0 && (
                    <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-1)] shadow-[var(--shadow-tile)] p-3.5 space-y-2">
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text)]">
                        <ListTodo className="h-3.5 w-3.5 text-[var(--sec-text-accent)]" />
                        Markdown TODOs
                      </div>
                      <div className="space-y-1.5">
                        {ctx.todos.map((t) => (
                          <div
                            key={`${t.file}:${t.line}`}
                            className="flex items-center justify-between gap-2 rounded-lg border border-[var(--line)] bg-[var(--surface-2)] px-2.5 py-1.5 text-xs"
                          >
                            <button
                              type="button"
                              onClick={() => handleToggleTodo(t)}
                              className="flex items-center gap-2 min-w-0 flex-1 text-left cursor-pointer"
                            >
                              {t.checked ? (
                                <CheckSquare className="h-4 w-4 shrink-0 text-[var(--ok)]" />
                              ) : (
                                <Square className="h-4 w-4 shrink-0 text-[var(--text-dim)]" />
                              )}
                              <span
                                className={`truncate ${
                                  t.checked
                                    ? 'line-through text-[var(--text-dim)]'
                                    : 'text-[var(--text)]'
                                }`}
                              >
                                {t.text}
                              </span>
                            </button>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <span className="text-[10px] text-[var(--text-dim)] font-time tabular">
                                {t.file}:{t.line}
                              </span>
                              {!t.checked && (
                                <button
                                  type="button"
                                  onClick={() => handlePushTodoToTasks(t)}
                                  className="rounded-md p-1 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                                  title="Add to Tasks & Calendar"
                                >
                                  <CalendarPlus className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* README / Notes Preview */}
                  {ctx.primary_doc ? (
                    <div className="rounded-xl border border-[var(--line)] bg-[var(--surface-1)] shadow-[var(--shadow-tile)] p-4">
                      <div className="mb-2 flex items-center justify-between text-xs text-[var(--text-dim)]">
                        <span className="font-medium text-[var(--text)]">{ctx.primary_doc.name}</span>
                        <button
                          type="button"
                          onClick={() => setReaderFile(ctx.primary_doc!.rel)}
                          className="text-[var(--sec-text-accent)] hover:underline cursor-pointer"
                        >
                          Open Full Reader
                        </button>
                      </div>
                      {primaryHtml ? (
                        <div
                          className="md-prose text-sm"
                          dangerouslySetInnerHTML={{ __html: primaryHtml }}
                        />
                      ) : (
                        <pre className="whitespace-pre-wrap text-xs text-[var(--text-muted)]">
                          {ctx.primary_doc.content}
                        </pre>
                      )}
                    </div>
                  ) : (
                    ctx.todos.length === 0 && (
                      <EmptyState
                        icon={<FileText className="h-5 w-5" />}
                        title="No README or notes.md yet"
                        description="Switch to the Files tab to inspect PDFs, slides, or notes in this directory."
                      />
                    )
                  )}
                </div>
              ) : (
                <div className="space-y-1.5 max-h-[55vh] overflow-y-auto overscroll-contain pr-1">
                  {ctx.files.length === 0 ? (
                    <EmptyState icon={<FolderOpen className="h-5 w-5" />} title="Directory is empty" />
                  ) : (
                    ctx.files.map((f) => (
                      <button
                        key={f.rel}
                        type="button"
                        onClick={() => {
                          if (f.type === 'folder') {
                            const nextPath = ctx.path.startsWith('/')
                              ? `${ctx.path.replace(/\/+$/, '')}/${f.name}`
                              : `${ctx.path}/${f.name}`;
                            setPathInput(nextPath);
                            setActivePath(nextPath);
                          } else {
                            setReaderFile(f.rel);
                          }
                        }}
                        className="w-full flex items-center justify-between gap-3 rounded-xl border border-[var(--line)] bg-[var(--surface-1)] px-3.5 py-2 text-left text-xs hover:bg-[var(--surface-3)] cursor-pointer transition-colors"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          {f.type === 'folder' ? (
                            <FolderOpen className="h-4 w-4 shrink-0 text-[var(--sec-text-accent)]" />
                          ) : f.is_image ? (
                            <ImageIcon className="h-4 w-4 shrink-0 text-[var(--warn)]" />
                          ) : (
                            <FileText className="h-4 w-4 shrink-0 text-[var(--text-dim)]" />
                          )}
                          <span className="truncate font-medium text-[var(--text)]">{f.name}</span>
                        </div>
                        <span className="shrink-0 text-[11px] font-time tabular text-[var(--text-dim)]">
                          {f.type === 'folder' ? 'Folder' : `${f.size} B`}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </>
          ) : null}
        </div>
      </Modal>

      <OmniReaderModal
        filePath={readerFile}
        workspaceRoot={ctx?.resolved_dir || activePath}
        onClose={() => setReaderFile(null)}
      />
    </>
  );
};
