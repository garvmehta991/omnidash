import React, { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  ExternalLink,
  FolderOpen,
  GitBranch,
  Pin,
  Plus,
  RefreshCw,
  Trash2,
  Edit3,
  Globe,
} from 'lucide-react';
import { WorkspacePreviewModal } from '../vault/WorkspacePreviewModal';
import { apiFetch, isSafeHttpUrl } from '../../lib/api';
import { ProjectItem } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Select,
  StatusDot,
  Textarea,
  WorkspaceSkeleton,
} from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';

const STATUS_BADGE: Record<string, { tone: 'success' | 'warning' | 'danger' | 'neutral'; label: string }> = {
  online: { tone: 'success', label: 'Online' },
  degraded: { tone: 'warning', label: 'Degraded' },
  offline: { tone: 'danger', label: 'Offline' },
  unknown: { tone: 'neutral', label: 'Unchecked' },
};

export const ProjectsPanel: React.FC = () => {
  const { showToast } = useToast();
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [probingAll, setProbingAll] = useState(false);
  const [probingId, setProbingId] = useState<string | null>(null);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ProjectItem | null>(null);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [url, setUrl] = useState('');
  const [healthUrl, setHealthUrl] = useState('');
  const [repoUrl, setRepoUrl] = useState('');
  const [vaultPath, setVaultPath] = useState('');
  const [category, setCategory] = useState('web');
  const [techStack, setTechStack] = useState('');
  const [isPinned, setIsPinned] = useState(false);
  const [saving, setSaving] = useState(false);
  const [workspaceProject, setWorkspaceProject] = useState<ProjectItem | null>(null);

  const fetchProjects = useCallback(async () => {
    try {
      const res = await apiFetch<{ projects?: ProjectItem[] }>('/api/v2/projects');
      setProjects(Array.isArray(res.projects) ? res.projects : []);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load projects', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  const openCreate = () => {
    setEditing(null);
    setName('');
    setDescription('');
    setUrl('');
    setHealthUrl('');
    setRepoUrl('');
    setVaultPath('');
    setCategory('web');
    setTechStack('');
    setIsPinned(false);
    setModalOpen(true);
  };

  const openEdit = (p: ProjectItem) => {
    setEditing(p);
    setName(p.name);
    setDescription(p.description || '');
    setUrl(p.url);
    setHealthUrl(p.health_url || '');
    setRepoUrl(p.repo_url || '');
    setVaultPath(p.vault_path || '');
    setCategory(p.category || 'web');
    setTechStack((p.tech_stack || []).join(', '));
    setIsPinned(Boolean(p.is_pinned));
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !url.trim()) return;
    setSaving(true);
    try {
      const payload = {
        name: name.trim(),
        description: description.trim(),
        url: url.trim(),
        health_url: healthUrl.trim() || null,
        repo_url: repoUrl.trim() || null,
        vault_path: vaultPath.trim() || null,
        category,
        tech_stack: techStack
          .split(',')
          .map((t) => t.trim())
          .filter(Boolean),
        is_pinned: isPinned,
      };
      if (editing) {
        await apiFetch(`/api/v2/projects/${encodeURIComponent(editing.id)}`, {
          method: 'PATCH',
          body: JSON.stringify(payload),
        });
        showToast('Project updated', 'success');
      } else {
        await apiFetch('/api/v2/projects', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Project added', 'success');
      }
      setModalOpen(false);
      await fetchProjects();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Save failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (p: ProjectItem) => {
    try {
      await apiFetch(`/api/v2/projects/${encodeURIComponent(p.id)}`, {
        method: 'DELETE',
      });
      showToast(`Deleted ${p.name}`, 'info');
      await fetchProjects();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  const handleProbeAll = async () => {
    setProbingAll(true);
    try {
      const res = await apiFetch<{ projects?: ProjectItem[] }>(
        '/api/v2/projects/check-status',
        { method: 'POST' }
      );
      if (res.projects) setProjects(res.projects);
      showToast('Health check complete', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Probe failed', 'error');
    } finally {
      setProbingAll(false);
    }
  };

  const handleProbeOne = async (p: ProjectItem) => {
    setProbingId(p.id);
    try {
      const res = await apiFetch<{ project?: ProjectItem }>(
        `/api/v2/projects/${encodeURIComponent(p.id)}/check-status`,
        { method: 'POST' }
      );
      if (res.project) {
        setProjects((prev) => prev.map((item) => (item.id === p.id ? res.project! : item)));
      }
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Check failed', 'error');
    } finally {
      setProbingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-[var(--text)]">Monitored Projects</h2>
          <p className="text-xs text-[var(--text-dim)]">
            Live services and repositories with SSRF-protected reachability probes
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="outlined"
            size="sm"
            onClick={handleProbeAll}
            disabled={probingAll || projects.length === 0}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${probingAll ? 'animate-spin' : ''}`} />
            Check All
          </Button>
          <Button variant="primary" size="sm" onClick={openCreate}>
            <Plus className="h-3.5 w-3.5" />
            Add Project
          </Button>
        </div>
      </div>

      {loading ? (
        <Card>
          <WorkspaceSkeleton label="Loading projects…" rows={3} />
        </Card>
      ) : projects.length === 0 ? (
        <Card>
          <EmptyState
            icon={<Globe className="h-5 w-5" />}
            title="No projects configured"
            description="Add your hosted services, dashboards, or repositories to monitor uptime."
            action={
              <Button variant="primary" size="sm" onClick={openCreate}>
                <Plus className="h-3.5 w-3.5" /> Add first project
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {projects.map((p) => {
            const st = STATUS_BADGE[p.last_status] || STATUS_BADGE.unknown;
            return (
              <Card key={p.id} className="flex flex-col justify-between gap-4">
                <div className="space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="text-base font-semibold text-[var(--text)] truncate">
                          {p.name}
                        </h3>
                        {p.is_pinned && <Pin className="h-3.5 w-3.5 text-[var(--sec-text-accent)] shrink-0" />}
                      </div>
                      <span className="text-xs text-[var(--text-dim)] capitalize">{p.category}</span>
                    </div>
                    <Badge tone={st.tone}>
                      <StatusDot
                        status={
                          p.last_status === 'online'
                            ? 'online'
                            : p.last_status === 'degraded'
                              ? 'warn'
                              : p.last_status === 'offline'
                                ? 'danger'
                                : 'idle'
                        }
                        pulse={p.last_status === 'online'}
                      />
                      {st.label}
                      {typeof p.last_latency_ms === 'number' && p.last_status !== 'unknown'
                        ? ` · ${p.last_latency_ms}ms`
                        : ''}
                    </Badge>
                  </div>

                  {p.description && (
                    <p className="text-xs text-[var(--text-muted)] line-clamp-2">{p.description}</p>
                  )}

                  {p.tech_stack && p.tech_stack.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {p.tech_stack.map((tech) => (
                        <span
                          key={tech}
                          className="rounded-md bg-[var(--surface-2)] border border-[var(--line)] px-2 py-0.5 text-[11px] font-mono text-[var(--text-muted)]"
                        >
                          {tech}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="flex items-center justify-between gap-2 pt-3 border-t border-[var(--line)]">
                  <div className="flex items-center gap-2">
                    {isSafeHttpUrl(p.url) && (
                      <a
                        href={p.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-full bg-[var(--sec-soft)] px-3 py-1 text-xs font-medium text-[var(--sec-text-accent)] hover:bg-[var(--sec-soft)]"
                      >
                        Visit <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                    {isSafeHttpUrl(p.repo_url) && (
                      <a
                        href={p.repo_url!}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                        title="Repository"
                      >
                        <GitBranch className="h-3.5 w-3.5" />
                      </a>
                    )}
                    <button
                      type="button"
                      onClick={() => setWorkspaceProject(p)}
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium cursor-pointer transition-colors ${
                        p.vault_path
                          ? 'bg-[var(--surface-2)] text-[var(--ok)] hover:opacity-90'
                          : 'text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]'
                      }`}
                      title={
                        p.vault_path
                          ? `Open workspace (${p.vault_path})`
                          : 'Link local/Vault workspace folder'
                      }
                    >
                      <FolderOpen className="h-3.5 w-3.5" />
                      <span>Notes</span>
                    </button>
                  </div>

                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => handleProbeOne(p)}
                      disabled={probingId === p.id}
                      className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                      title="Check status"
                    >
                      <Activity
                        className={`h-3.5 w-3.5 ${probingId === p.id ? 'animate-pulse text-[var(--sec-text-accent)]' : ''}`}
                      />
                    </button>
                    <button
                      type="button"
                      onClick={() => openEdit(p)}
                      className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
                      title="Edit project"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDelete(p)}
                      className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                      title="Delete project"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {/* Create / Edit Modal */}
      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Edit Project' : 'Add Project'}
        maxWidthClass="max-w-lg"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleSave} disabled={saving}>
              {saving ? 'Saving…' : 'Save Project'}
            </Button>
          </>
        }
      >
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Name</label>
              <Input value={name} onChange={(e) => setName(e.target.value)} required autoFocus />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Category</label>
              <Select value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="web">Web</option>
                <option value="api">API</option>
                <option value="systems">Systems</option>
                <option value="quant">Quant</option>
                <option value="tool">Tool</option>
              </Select>
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Primary URL</label>
            <Input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://service.example.com"
              required
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
                Health Endpoint (optional)
              </label>
              <Input
                value={healthUrl}
                onChange={(e) => setHealthUrl(e.target.value)}
                placeholder="https://.../healthz"
              />
            </div>
            <div>
              <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
                Repo URL (optional)
              </label>
              <Input
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                placeholder="https://github.com/..."
              />
            </div>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
              Vault / Local Workspace Folder (optional)
            </label>
            <Input
              value={vaultPath}
              onChange={(e) => setVaultPath(e.target.value)}
              placeholder="Projects/omnidash or /home/insan/omnidash"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">
              Tech Stack (comma-separated)
            </label>
            <Input
              value={techStack}
              onChange={(e) => setTechStack(e.target.value)}
              placeholder="fastapi, react, postgres"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-[var(--text-muted)]">Description</label>
            <Textarea
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          <label className="flex items-center gap-2 text-sm text-[var(--text)] cursor-pointer">
            <input
              type="checkbox"
              checked={isPinned}
              onChange={(e) => setIsPinned(e.target.checked)}
              className="accent-[var(--sec-accent)]"
            />
            Pin to top
          </label>
        </form>
      </Modal>

      <WorkspacePreviewModal
        isOpen={Boolean(workspaceProject)}
        onClose={() => setWorkspaceProject(null)}
        title={workspaceProject?.name || 'Project Workspace'}
        subtitle="Project README, TODO checkboxes & local folder files"
        courseCode={workspaceProject?.name}
        initialVaultPath={workspaceProject?.vault_path || ''}
        externalUrl={workspaceProject?.repo_url || workspaceProject?.url}
        onSaveVaultPath={async (nextPath) => {
          if (!workspaceProject) return;
          const res = await apiFetch<{ project?: ProjectItem }>(
            `/api/v2/projects/${encodeURIComponent(workspaceProject.id)}`,
            {
              method: 'PATCH',
              body: JSON.stringify({ vault_path: nextPath || null }),
            }
          );
          if (res.project) {
            setProjects((prev) =>
              prev.map((item) => (item.id === workspaceProject.id ? res.project! : item))
            );
            setWorkspaceProject(res.project);
          }
        }}
      />
    </div>
  );
};
