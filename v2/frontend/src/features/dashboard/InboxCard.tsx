import React, { useMemo, useState } from 'react';
import {
  Check,
  FolderPlus,
  Mail,
  Paperclip,
  RefreshCw,
  Settings,
  X,
} from 'lucide-react';
import { apiFetch, loadLocalVendorScript } from '../../lib/api';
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
        }),
      });
      showToast('Added to deadlines', 'success');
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
      {/* Controls */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Badge tone={inbox.connected ? 'success' : 'neutral'}>
            {inbox.connected ? 'Connected' : 'Not configured'}
          </Badge>
          {inbox.email_address && (
            <span className="text-xs text-[var(--text-dim)] truncate">{inbox.email_address}</span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setImapEmail(inbox.email_address || '');
              setImapOpen(true);
            }}
            title="IMAP Settings"
          >
            <Settings className="h-3.5 w-3.5" />
          </Button>
          <Button variant="tonal" size="sm" onClick={handleSync} disabled={syncing}>
            <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
            Sync
          </Button>
        </div>
      </div>

      {/* Pending Candidates */}
      {inbox.items.length === 0 ? (
        <EmptyState
          icon={<Mail className="h-5 w-5" />}
          title="Inbox is clear"
          description="No pending academic announcements or deadline candidates to review."
        />
      ) : (
        <div className="space-y-2 max-h-[460px] overflow-y-auto pr-1">
          {inbox.items.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => openThread(item)}
              className="w-full rounded-xl bg-[var(--bg)] border border-[var(--line)] hover:border-[var(--sec-border)] px-3.5 py-2.5 text-left transition-colors cursor-pointer"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="text-sm font-medium text-[var(--text)] line-clamp-1">
                  {item.subject}
                </div>
                {item.attachments && item.attachments.length > 0 && (
                  <Paperclip className="h-3.5 w-3.5 shrink-0 text-[var(--text-dim)]" />
                )}
              </div>
              <div className="mt-0.5 text-xs text-[var(--text-dim)] truncate">
                {item.sender || 'Unknown sender'}
              </div>
              {item.snippet && (
                <p className="mt-1 text-xs text-[var(--text-muted)] line-clamp-2">{item.snippet}</p>
              )}
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {item.course && <Badge tone="primary">{item.course}</Badge>}
                {item.guessed_date && <Badge tone="warning">{item.guessed_date}</Badge>}
              </div>
            </button>
          ))}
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
              Add to Deadlines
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
              <Button variant="danger" size="sm" onClick={handleImapDisconnect} disabled={imapBusy}>
                Disconnect
              </Button>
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
