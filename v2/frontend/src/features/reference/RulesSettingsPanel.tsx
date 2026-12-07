import React, { useCallback, useEffect, useState } from 'react';
import { Filter, Plus, RotateCcw, Save, Tag, Trash2 } from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { CourseMap } from '../../lib/types';
import { Button, Card, Input, Select, WorkspaceSkeleton } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

interface EmailTriageRules {
  event_keywords: string[];
  noise_triggers: string[];
  noise_sender_domains: string[];
  category_rules: Record<string, string[]>;
}

const DEFAULT_TRIAGE: EmailTriageRules = {
  event_keywords: [],
  noise_triggers: [],
  noise_sender_domains: [],
  category_rules: { exam: [], assignment: [], career: [], contest: [] },
};

function parseCsvLines(text: string): string[] {
  return text
    .split(/[\n,]/)
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);
}

export const RulesSettingsPanel: React.FC = () => {
  const { showToast } = useToast();
  const [loading, setLoading] = useState(true);
  const [savingAliases, setSavingAliases] = useState(false);
  const [savingTriage, setSavingTriage] = useState(false);

  const [courses, setCourses] = useState<CourseMap>({});
  const [aliases, setAliases] = useState<Array<{ alias: string; code: string }>>([]);
  const [newAlias, setNewAlias] = useState('');
  const [newCode, setNewCode] = useState('');

  const [triage, setTriage] = useState<EmailTriageRules>(DEFAULT_TRIAGE);
  const [eventKwText, setEventKwText] = useState('');
  const [noiseTriggersText, setNoiseTriggersText] = useState('');
  const [noiseDomainsText, setNoiseDomainsText] = useState('');
  const [catText, setCatText] = useState<Record<string, string>>({
    exam: '',
    assignment: '',
    career: '',
    contest: '',
  });

  const applyTriageState = (rules: EmailTriageRules) => {
    setTriage(rules);
    setEventKwText((rules.event_keywords || []).join(', '));
    setNoiseTriggersText((rules.noise_triggers || []).join('\n'));
    setNoiseDomainsText((rules.noise_sender_domains || []).join('\n'));
    setCatText({
      exam: (rules.category_rules?.exam || []).join(', '),
      assignment: (rules.category_rules?.assignment || []).join(', '),
      career: (rules.category_rules?.career || []).join(', '),
      contest: (rules.category_rules?.contest || []).join(', '),
    });
  };

  const loadRules = useCallback(async () => {
    try {
      const [rulesRes, coursesRes] = await Promise.all([
        apiFetch<{
          course_aliases?: Record<string, string>;
          email_triage_rules?: EmailTriageRules;
        }>('/api/v2/rules'),
        apiFetch<{ courses?: CourseMap }>('/api/v2/courses').catch(() => ({ courses: {} })),
      ]);
      const courseMap = coursesRes.courses || {};
      setCourses(courseMap);
      const firstCode = Object.keys(courseMap)[0] || '';
      setNewCode((prev) => prev || firstCode);

      const aliasRows = Object.entries(rulesRes.course_aliases || {})
        .map(([alias, code]) => ({ alias, code }))
        .sort((a, b) => a.code.localeCompare(b.code) || a.alias.localeCompare(b.alias));
      setAliases(aliasRows);

      if (rulesRes.email_triage_rules) {
        applyTriageState(rulesRes.email_triage_rules);
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load parser rules', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  const handleAddAliasRow = (e: React.FormEvent) => {
    e.preventDefault();
    const a = newAlias.trim().toLowerCase();
    const c = newCode.trim().toUpperCase();
    if (!a || !c) return;
    setAliases((prev) => {
      const filtered = prev.filter((row) => row.alias !== a);
      return [...filtered, { alias: a, code: c }];
    });
    setNewAlias('');
  };

  const handleSaveAliases = async () => {
    setSavingAliases(true);
    try {
      const payload: Record<string, string> = {};
      for (const row of aliases) {
        const a = row.alias.trim().toLowerCase();
        const c = row.code.trim().toUpperCase();
        if (a && c) payload[a] = c;
      }
      await apiFetch('/api/v2/rules/course-aliases', {
        method: 'PUT',
        body: JSON.stringify({ aliases: payload }),
      });
      showToast('Course aliases saved to DB', 'success');
      await loadRules();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save aliases', 'error');
    } finally {
      setSavingAliases(false);
    }
  };

  const handleSaveTriage = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingTriage(true);
    try {
      const body: EmailTriageRules = {
        event_keywords: parseCsvLines(eventKwText),
        noise_triggers: parseCsvLines(noiseTriggersText),
        noise_sender_domains: parseCsvLines(noiseDomainsText),
        category_rules: {
          exam: parseCsvLines(catText.exam),
          assignment: parseCsvLines(catText.assignment),
          career: parseCsvLines(catText.career),
          contest: parseCsvLines(catText.contest),
        },
      };
      const res = await apiFetch<{ email_triage_rules?: EmailTriageRules }>(
        '/api/v2/rules/email-triage',
        {
          method: 'PUT',
          body: JSON.stringify(body),
        }
      );
      if (res.email_triage_rules) applyTriageState(res.email_triage_rules);
      showToast('Email triage rules saved to DB', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to save email rules', 'error');
    } finally {
      setSavingTriage(false);
    }
  };

  const handleReset = async (target: 'aliases' | 'triage') => {
    try {
      await apiFetch('/api/v2/rules/reset', {
        method: 'POST',
        body: JSON.stringify({ target }),
      });
      showToast('Restored default rules', 'info');
      await loadRules();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Reset failed', 'error');
    }
  };

  if (loading) {
    return (
      <Card>
        <WorkspaceSkeleton label="Loading parser & email triage rules…" rows={4} />
      </Card>
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
      {/* Course Aliases Table */}
      <Card className="lg:col-span-5 space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <Tag className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Course Aliases
            </div>
            <p className="mt-1 text-xs text-[var(--text-dim)]">
              Used by Quick Capture &amp; Inbox Email Parser to map shorthand keywords to course codes.
            </p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => handleReset('aliases')}
            title="Reset default aliases"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
        </div>

        <form onSubmit={handleAddAliasRow} className="flex items-center gap-2">
          <Input
            value={newAlias}
            onChange={(e) => setNewAlias(e.target.value)}
            placeholder="Alias (e.g. daa, crypto)"
            className="flex-1"
          />
          {Object.keys(courses).length > 0 ? (
            <Select
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              className="w-36 shrink-0"
            >
              {Object.keys(courses).map((code) => (
                <option key={code} value={code}>
                  {code}
                </option>
              ))}
            </Select>
          ) : (
            <Input
              value={newCode}
              onChange={(e) => setNewCode(e.target.value)}
              placeholder="CSC-203"
              className="w-28 shrink-0"
            />
          )}
          <Button type="submit" variant="tonal" size="md" aria-label="Add course alias">
            <Plus className="h-3.5 w-3.5" />
          </Button>
        </form>

        <div className="max-h-[360px] overflow-y-auto overscroll-contain border border-[var(--line)] rounded-md divide-y divide-[var(--line)]">
          {aliases.length === 0 ? (
            <div className="p-4 text-center text-xs text-[var(--text-dim)]">No course aliases configured.</div>
          ) : (
            aliases.map((row) => (
              <div
                key={row.alias}
                className="flex items-center justify-between gap-2 px-3 py-2 text-xs"
              >
                <span className="font-mono text-[var(--text)] truncate">{row.alias}</span>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="rounded bg-[var(--surface-2)] border border-[var(--line)] px-2 py-0.5 font-mono text-[11px] text-[var(--sec-text-accent)]">
                    {row.code}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setAliases((prev) => prev.filter((item) => item.alias !== row.alias))
                    }
                    className="rounded p-1 text-[var(--text-dim)] hover:text-[var(--danger)] cursor-pointer"
                    title={`Remove ${row.alias}`}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        <div className="flex justify-end">
          <Button variant="primary" size="sm" onClick={handleSaveAliases} disabled={savingAliases}>
            <Save className="h-3.5 w-3.5" />
            {savingAliases ? 'Saving…' : 'Save Aliases'}
          </Button>
        </div>
      </Card>

      {/* Email Triage Rules */}
      <Card className="lg:col-span-7 space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="flex items-center gap-2 text-base font-semibold text-[var(--text)]">
              <Filter className="h-4 w-4 text-[var(--sec-text-accent)]" />
              Email Triage Rules
            </div>
            <p className="mt-1 text-xs text-[var(--text-dim)]">
              Controls Gmail/IMAP query matching, spam filtering, and auto-categorization (comma or
              newline separated).
            </p>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => handleReset('triage')}
            title="Reset default triage rules"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </Button>
        </div>

        <form onSubmit={handleSaveTriage} className="space-y-3.5">
          <div>
            <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
              Event Trigger Keywords ({triage.event_keywords.length})
            </label>
            <textarea
              rows={3}
              value={eventKwText}
              onChange={(e) => setEventKwText(e.target.value)}
              className="w-full rounded-md bg-[var(--bg)] border border-[var(--line)] focus:border-[var(--sec-border)] px-3 py-2 font-mono text-xs text-[var(--text)] focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Noise Ignore Phrases (one per line)
              </label>
              <textarea
                rows={4}
                value={noiseTriggersText}
                onChange={(e) => setNoiseTriggersText(e.target.value)}
                className="w-full rounded-md bg-[var(--bg)] border border-[var(--line)] focus:border-[var(--sec-border)] px-3 py-2 font-mono text-xs text-[var(--text)] focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[var(--text-muted)]">
                Ignored Sender Domains / Emails
              </label>
              <textarea
                rows={4}
                value={noiseDomainsText}
                onChange={(e) => setNoiseDomainsText(e.target.value)}
                className="w-full rounded-md bg-[var(--bg)] border border-[var(--line)] focus:border-[var(--sec-border)] px-3 py-2 font-mono text-xs text-[var(--text)] focus:outline-none"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            {(['exam', 'assignment', 'career', 'contest'] as const).map((cat) => (
              <div key={cat}>
                <label className="mb-1 block font-mono text-[11px] uppercase tracking-wider text-[var(--sec-text-accent)]">
                  Category: {cat}
                </label>
                <Input
                  value={catText[cat] || ''}
                  onChange={(e) => setCatText((prev) => ({ ...prev, [cat]: e.target.value }))}
                  className="font-mono text-xs"
                />
              </div>
            ))}
          </div>

          <div className="flex justify-end pt-1">
            <Button type="submit" variant="primary" size="sm" disabled={savingTriage}>
              <Save className="h-3.5 w-3.5" />
              {savingTriage ? 'Saving…' : 'Save Triage Rules'}
            </Button>
          </div>
        </form>
      </Card>
    </div>
  );
};
