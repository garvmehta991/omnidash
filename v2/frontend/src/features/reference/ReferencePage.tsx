import React, { useCallback, useEffect, useState } from 'react';
import { Calendar, Copy, Keyboard, Save, Settings, Terminal } from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { ConfigData } from '../../lib/types';
import { Button, Card, Input } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

export const ReferencePage: React.FC = () => {
  const { showToast } = useToast();
  const [cfg, setCfg] = useState<ConfigData>({});
  const [saving, setSaving] = useState(false);

  const loadConfig = useCallback(async () => {
    try {
      const res = await apiFetch<{ config?: ConfigData }>('/api/v2/config');
      if (res.config) setCfg(res.config);
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  const handleSaveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      await apiFetch('/api/v2/config', {
        method: 'POST',
        body: JSON.stringify({
          display_name: cfg.display_name,
          batch: cfg.batch,
          target_role: cfg.target_role,
          intern_target_title: cfg.intern_target_title,
          intern_target_date: cfg.intern_target_date,
          refresh_interval_seconds: Number(cfg.refresh_interval_seconds || 600),
        }),
      });
      showToast('Workspace settings saved', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Save failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  const copyIcs = async () => {
    const url = `${window.location.origin}/calendar.ics`;
    try {
      await navigator.clipboard.writeText(url);
      showToast('Calendar feed URL copied', 'success');
    } catch {
      showToast(url, 'info');
    }
  };

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-6 space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[var(--text)]">
          Help &amp; Workspace Settings
        </h1>
        <p className="mt-1 text-sm text-[var(--text-dim)]">
          Configure personal workspace metadata, calendar feeds, and keyboard workflows.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        {/* Settings Form */}
        <Card className="space-y-4">
          <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
            <Settings className="h-4 w-4 text-[var(--sec-text-accent)]" />
            Workspace Configuration
          </div>

          <form onSubmit={handleSaveSettings} className="space-y-3.5">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                  Display Name
                </label>
                <Input
                  value={cfg.display_name || ''}
                  onChange={(e) => setCfg({ ...cfg, display_name: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">Batch</label>
                <Input
                  value={cfg.batch || ''}
                  onChange={(e) => setCfg({ ...cfg, batch: e.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">Target Role</label>
              <Input
                value={cfg.target_role || ''}
                onChange={(e) => setCfg({ ...cfg, target_role: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                  Milestone Label
                </label>
                <Input
                  value={cfg.intern_target_title || ''}
                  onChange={(e) => setCfg({ ...cfg, intern_target_title: e.target.value })}
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                  Milestone Date
                </label>
                <Input
                  value={cfg.intern_target_date || ''}
                  onChange={(e) => setCfg({ ...cfg, intern_target_date: e.target.value })}
                />
              </div>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Background Refresh Interval (seconds, min 60)
              </label>
              <Input
                type="number"
                min={60}
                max={86400}
                value={cfg.refresh_interval_seconds ?? 600}
                onChange={(e) =>
                  setCfg({
                    ...cfg,
                    refresh_interval_seconds: Number(e.target.value || 600),
                  })
                }
              />
            </div>

            <div className="pt-2">
              <Button type="submit" variant="primary" size="md" disabled={saving}>
                <Save className="h-4 w-4" />
                {saving ? 'Saving…' : 'Save Settings'}
              </Button>
            </div>
          </form>
        </Card>

        {/* Guides & Shortcuts */}
        <div className="space-y-6">
          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
                <Calendar className="h-4 w-4 text-[var(--ok)]" />
                Calendar Subscription
              </div>
              <Button variant="tonal" size="sm" onClick={copyIcs}>
                <Copy className="h-3.5 w-3.5" /> Copy .ics URL
              </Button>
            </div>
            <p className="text-xs text-[var(--text-muted)] leading-relaxed">
              Subscribe any RFC 5545 calendar app (Google Calendar, Apple Calendar, Thunderbird) to{' '}
              <code className="rounded bg-[var(--bg)] px-1.5 py-0.5 font-mono text-[var(--sec-text-accent)]">
                /calendar.ics
              </code>
              .
            </p>
          </Card>

          <Card className="space-y-3">
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <Terminal className="h-4 w-4 text-[var(--warn)]" />
              Quick Capture Syntax
            </div>
            <div className="space-y-2 text-xs text-[var(--text-muted)]">
              <div className="rounded-xl bg-[var(--bg)] border border-[var(--line)] p-3">
                <code className="font-mono text-[var(--sec-text-accent)]">dl: OS Lab due Fri 23:59</code>
                <p className="mt-1 text-[var(--text-dim)]">Creates a deadline directly in your task list.</p>
              </div>
              <div className="rounded-xl bg-[var(--bg)] border border-[var(--line)] p-3">
                <code className="font-mono text-[var(--sec-text-accent)]">note: Review DP bitmask trick</code>
                <p className="mt-1 text-[var(--text-dim)]">Saves a scratchpad note on the Home Tasks tab.</p>
              </div>
            </div>
          </Card>

          <Card className="space-y-3">
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <Keyboard className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Essential Shortcuts
            </div>
            <div className="grid grid-cols-2 gap-2 text-xs">
              {[
                ['Search / Palette', 'Ctrl + K'],
                ['Daily Rituals', 'r'],
                ['Home / Profile / Arena / Vault', 'Alt + 1..4'],
                ['Help / Shortcuts', '?'],
                ['Arena Timer Start/Pause', 'Space'],
                ['Arena Zen Mode', 'Z'],
              ].map(([label, keys]) => (
                <div
                  key={label}
                  className="flex items-center justify-between gap-2 rounded-xl bg-[var(--bg)] border border-[var(--line)] px-3 py-2"
                >
                  <span className="text-[var(--text-muted)] truncate">{label}</span>
                  <kbd className="font-mono text-[var(--sec-text-accent)] shrink-0">{keys}</kbd>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
};
