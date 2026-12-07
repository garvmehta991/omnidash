import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CalendarPlus,
  Check,
  FolderPlus,
  Mail,
  Paperclip,
  RefreshCw,
  Settings,
  Trash2,
  X,
} from 'lucide-react';
import { apiFetch, loadLocalVendorScript } from '../../lib/api';
import { formatDueDate } from '../../lib/date';
import { InboxItem, InboxState } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, EmptyState, Input } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

declare global {
  interface Window {
    DOMPurify?: {
      sanitize: (dirty: string, cfg?: Record<string, unknown>) => string;
    };
  }
}

interface InboxCardProps {
  inbox: InboxState;
  onRefresh: () => Promise<void>;
}

export const InboxCard: React.FC<InboxCardProps> = ({ inbox, onRefresh }) => {
  const { showToast } = useToast();
  const [syncing, setSyncing] = useState(false);
  const [selected, setSelected] = useState<InboxItem | null>(null);
  const [busy, setBusy] = useState(false);
  const [saveTitle, setSaveTitle] = useState('');
  const [saveCourse, setSaveCourse] = useState('');
  const [saveDue, setSaveDue] = useState('');
  const [purifyReady, setPurifyReady] = useState(() => Boolean(window.DOMPurify));

  const [imapOpen, setImapOpen] = useState(false);
  const [imapEmail, setImapEmail] = useState(inbox.email_address || '');
  const [imapPassword, setImapPassword] = useState('');
  const [imapBusy, setImapBusy] = useState(false);
  const [rowBusyId, setRowBusyId] = useState<string | null>(null);

  const handleQuickAddItem = async (e: React.MouseEvent, item: InboxItem) => {
    e.stopPropagation();
    setRowBusyId(item.id);
    try {
      await apiFetch(`/api/v2/inbox/${encodeURIComponent(item.id)}/save`, {
        method: 'POST',
        body: JSON.stringify({
          title: item.subject,
          course: item.course || '',
          due_date: item.guessed_date || '',
          add_to_calendar: true,
        }),
      });
      showToast('Added to tasks & calendar', 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Quick add failed', 'error');
    } finally {
      setRowBusyId(null);
    }
  };

  const handleQuickDismissItem = async (e: React.MouseEvent, item: InboxItem) => {
    e.stopPropagation();
    setRowBusyId(item.id);
    try {
      await apiFetch(`/api/v2/inbox/${encodeURIComponent(item.id)}/dismiss`, {
        method: 'POST',
      });
      showToast('Removed from inbox', 'info');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Remove failed', 'error');
    } finally {
      setRowBusyId(null);
    }
  };

  const handleClearPending = async () => {
    setSyncing(true);
    try {
      const res = await apiFetch<{ cleared?: number }>('/api/v2/inbox/clear-pending', {
        method: 'POST',
      });
      showToast(`Cleared ${res.cleared ?? 0} pending notification(s)`, 'info');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to clear inbox', 'error');
    } finally {
      setSyncing(false);
    }
  };

  const handleClearImap = async () => {
    setImapBusy(true);
    try {
      await apiFetch('/api/v2/inbox/imap/clear', { method: 'POST' });
      setImapOpen(false);
      showToast('Cleared stored IMAP configuration', 'info');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to clear IMAP', 'error');
    } finally {
      setImapBusy(false);
    }
  };

  const handleSync = async () => {
    setSyncing(true);
    try {
      await apiFetch('/api/v2/inbox/sync', { method: 'POST' });
      showToast('Inbox synced', 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Sync failed', 'error');
    } finally {
      setSyncing(false);
    }
  };

  const openThread = async (item: InboxItem) => {
    setSelected(item);
    setSaveTitle(item.subject);
    setSaveCourse(item.course || '');
    setSaveDue(item.guessed_date || '');
    loadLocalVendorScript('/vendor/dompurify.min.js', () => Boolean(window.DOMPurify))
      .then(() => setPurifyReady(true))
      .catch(() => undefined);

    try {
      const res = await apiFetch<{ item?: InboxItem }>(
        `/api/v2/inbox/${encodeURIComponent(item.id)}`
      );
      if (res.item) {
        setSelected(res.item);
        setSaveTitle(res.item.subject || item.subject);
        setSaveCourse(res.item.course || item.course || '');
        setSaveDue(res.item.guessed_date || item.guessed_date || '');
      }
    } catch {
      // keep preview item
    }
  };

  const sanitizedHtml = useMemo(() => {
    if (!selected?.html_body || !purifyReady || !window.DOMPurify) return null;
    return window.DOMPurify.sanitize(selected.html_body, {
      USE_PROFILES: { html: true },
      FORBID_TAGS: ['script', 'iframe', 'object', 'embed', 'form'],
      FORBID_ATTR: ['onerror', 'onload', 'onclick', 'style'],
    });
  }, [purifyReady, selected]);

  const handleSaveToDeadlines = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      await apiFetch(`/api/v2/inbox/${encodeURIComponent(selected.id)}/save`, {
        method: 'POST',
        body: JSON.stringify({
          title: saveTitle.trim() || selected.subject,
          course: saveCourse.trim(),
          due_date: saveDue.trim(),
          add_to_calendar: true,
        }),
      });
      showToast('Added to tasks & calendar', 'success');
      setSelected(null);
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleDismiss = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      await apiFetch(`/api/v2/inbox/${encodeURIComponent(selected.id)}/dismiss`, {
        method: 'POST',
      });
      showToast('Message dismissed', 'info');
      setSelected(null);
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Dismiss failed', 'error');
    } finally {
      setBusy(false);
    }
  };

  const handleSaveAttachmentToVault = async (attIdx: number) => {
    if (!selected) return;
    try {
      const res = await apiFetch<{ message?: string }>(
        `/api/v2/inbox/${encodeURIComponent(selected.id)}/attachment/${attIdx}/save-to-vault`,
        { method: 'POST', body: JSON.stringify({}) }
      );
      showToast(res.message || 'Saved attachment to Vault', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save attachment', 'error');
    }
  };

  const handleImapSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setImapBusy(true);
    try {
      await apiFetch('/api/v2/inbox/config', {
        method: 'POST',
        body: JSON.stringify({
          email: imapEmail.trim(),
          app_password: imapPassword.trim(),
        }),
      });
      setImapPassword('');
      setImapOpen(false);
      showToast('IMAP configured and synced', 'success');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'IMAP configuration failed', 'error');
    } finally {
      setImapBusy(false);
    }
  };

  const handleImapDisconnect = async () => {
    setImapBusy(true);
    try {
      await apiFetch('/api/v2/inbox/disconnect', { method: 'POST' });
      setImapOpen(false);
      showToast('Email disconnected', 'info');
      await onRefresh();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Disconnect failed', 'error');
    } finally {
      setImapBusy(false);
    }
  };

  return (
    <div className="space-y-3">
      {/* Controls (No misleading Connected badge) */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          {inbox.email_address ? (
            <span className="font-mono text-xs text-[var(--text-dim)] truncate">
              {inbox.email_address}
            </span>
          ) : (
            <span className="font-mono text-xs text-[var(--text-dim)]">Academic Inbox</span>
          )}
        </div>
        <div className="flex items-center gap-1.5 shrink-0">
          {inbox.items.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleClearPending}
              disabled={syncing}
              title="Archive all pending notifications"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setImapEmail(inbox.email_address || '');
              setImapOpen(true);
            }}
            title="Email & IMAP Settings"
          >
            <Settings className="h-3.5 w-3.5" />
          </Button>
          <Button variant="tonal" size="sm" onClick={handleSync} disabled={syncing}>
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
            Sync
          </Button>
        </div>
      </div>

      {inbox.last_error && (
        <div className="flex items-start justify-between gap-2 rounded-md border border-[var(--warn)]/40 bg-[var(--warn-soft)] px-3 py-2 text-xs text-[var(--warn)]">
          <div className="flex items-start gap-2 min-w-0">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
            <span className="line-clamp-2">{inbox.last_error}</span>
          </div>
          <button
            type="button"
            onClick={handleClearImap}
            disabled={imapBusy}
            className="font-mono text-[11px] underline hover:opacity-80 shrink-0 cursor-pointer"
          >
            Clear IMAP
          </button>
        </div>
      )}

      {/* Pending Candidates */}
      {inbox.items.length === 0 ? (
        <EmptyState
          icon={<Mail className="h-5 w-5" />}
          title="Inbox is clear"
          description="No pending academic announcements or deadline candidates to review."
        />
      ) : (
        <div className="space-y-2 max-h-[460px] overflow-y-auto overscroll-contain pr-1 [scrollbar-gutter:stable]">
          {inbox.items.map((item) => {
            const isRowBusy = rowBusyId === item.id;
            return (
              <div
                key={item.id}
                role="button"
                tabIndex={0}
                onClick={() => openThread(item)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    openThread(item);
                  }
                }}
                className="w-full rounded-md bg-[var(--bg)] border border-[var(--line)] hover:border-[var(--sec-border)] px-3 py-2.5 text-left transition-colors cursor-pointer"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="text-sm font-medium text-[var(--text)] line-clamp-1">
                        {item.subject}
                      </span>
                      {item.attachments && item.attachments.length > 0 && (
                        <Paperclip className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
                      )}
                    </div>
                    <div className="mt-0.5 text-xs text-[var(--text-dim)] truncate">
                      {item.sender || 'Unknown sender'}
                    </div>
                  </div>

                  {/* Quick Add / Remove Inline Actions */}
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={(e) => handleQuickAddItem(e, item)}
                      disabled={isRowBusy}
                      title="Quick add to Tasks & Calendar"
                      aria-label={`Add ${item.subject} to tasks and calendar`}
                      className="rounded border border-[var(--line)] bg-[var(--bg)] p-1.5 text-[var(--sec-text-accent)] hover:bg-[var(--sec-soft)] hover:border-[var(--sec-border)] transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <CalendarPlus className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={(e) => handleQuickDismissItem(e, item)}
                      disabled={isRowBusy}
                      title="Remove from inbox"
                      aria-label={`Remove ${item.subject} from inbox`}
                      className="rounded border border-[var(--line)] bg-[var(--bg)] p-1.5 text-[var(--text-dim)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] hover:border-[var(--danger)]/40 transition-colors cursor-pointer disabled:opacity-50"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>

                {item.snippet && (
                  <p className="mt-1 text-xs text-[var(--text-muted)] line-clamp-2">{item.snippet}</p>
                )}
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  {item.course && <Badge tone="primary">{item.course}</Badge>}
                  {item.guessed_date && (
                    <Badge tone="warning" className="font-time tabular">
                      {formatDueDate(item.guessed_date)}
                    </Badge>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Email Detail & Triage Modal */}
      <Modal
        isOpen={Boolean(selected)}
        onClose={() => setSelected(null)}
        title={selected?.subject}
        subtitle={selected?.sender}
        maxWidthClass="max-w-2xl"
        footer={
          <div className="w-full flex flex-wrap items-center justify-between gap-2">
            <Button variant="danger" size="sm" onClick={handleDismiss} disabled={busy}>
              <X className="h-3.5 w-3.5" />
              Dismiss
            </Button>
            <Button variant="primary" size="sm" onClick={handleSaveToDeadlines} disabled={busy}>
              <Check className="h-3.5 w-3.5" />
              Add to Tasks &amp; Calendar
            </Button>
          </div>
        }
      >
        {selected && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 rounded-2xl bg-[var(--surface)] border border-[var(--line-hi)] p-3.5">
              <Input
                value={saveTitle}
                onChange={(e) => setSaveTitle(e.target.value)}
                placeholder="Deadline title"
              />
              <Input
                value={saveCourse}
                onChange={(e) => setSaveCourse(e.target.value)}
                placeholder="Course code"
              />
              <Input
                value={saveDue}
                onChange={(e) => setSaveDue(e.target.value)}
                placeholder="Due date"
              />
            </div>

            {selected.attachments && selected.attachments.length > 0 && (
              <div className="space-y-1.5">
                <div className="text-xs font-medium text-[var(--text-dim)]">Attachments</div>
                <div className="flex flex-wrap gap-2">
                  {selected.attachments.map((att) => (
                    <div
                      key={att.idx}
                      className="inline-flex items-center gap-2 rounded-full bg-[var(--surface)] border border-[var(--line-hi)] pl-3 pr-1.5 py-1 text-xs"
                    >
                      <a
                        href={`/api/v2/inbox/${encodeURIComponent(selected.id)}/attachment/${att.idx}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-[var(--sec-text-accent)] hover:underline"
                      >
                        {att.filename}
                      </a>
                      <button
                        type="button"
                        onClick={() => handleSaveAttachmentToVault(att.idx)}
                        className="rounded-full p-1 text-[var(--text-muted)] hover:bg-[var(--surface-3)] hover:text-[var(--ok)] cursor-pointer"
                        title="Save to Vault"
                      >
                        <FolderPlus className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="rounded-2xl bg-[var(--bg)] border border-[var(--line)] p-4 max-h-[42vh] overflow-y-auto">
              {sanitizedHtml ? (
                <div
                  className="md-prose text-sm"
                  dangerouslySetInnerHTML={{ __html: sanitizedHtml }}
                />
              ) : (
                <pre className="whitespace-pre-wrap font-sans text-sm text-[var(--text)] leading-relaxed">
                  {selected.body || selected.snippet || 'No message body available.'}
                </pre>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* IMAP Settings Modal */}
      <Modal
        isOpen={imapOpen}
        onClose={() => setImapOpen(false)}
        title="Academic Inbox IMAP Settings"
        subtitle="Credentials are encrypted at rest with Fernet before saving"
        maxWidthClass="max-w-md"
        footer={
          <div className="w-full flex items-center justify-between gap-2">
            {inbox.configured ? (
              <div className="flex items-center gap-1.5">
                <Button variant="outlined" size="sm" onClick={handleClearImap} disabled={imapBusy}>
                  Clear IMAP
                </Button>
                <Button variant="danger" size="sm" onClick={handleImapDisconnect} disabled={imapBusy}>
                  Disconnect All
                </Button>
              </div>
            ) : (
              <span />
            )}
            <div className="flex items-center gap-2">
              <Button variant="ghost" size="sm" onClick={() => setImapOpen(false)}>
                Cancel
              </Button>
              <Button variant="primary" size="sm" onClick={handleImapSave} disabled={imapBusy}>
                {imapBusy ? 'Connecting…' : 'Save & Sync'}
              </Button>
            </div>
          </div>
        }
      >
        <form onSubmit={handleImapSave} className="space-y-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
              Gmail Address
            </label>
            <Input
              type="email"
              value={imapEmail}
              onChange={(e) => setImapEmail(e.target.value)}
              placeholder="you@gmail.com"
              required
            />
          </div>
          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
              App Password
            </label>
            <Input
              type="password"
              value={imapPassword}
              onChange={(e) => setImapPassword(e.target.value)}
              placeholder="16-character Gmail App Password"
              required
            />
          </div>
        </form>
      </Modal>
    </div>
  );
};
