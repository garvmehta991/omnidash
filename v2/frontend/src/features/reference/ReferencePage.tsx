import React, { useCallback, useEffect, useState } from 'react';
import { Calendar, Copy, Filter, Keyboard, Link2, Save, Settings, Terminal } from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { ConfigData } from '../../lib/types';
import { Button, Card, Input, PillTabs } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { GoogleConnectionsPanel } from './GoogleConnectionsPanel';
import { RulesSettingsPanel } from './RulesSettingsPanel';

type ReferenceTab = 'connections' | 'settings' | 'rules' | 'guide';

export const ReferencePage: React.FC<{
  initialTab?: string | null;
  onClearInitialTab?: () => void;
}> = ({ initialTab, onClearInitialTab }) => {
  const { showToast } = useToast();
  const [cfg, setCfg] = useState<ConfigData>({});
  const [saving, setSaving] = useState(false);
  const [tab, setTab] = useState<ReferenceTab>(() => {
    if (
      initialTab === 'connections' ||
      initialTab === 'settings' ||
      initialTab === 'rules' ||
      initialTab === 'guide'
    ) {
      return initialTab;
    }
    const q = new URLSearchParams(window.location.search).get('tab');
    return q === 'settings' || q === 'rules' || q === 'guide' ? q : 'connections';
  });

  useEffect(() => {
    if (
      initialTab === 'connections' ||
      initialTab === 'settings' ||
      initialTab === 'rules' ||
      initialTab === 'guide'
    ) {
      setTab(initialTab);
      onClearInitialTab?.();
    }
  }, [initialTab, onClearInitialTab]);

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

  const handleTabChange = (next: ReferenceTab) => {
    setTab(next);
    const params = new URLSearchParams(window.location.search);
    params.set('tab', next);
    window.history.replaceState({}, '', `/reference?${params.toString()}`);
  };

  return (
    <div className="mx-auto max-w-[1200px] px-4 sm:px-6 py-6 space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text)]">
            Connections, Settings &amp; Guide
          </h1>
          <p className="mt-1 text-sm text-[var(--text-dim)]">
            Google Calendar, Gmail &amp; selective Drive folder sync alongside workspace configuration.
          </p>
        </div>

        <PillTabs
          value={tab}
          onChange={handleTabChange}
          options={[
            {
              id: 'connections',
              label: 'Google Connections',
              icon: <Link2 className="h-3.5 w-3.5" />,
            },
            {
              id: 'settings',
              label: 'Workspace Settings',
              icon: <Settings className="h-3.5 w-3.5" />,
            },
            {
              id: 'rules',
              label: 'Parser & Triage Rules',
              icon: <Filter className="h-3.5 w-3.5" />,
            },
            {
              id: 'guide',
              label: 'Guide & Shortcuts',
              icon: <Keyboard className="h-3.5 w-3.5" />,
            },
          ]}
        />
      </div>

      {tab === 'connections' && (
        <div role="tabpanel" aria-label="Google Connections">
          <GoogleConnectionsPanel />
        </div>
      )}

      {tab === 'rules' && (
        <div role="tabpanel" aria-label="Parser & Triage Rules">
          <RulesSettingsPanel />
        </div>
      )}

      {tab === 'settings' && (
        <div role="tabpanel" aria-label="Workspace Settings">
          <Card className="space-y-4 max-w-2xl">
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <Settings className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Workspace Configuration
            </div>

            <form onSubmit={handleSaveSettings} className="space-y-3.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label
                    htmlFor="ref-display-name"
                    className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
                  >
                    Display Name
                  </label>
                  <Input
                    id="ref-display-name"
                    value={cfg.display_name || ''}
                    onChange={(e) => setCfg({ ...cfg, display_name: e.target.value })}
                  />
                </div>
                <div>
                  <label
                    htmlFor="ref-batch"
                    className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
                  >
                    Batch
                  </label>
                  <Input
                    id="ref-batch"
                    value={cfg.batch || ''}
                    onChange={(e) => setCfg({ ...cfg, batch: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="ref-target-role"
                  className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
                >
                  Target Role
                </label>
                <Input
                  id="ref-target-role"
                  value={cfg.target_role || ''}
                  onChange={(e) => setCfg({ ...cfg, target_role: e.target.value })}
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-[minmax(0,2fr)_minmax(140px,1fr)] gap-3">
                <div>
                  <label
                    htmlFor="ref-milestone-label"
                    className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
                  >
                    Milestone Label
                  </label>
                  <Input
                    id="ref-milestone-label"
                    value={cfg.intern_target_title || ''}
                    onChange={(e) => setCfg({ ...cfg, intern_target_title: e.target.value })}
                  />
                </div>
                <div>
                  <label
                    htmlFor="ref-milestone-date"
                    className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
                  >
                    Milestone Date
                  </label>
                  <Input
                    id="ref-milestone-date"
                    className="font-time tabular"
                    value={cfg.intern_target_date || ''}
                    onChange={(e) => setCfg({ ...cfg, intern_target_date: e.target.value })}
                  />
                </div>
              </div>

              <div>
                <label
                  htmlFor="ref-refresh-interval"
                  className="mb-1 block text-xs font-medium text-[var(--text-muted)]"
                >
                  Background Refresh Interval (seconds, min 60)
                </label>
                <Input
                  id="ref-refresh-interval"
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
        </div>
      )}

      {tab === 'guide' && (
        <div role="tabpanel" aria-label="Guide & Shortcuts" className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
          <Card className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
                <Calendar className="h-4 w-4 text-[var(--ok)]" />
                Outbound Calendar Subscription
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
              <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] p-3">
                <code className="font-mono text-[var(--sec-text-accent)]">dl: OS Lab due Fri 23:59</code>
                <p className="mt-1 text-[var(--text-dim)]">Creates a deadline directly in your task list.</p>
              </div>
              <div className="rounded-md bg-[var(--bg)] border border-[var(--line)] p-3">
                <code className="font-mono text-[var(--sec-text-accent)]">note: Review DP bitmask trick</code>
                <p className="mt-1 text-[var(--text-dim)]">Saves a scratchpad note on the Dashboard Tasks tab.</p>
              </div>
            </div>
          </Card>

          <Card className="lg:col-span-2 space-y-3">
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <Keyboard className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Essential Shortcuts
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 text-xs">
              {[
                ['Search / Palette', 'Ctrl + K'],
                ['Switch Tabs (Prev / Next)', '[ / ]'],
                ['Daily Rituals', 'r'],
                ['Dashboard / Profile / Arena / Vault', 'Alt + 1..4'],
                ['Connections & Settings', 'Alt + 5'],
                ['Help / Shortcuts', '?'],
                ['Arena Timer Start/Pause', 'Space'],
                ['Arena Zen Mode', 'Z'],
              ].map(([label, keys]) => (
                <div
                  key={label}
                  className="flex items-center justify-between gap-2 rounded-md bg-[var(--bg)] border border-[var(--line)] px-3 py-2"
                >
                  <span className="text-[var(--text-muted)] truncate">{label}</span>
                  <kbd className="font-mono text-[var(--sec-text-accent)] shrink-0">{keys}</kbd>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}
    </div>
  );
};
