import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Calendar,
  CheckCircle2,
  Copy,
  FolderSync,
  HardDrive,
  KeyRound,
  Link2,
  Mail,
  Plus,
  RefreshCw,
  Trash2,
  Unlink,
  Upload,
} from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { Badge, Button, Card, Input } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

export interface DriveFolderRule {
  id: string;
  drive_folder_id: string;
  name: string;
  local_subfolder: string;
  enabled: boolean;
  last_synced_at?: string | null;
  last_synced_count?: number;
  last_error?: string | null;
}

interface RemoteDriveFolder {
  id: string;
  name: string;
  modified_time?: string;
}

interface IntegrationsStatus {
  oauth_configured: boolean;
  oauth_client_id: string;
  oauth_connected: boolean;
  account_email: string;
  gmail: {
    connected: boolean;
    mode: string;
    email_address?: string | null;
    last_synced?: string | null;
    oauth_scope: boolean;
  };
  calendar: {
    connected: boolean;
    oauth_scope: boolean;
    ics_url: string;
    omnidash_feed_path: string;
    last_synced_at?: string | null;
    last_synced_count: number;
  };
  drive: {
    connected: boolean;
    oauth_scope: boolean;
    folders: DriveFolderRule[];
  };
}

export const GoogleConnectionsPanel: React.FC = () => {
  const { showToast } = useToast();
  const [status, setStatus] = useState<IntegrationsStatus | null>(null);
  const [loading, setLoading] = useState(true);

  const [clientId, setClientId] = useState('');
  const [clientSecret, setClientSecret] = useState('');
  const [savingOAuth, setSavingOAuth] = useState(false);

  const [icsUrl, setIcsUrl] = useState('');
  const [savingCal, setSavingCal] = useState(false);
  const [syncingCal, setSyncingCal] = useState(false);

  const [syncingGmail, setSyncingGmail] = useState(false);
  const [imapEmail, setImapEmail] = useState('');
  const [imapPassword, setImapPassword] = useState('');
  const [savingImap, setSavingImap] = useState(false);

  const [folderInput, setFolderInput] = useState('');
  const [folderName, setFolderName] = useState('');
  const [localSubfolder, setLocalSubfolder] = useState('');
  const [addingFolder, setAddingFolder] = useState(false);
  const [syncingDriveId, setSyncingDriveId] = useState<string | null>(null);
  const [syncingAll, setSyncingAll] = useState(false);
  const [remoteFolders, setRemoteFolders] = useState<RemoteDriveFolder[]>([]);
  const [loadingRemote, setLoadingRemote] = useState(false);
  const credsFileRef = useRef<HTMLInputElement>(null);

  const loadStatus = useCallback(async () => {
    try {
      const res = await apiFetch<IntegrationsStatus>('/api/v2/integrations/status');
      setStatus(res);
      setClientId((prev) => prev || res.oauth_client_id || '');
      setIcsUrl(res.calendar?.ics_url || '');
      if (res.gmail?.email_address) {
        setImapEmail((prev) => prev || res.gmail.email_address || '');
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load connections', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadStatus();
    const params = new URLSearchParams(window.location.search);
    if (params.get('connected') === '1') {
      showToast('Google account connected across Calendar, Gmail & Drive', 'success');
      params.delete('connected');
      const next = params.toString();
      window.history.replaceState({}, '', `${window.location.pathname}${next ? `?${next}` : ''}`);
    } else if (params.get('oauth_error')) {
      showToast(`Google OAuth error: ${params.get('oauth_error')}`, 'error');
      params.delete('oauth_error');
      const next = params.toString();
      window.history.replaceState({}, '', `${window.location.pathname}${next ? `?${next}` : ''}`);
    }
  }, [loadStatus, showToast]);

  const redirectUri = `${window.location.origin}/api/v2/integrations/google/callback`;

  const copyText = async (value: string, label: string) => {
    try {
      await navigator.clipboard.writeText(value);
      showToast(`${label} copied`, 'success');
    } catch {
      showToast(value, 'info');
    }
  };

  const handleImportCredentialsFile = async (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    setSavingOAuth(true);
    try {
      const raw = await file.text();
      const parsed = JSON.parse(raw) as Record<string, any>;
      const info = (parsed.web || parsed.installed || parsed) as Record<string, unknown>;
      const cid = String(info.client_id || '').trim();
      const csec = String(info.client_secret || '').trim();
      if (!cid || !csec) {
        throw new Error('JSON must contain client_id and client_secret');
      }
      setClientId(cid);
      await apiFetch('/api/v2/integrations/google/oauth-config', {
        method: 'POST',
        body: JSON.stringify({ client_id: cid, client_secret: csec }),
      });
      setClientSecret('');
      showToast('Imported Google OAuth credentials — click Connect Google Account', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Invalid Google OAuth JSON', 'error');
    } finally {
      setSavingOAuth(false);
      if (credsFileRef.current) credsFileRef.current.value = '';
    }
  };

  const handleSaveOAuthClient = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingOAuth(true);
    try {
      await apiFetch('/api/v2/integrations/google/oauth-config', {
        method: 'POST',
        body: JSON.stringify({
          client_id: clientId.trim(),
          client_secret: clientSecret.trim(),
        }),
      });
      setClientSecret('');
      showToast('Google OAuth client saved (encrypted)', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save OAuth client', 'error');
    } finally {
      setSavingOAuth(false);
    }
  };

  const handleConnectGoogle = async () => {
    try {
      const res = await apiFetch<{ auth_url: string }>('/api/v2/integrations/google/auth-url');
      window.location.assign(res.auth_url);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Configure OAuth Client ID & Secret first', 'error');
    }
  };

  const handleDisconnectGoogle = async () => {
    try {
      await apiFetch('/api/v2/integrations/google/disconnect', { method: 'POST' });
      setRemoteFolders([]);
      showToast('Google OAuth disconnected', 'info');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Disconnect failed', 'error');
    }
  };

  const handleSyncAllGoogle = async () => {
    setSyncingAll(true);
    try {
      const res = await apiFetch<{
        results?: {
          gmail?: { ok?: boolean; new?: number; message?: string };
          calendar?: { ok?: boolean; synced_events?: number; message?: string };
          drive?: { ok?: boolean; synced_files?: number; message?: string };
        };
      }>('/api/v2/integrations/google/sync-all', { method: 'POST' });
      const r = res.results || {};
      const parts = [
        r.gmail?.ok ? `Gmail +${r.gmail.new ?? 0}` : 'Gmail skipped',
        r.calendar?.ok ? `Calendar ${r.calendar.synced_events ?? 0}` : 'Calendar skipped',
        r.drive?.ok ? `Drive ${r.drive.synced_files ?? 0}` : 'Drive skipped',
      ];
      showToast(`Google sync: ${parts.join(' · ')}`, 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unified Google sync failed', 'error');
    } finally {
      setSyncingAll(false);
    }
  };

  const handleSaveCalendarIcs = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingCal(true);
    try {
      await apiFetch('/api/v2/integrations/calendar/config', {
        method: 'POST',
        body: JSON.stringify({ ics_url: icsUrl.trim() }),
      });
      showToast('Google Calendar feed URL saved', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Invalid calendar URL', 'error');
    } finally {
      setSavingCal(false);
    }
  };

  const handleSyncCalendar = async () => {
    setSyncingCal(true);
    try {
      const res = await apiFetch<{ synced_events: number; source: string }>(
        '/api/v2/integrations/calendar/sync',
        { method: 'POST' }
      );
      showToast(`Synced ${res.synced_events} event(s) via ${res.source}`, 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Calendar sync failed', 'error');
    } finally {
      setSyncingCal(false);
    }
  };

  const handleSyncGmail = async () => {
    setSyncingGmail(true);
    try {
      await apiFetch('/api/v2/inbox/sync', { method: 'POST' });
      showToast('Gmail inbox synced', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Gmail sync failed', 'error');
    } finally {
      setSyncingGmail(false);
    }
  };

  const handleSaveImap = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingImap(true);
    try {
      await apiFetch('/api/v2/inbox/config', {
        method: 'POST',
        body: JSON.stringify({
          email: imapEmail.trim(),
          app_password: imapPassword.trim(),
        }),
      });
      setImapPassword('');
      showToast('Gmail IMAP App Password saved & synced', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'IMAP connection failed', 'error');
    } finally {
      setSavingImap(false);
    }
  };

  const handleDisconnectImap = async () => {
    try {
      await apiFetch('/api/v2/inbox/disconnect', { method: 'POST' });
      showToast('Gmail credentials cleared', 'info');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to disconnect', 'error');
    }
  };

  const handleFetchRemoteDriveFolders = async () => {
    setLoadingRemote(true);
    try {
      const res = await apiFetch<{ folders: RemoteDriveFolder[] }>(
        '/api/v2/integrations/drive/remote-folders'
      );
      setRemoteFolders(res.folders || []);
      if (!res.folders?.length) {
        showToast('No folders found in Google Drive root/shared list', 'info');
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to list Drive folders', 'error');
    } finally {
      setLoadingRemote(false);
    }
  };

  const handleAddDriveFolder = async (e: React.FormEvent) => {
    e.preventDefault();
    setAddingFolder(true);
    try {
      await apiFetch('/api/v2/integrations/drive/folders', {
        method: 'POST',
        body: JSON.stringify({
          folder_input: folderInput.trim(),
          name: folderName.trim(),
          local_subfolder: localSubfolder.trim(),
        }),
      });
      setFolderInput('');
      setFolderName('');
      setLocalSubfolder('');
      showToast('Drive folder sync rule added', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to add Drive folder', 'error');
    } finally {
      setAddingFolder(false);
    }
  };

  const handleDeleteDriveFolder = async (ruleId: string) => {
    try {
      await apiFetch(`/api/v2/integrations/drive/folders/${encodeURIComponent(ruleId)}`, {
        method: 'DELETE',
      });
      showToast('Drive folder rule removed', 'info');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to remove folder rule', 'error');
    }
  };

  const handleSyncDrive = async (ruleId?: string) => {
    setSyncingDriveId(ruleId || 'all');
    try {
      const res = await apiFetch<{ synced_files: number; errors: string[] }>(
        '/api/v2/integrations/drive/sync',
        {
          method: 'POST',
          body: JSON.stringify(ruleId ? { rule_id: ruleId } : {}),
        }
      );
      if (res.errors?.length) {
        showToast(`Synced ${res.synced_files} file(s); warnings: ${res.errors[0]}`, 'error');
      } else {
        showToast(`Synced ${res.synced_files} Drive file(s) to Vault`, 'success');
      }
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Drive sync failed', 'error');
    } finally {
      setSyncingDriveId(null);
    }
  };

  if (loading && !status) {
    return (
      <Card>
        <div className="py-10 text-center text-sm font-mono text-[var(--text-dim)]">
          Loading Google Workspace connections…
        </div>
      </Card>
    );
  }

  const folderRules = status?.drive?.folders || [];
  const hasClassWorkRule = folderRules.some(
    (r) => r.drive_folder_id === '1Co78pDlkbp7Ins1l8Mk4dhZi2yKoDB1k'
  );

  const handleQuickAddClassWork = async () => {
    setAddingFolder(true);
    try {
      await apiFetch('/api/v2/integrations/drive/folders', {
        method: 'POST',
        body: JSON.stringify({
          folder_input: 'https://drive.google.com/drive/folders/1Co78pDlkbp7Ins1l8Mk4dhZi2yKoDB1k',
          name: 'Class Work',
          local_subfolder: 'Class Work',
        }),
      });
      showToast('Added Class Work Drive sync rule', 'success');
      await loadStatus();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to add Class Work folder', 'error');
    } finally {
      setAddingFolder(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Unified Google OAuth Client Card */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <KeyRound className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Google Workspace OAuth2 Credentials
            </div>
            <p className="mt-1 text-xs text-[var(--text-dim)]">
              One read-only Google Cloud OAuth connection authorizes{' '}
              <span className="font-mono text-[var(--text)]">Calendar</span>,{' '}
              <span className="font-mono text-[var(--text)]">Gmail</span>, and{' '}
              <span className="font-mono text-[var(--text)]">Drive</span>.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {status?.oauth_connected ? (
              <Badge tone="success">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {status.account_email ? `Connected · ${status.account_email}` : 'OAuth Connected'}
              </Badge>
            ) : status?.oauth_configured ? (
              <Badge tone="primary">Client Ready</Badge>
            ) : (
              <Badge tone="neutral">Not Configured</Badge>
            )}
          </div>
        </div>

        <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="min-w-0 truncate">
            <span className="font-mono text-[var(--text-dim)] mr-2">Authorized Redirect URI:</span>
            <code className="font-mono text-[var(--sec-text-accent)]">{redirectUri}</code>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => copyText(redirectUri, 'OAuth Redirect URI')}
          >
            <Copy className="h-3.5 w-3.5" /> Copy
          </Button>
        </div>

        <form onSubmit={handleSaveOAuthClient} className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <div>
            <label
              htmlFor="google-oauth-client-id"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Google OAuth Client ID
            </label>
            <Input
              id="google-oauth-client-id"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              placeholder="xxxxxxxxxx.apps.googleusercontent.com"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
          </div>
          <div>
            <label
              htmlFor="google-oauth-client-secret"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Google OAuth Client Secret
            </label>
            <Input
              id="google-oauth-client-secret"
              type="password"
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
              placeholder={status?.oauth_configured ? 'Stored encrypted (enter to rotate)' : 'GOCSPX-…'}
              autoComplete="off"
              required
            />
          </div>
          <div className="md:col-span-2 flex flex-wrap items-center gap-2 pt-1">
            <input
              ref={credsFileRef}
              type="file"
              accept=".json,application/json"
              className="hidden"
              onChange={(e) => handleImportCredentialsFile(e.target.files)}
            />
            <Button type="submit" variant="outlined" size="sm" disabled={savingOAuth}>
              {savingOAuth ? 'Saving…' : 'Save OAuth Credentials'}
            </Button>
            <Button
              type="button"
              variant="tonal"
              size="sm"
              onClick={() => credsFileRef.current?.click()}
              disabled={savingOAuth}
            >
              <Upload className="h-3.5 w-3.5" /> Import credentials.json
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={handleConnectGoogle}
              disabled={!status?.oauth_configured}
            >
              <Link2 className="h-3.5 w-3.5" />
              {status?.oauth_connected ? 'Re-authorize Google Account' : 'Connect Google Account'}
            </Button>
            {status?.oauth_connected && (
              <>
                <Button
                  type="button"
                  variant="tonal"
                  size="sm"
                  onClick={handleSyncAllGoogle}
                  disabled={syncingAll}
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${syncingAll ? 'animate-spin' : ''}`} />
                  {syncingAll ? 'Syncing Workspace…' : 'Sync All Google'}
                </Button>
                <Button type="button" variant="danger" size="sm" onClick={handleDisconnectGoogle}>
                  <Unlink className="h-3.5 w-3.5" /> Disconnect
                </Button>
              </>
            )}
          </div>
        </form>
      </Card>

      {/* 3 Google Connection Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
        {/* 1. Google Calendar */}
        <Card className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
                <Calendar className="h-4 w-4 text-[var(--sec-text-accent)]" />
                Google Calendar
              </div>
              <p className="mt-1 text-xs text-[var(--text-dim)]">
                Import Google Calendar events into the Dashboard Timetable or subscribe externally.
              </p>
            </div>
            <Badge tone={status?.calendar.connected ? 'success' : 'neutral'}>
              {status?.calendar.connected ? 'Connected' : 'Unlinked'}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" size="sm" onClick={handleSyncCalendar} disabled={syncingCal}>
              <RefreshCw className={`h-3.5 w-3.5 ${syncingCal ? 'animate-spin' : ''}`} />
              {syncingCal ? 'Syncing…' : 'Sync Google Calendar'}
            </Button>
            <Button
              variant="outlined"
              size="sm"
              onClick={() =>
                copyText(
                  `${window.location.origin}${status?.calendar.omnidash_feed_path || '/calendar.ics'}`,
                  'OmniDash .ics feed'
                )
              }
            >
              <Copy className="h-3.5 w-3.5" /> Copy OmniDash .ics
            </Button>
          </div>

          {status?.calendar.last_synced_at && (
            <div className="text-[11px] font-time tabular text-[var(--text-dim)]">
              Last synced {status.calendar.last_synced_count} event(s) at{' '}
              {status.calendar.last_synced_at.slice(0, 19).replace('T', ' ')}
            </div>
          )}

          <form onSubmit={handleSaveCalendarIcs} className="space-y-2 pt-2 border-t border-[var(--line)]">
            <label
              htmlFor="gcal-ics-url"
              className="block text-xs font-medium text-[var(--text-muted)]"
            >
              Optional Private Google Calendar .ics URL (syncs without OAuth)
            </label>
            <div className="flex gap-2">
              <Input
                id="gcal-ics-url"
                value={icsUrl}
                onChange={(e) => setIcsUrl(e.target.value)}
                placeholder="https://calendar.google.com/calendar/ical/.../basic.ics"
                autoCorrect="off"
                autoCapitalize="none"
                spellCheck={false}
              />
              <Button type="submit" variant="outlined" size="sm" disabled={savingCal}>
                {savingCal ? 'Saving…' : 'Save'}
              </Button>
            </div>
          </form>
        </Card>

        {/* 2. Gmail */}
        <Card className="space-y-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
                <Mail className="h-4 w-4 text-[var(--sec-text-accent)]" />
                Gmail
              </div>
              <p className="mt-1 text-xs text-[var(--text-dim)]">
                Scans unread course announcements and deadlines into the Dashboard Inbox queue.
              </p>
            </div>
            <Badge tone={status?.gmail.connected ? 'success' : 'neutral'}>
              {status?.gmail.connected
                ? `Active (${status.gmail.mode.toUpperCase()})`
                : 'Unlinked'}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button variant="primary" size="sm" onClick={handleSyncGmail} disabled={syncingGmail}>
              <RefreshCw className={`h-3.5 w-3.5 ${syncingGmail ? 'animate-spin' : ''}`} />
              {syncingGmail ? 'Syncing…' : 'Sync Gmail Now'}
            </Button>
            {status?.gmail.email_address && (
              <span className="text-xs font-mono text-[var(--text-dim)]">
                {status.gmail.email_address}
              </span>
            )}
          </div>

          <form onSubmit={handleSaveImap} className="space-y-2.5 pt-2 border-t border-[var(--line)]">
            <div className="text-xs font-medium text-[var(--text-muted)]">
              Alternative: Gmail App Password (IMAP SSL)
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <div>
                <label htmlFor="gmail-imap-email" className="sr-only">
                  Gmail Address
                </label>
                <Input
                  id="gmail-imap-email"
                  type="email"
                  value={imapEmail}
                  onChange={(e) => setImapEmail(e.target.value)}
                  placeholder="you@gmail.com"
                  autoComplete="email"
                  required
                />
              </div>
              <div>
                <label htmlFor="gmail-imap-password" className="sr-only">
                  Gmail App Password
                </label>
                <Input
                  id="gmail-imap-password"
                  type="password"
                  value={imapPassword}
                  onChange={(e) => setImapPassword(e.target.value)}
                  placeholder="16-char App Password"
                  autoComplete="off"
                  required
                />
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Button type="submit" variant="outlined" size="sm" disabled={savingImap}>
                {savingImap ? 'Verifying…' : 'Save & Test IMAP'}
              </Button>
              {status?.gmail.connected && status.gmail.mode === 'imap' && (
                <Button type="button" variant="danger" size="sm" onClick={handleDisconnectImap}>
                  Disconnect IMAP
                </Button>
              )}
            </div>
          </form>
        </Card>
      </div>

      {/* 3. Google Drive (Selective Folders) */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <HardDrive className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Google Drive · Specific Folder Sync
            </div>
            <p className="mt-1 text-xs text-[var(--text-dim)]">
              Choose individual Google Drive folders and map each one into a safe Vault subfolder
              (recursively syncs nested semester &amp; course folders). Google Docs, Sheets, and
              Slides export cleanly as PDF/CSV.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {!hasClassWorkRule && (
              <Button
                variant="tonal"
                size="sm"
                onClick={handleQuickAddClassWork}
                disabled={addingFolder}
              >
                <Plus className="h-3.5 w-3.5" />
                Add Class Work
              </Button>
            )}
            {status?.drive.connected && (
              <Button
                variant="outlined"
                size="sm"
                onClick={handleFetchRemoteDriveFolders}
                disabled={loadingRemote}
              >
                <FolderSync className="h-3.5 w-3.5" />
                {loadingRemote ? 'Scanning Drive…' : 'Browse Drive Folders'}
              </Button>
            )}
            <Button
              variant="primary"
              size="sm"
              onClick={() => handleSyncDrive()}
              disabled={syncingDriveId !== null || folderRules.length === 0}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${syncingDriveId === 'all' ? 'animate-spin' : ''}`}
              />
              {syncingDriveId === 'all' ? 'Syncing…' : 'Sync All Folders'}
            </Button>
          </div>
        </div>

        {remoteFolders.length > 0 && (
          <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] p-3 space-y-2">
            <div className="text-[11px] font-mono uppercase tracking-wider text-[var(--text-dim)]">
              Click a Drive folder to prefill mapping
            </div>
            <div className="flex flex-wrap gap-1.5">
              {remoteFolders.map((rf) => (
                <button
                  key={rf.id}
                  type="button"
                  onClick={() => {
                    setFolderInput(rf.id);
                    setFolderName(rf.name);
                    setLocalSubfolder((prev) => prev || rf.name.replace(/[^\w\-/ ]+/g, '').trim());
                  }}
                  className="rounded-md border border-[var(--line-hi)] bg-[var(--surface-2)] hover:border-[var(--sec-border)] px-2.5 py-1 text-xs text-[var(--text)] cursor-pointer transition-colors"
                >
                  {rf.name}
                </button>
              ))}
            </div>
          </div>
        )}

        <form
          onSubmit={handleAddDriveFolder}
          className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
        >
          <div className="md:col-span-5">
            <label
              htmlFor="drive-folder-input"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Drive Folder URL or Folder ID
            </label>
            <Input
              id="drive-folder-input"
              value={folderInput}
              onChange={(e) => setFolderInput(e.target.value)}
              placeholder="https://drive.google.com/drive/folders/1AbC..."
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              required
            />
          </div>
          <div className="md:col-span-3">
            <label
              htmlFor="drive-folder-name"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Label (Optional)
            </label>
            <Input
              id="drive-folder-name"
              value={folderName}
              onChange={(e) => setFolderName(e.target.value)}
              placeholder="Course Notes"
            />
          </div>
          <div className="md:col-span-3">
            <label
              htmlFor="drive-local-subfolder"
              className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
            >
              Vault Target Folder
            </label>
            <Input
              id="drive-local-subfolder"
              value={localSubfolder}
              onChange={(e) => setLocalSubfolder(e.target.value)}
              placeholder="Academic/Notes (blank = root)"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
            />
          </div>
          <div className="md:col-span-1">
            <Button
              type="submit"
              variant="primary"
              size="md"
              className="w-full"
              disabled={addingFolder}
              title="Add Drive folder mapping"
            >
              <Plus className="h-4 w-4" />
            </Button>
          </div>
        </form>

        {folderRules.length === 0 ? (
          <div className="rounded-md bg-[var(--bg)] border border-dashed border-[var(--line)] px-4 py-6 text-center text-xs font-mono text-[var(--text-dim)]">
            No Google Drive folders mapped yet. Add a folder URL or ID above to sync only what you
            need into Vault.
          </div>
        ) : (
          <div className="divide-y divide-[var(--line)] rounded-md border border-[var(--line)] bg-[var(--bg)] overflow-hidden">
            {folderRules.map((rule) => (
              <div
                key={rule.id}
                className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
              >
                <div className="min-w-0 space-y-0.5">
                  <div className="font-semibold text-[var(--text)] truncate">{rule.name}</div>
                  <div className="font-mono text-[11px] text-[var(--text-dim)] truncate">
                    Drive ID: {rule.drive_folder_id} → Vault:{' '}
                    <span className="text-[var(--sec-text-accent)]">
                      /{rule.local_subfolder || '(root)'}
                    </span>
                    {typeof rule.last_synced_count === 'number' && rule.last_synced_at
                      ? <span className="font-time tabular">{` · ${rule.last_synced_count} file(s)`}</span>
                      : ''}
                  </div>
                  {rule.last_error && (
                    <div className="font-mono text-[11px] text-[var(--danger)]">
                      {rule.last_error}
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <Button
                    variant="outlined"
                    size="sm"
                    onClick={() => handleSyncDrive(rule.id)}
                    disabled={syncingDriveId !== null}
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${syncingDriveId === rule.id ? 'animate-spin' : ''}`}
                    />
                    Sync
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDeleteDriveFolder(rule.id)}
                    aria-label={`Remove ${rule.name}`}
                    className="hover:text-[var(--danger)]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};
