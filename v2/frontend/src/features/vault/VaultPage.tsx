import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  CheckSquare,
  ChevronRight,
  Download,
  Edit3,
  FileText,
  Folder,
  FolderInput,
  FolderPlus,
  FolderUp,
  Grid,
  HardDrive,
  List,
  RefreshCw,
  Search,
  Square,
  Trash2,
  Upload,
} from 'lucide-react';
import { apiFetch } from '../../lib/api';
import { VaultItem, VaultSearchHit } from '../../lib/types';
import { Modal } from '../../components/ui/Modal';
import { Badge, Button, Card, EmptyState, Input } from '../../components/ui/Primitives';
import { useToast } from '../../components/ui/Toast';
import { OmniReaderModal } from './OmniReaderModal';

const PROTECTED_FOLDERS = new Set(['Class Work', 'Courses']);

function findFolderItems(tree: VaultItem[], cwd: string): VaultItem[] {
  if (!cwd) return tree;
  const segments = cwd.split('/').filter(Boolean);
  let current = tree;
  for (const seg of segments) {
    const match = current.find((i) => i.type === 'folder' && i.name === seg);
    if (!match) return [];
    current = match.children || [];
  }
  return current;
}

function collectFolders(tree: VaultItem[]): string[] {
  const out: string[] = [''];
  const walk = (nodes: VaultItem[]) => {
    for (const n of nodes) {
      if (n.type === 'folder') {
        out.push(n.path);
        if (n.children) walk(n.children);
      }
    }
  };
  walk(tree);
  return out;
}

interface VaultPageProps {
  initialFilePath?: string | null;
  onClearInitialFile?: () => void;
}

export const VaultPage: React.FC<VaultPageProps> = ({
  initialFilePath,
  onClearInitialFile,
}) => {
  const { showToast } = useToast();
  const [tree, setTree] = useState<VaultItem[]>([]);
  const [tier, setTier] = useState('disconnected');
  const [spoolCount, setSpoolCount] = useState(0);
  const [cwd, setCwd] = useState('');
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('list');
  const [loading, setLoading] = useState(true);
  const [selectedPaths, setSelectedPaths] = useState<Set<string>>(new Set());
  const [readerFile, setReaderFile] = useState<string | null>(initialFilePath || null);

  const [searchQuery, setSearchQuery] = useState('');
  const [searchHits, setSearchHits] = useState<VaultSearchHit[] | null>(null);
  const [searching, setSearching] = useState(false);

  const [mkdirOpen, setMkdirOpen] = useState(false);
  const [mkdirName, setMkdirName] = useState('');

  const [renameItem, setRenameItem] = useState<VaultItem | null>(null);
  const [renameValue, setRenameValue] = useState('');

  const [moveTargets, setMoveTargets] = useState<string[]>([]);
  const [moveDest, setMoveDest] = useState('');

  const fileInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (initialFilePath) {
      setReaderFile(initialFilePath);
      onClearInitialFile?.();
    }
  }, [initialFilePath, onClearInitialFile]);

  const loadTree = useCallback(async () => {
    try {
      const res = await apiFetch<{
        tier?: string;
        tree?: VaultItem[];
        spool_count?: number;
      }>('/api/v2/vault/tree');
      setTree(Array.isArray(res.tree) ? res.tree : []);
      setTier(res.tier || 'disconnected');
      setSpoolCount(Number(res.spool_count || 0));
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load vault', 'error');
    } finally {
      setLoading(false);
    }
  }, [showToast]);

  useEffect(() => {
    loadTree();
  }, [loadTree]);

  const itemsInCwd = useMemo(() => findFolderItems(tree, cwd), [tree, cwd]);
  const allFolders = useMemo(() => collectFolders(tree), [tree]);

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) {
      setSearchHits(null);
      return;
    }
    setSearching(true);
    try {
      const res = await apiFetch<{ results?: VaultSearchHit[] }>(
        `/api/v2/vault/search?q=${encodeURIComponent(q)}`
      );
      setSearchHits(res.results || []);
    } catch {
      setSearchHits([]);
    } finally {
      setSearching(false);
    }
  };

  const handleReindex = async () => {
    try {
      await apiFetch('/api/v2/vault/search/reindex', { method: 'POST' });
      showToast('Search index updated', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Reindex failed', 'error');
    }
  };

  const handleDrainSpool = async () => {
    try {
      await apiFetch('/api/v2/vault/spool/drain', { method: 'POST' });
      showToast('Spooled writes synchronized', 'success');
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Drain failed', 'error');
    }
  };

  const handleFileUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append('file', file);
      form.append('folder', cwd);
      try {
        const res = await fetch('/api/v2/vault/upload', { method: 'POST', body: form });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          throw new Error(err.detail || 'Upload failed');
        }
      } catch (err) {
        showToast(err instanceof Error ? err.message : `Failed: ${file.name}`, 'error');
        return;
      }
    }
    showToast(`Uploaded ${files.length} file(s)`, 'success');
    await loadTree();
  };

  const handleFolderUpload = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const form = new FormData();
    form.append('target_folder', cwd);
    for (const file of Array.from(files)) {
      const rel = (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name;
      form.append('files', file);
      form.append('relative_paths', rel);
    }
    try {
      const res = await fetch('/api/v2/vault/upload-folder', { method: 'POST', body: form });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || 'Folder upload failed');
      }
      showToast('Folder uploaded', 'success');
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Folder upload failed', 'error');
    }
  };

  const handleMkdir = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mkdirName.trim()) return;
    const fullPath = cwd ? `${cwd}/${mkdirName.trim()}` : mkdirName.trim();
    try {
      await apiFetch('/api/v2/vault/mkdir', {
        method: 'POST',
        body: JSON.stringify({ path: fullPath }),
      });
      setMkdirName('');
      setMkdirOpen(false);
      showToast('Folder created', 'success');
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to create folder', 'error');
    }
  };

  const handleRename = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!renameItem || !renameValue.trim()) return;
    try {
      await apiFetch('/api/v2/vault/rename', {
        method: 'POST',
        body: JSON.stringify({ path: renameItem.path, new_name: renameValue.trim() }),
      });
      setRenameItem(null);
      showToast('Renamed', 'success');
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Rename failed', 'error');
    }
  };

  const handleMove = async (e: React.FormEvent) => {
    e.preventDefault();
    if (moveTargets.length === 0) return;
    try {
      await apiFetch('/api/v2/vault/move', {
        method: 'POST',
        body: JSON.stringify({ paths: moveTargets, dest_folder: moveDest }),
      });
      setMoveTargets([]);
      setSelectedPaths(new Set());
      showToast('Moved items', 'success');
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Move failed', 'error');
    }
  };

  const handleDeleteOne = async (path: string) => {
    try {
      await apiFetch(`/api/v2/vault/file?path=${encodeURIComponent(path)}`, {
        method: 'DELETE',
      });
      showToast('Moved to trash', 'info');
      setSelectedPaths((prev) => {
        const next = new Set(prev);
        next.delete(path);
        return next;
      });
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  const handleBatchDelete = async () => {
    const paths = Array.from(selectedPaths);
    if (!paths.length) return;
    try {
      await apiFetch('/api/v2/vault/batch-delete', {
        method: 'POST',
        body: JSON.stringify({ paths }),
      });
      showToast(`Deleted ${paths.length} item(s)`, 'info');
      setSelectedPaths(new Set());
      await loadTree();
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Batch delete failed', 'error');
    }
  };

  const toggleSelect = (path: string) => {
    setSelectedPaths((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      return next;
    });
  };

  const breadcrumbs = cwd ? cwd.split('/').filter(Boolean) : [];

  return (
    <div className="mx-auto max-w-[1600px] px-4 sm:px-6 py-6 space-y-5">
      {/* Header & Actions */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-[var(--text)]">Drive Vault</h1>
          <Badge tone={tier === 'online_rw' ? 'success' : 'warning'}>
            <HardDrive className="h-3 w-3" />
            {tier === 'online_rw' ? 'External RW' : tier === 'read_only' ? 'Read Only' : 'Local Storage'}
          </Badge>
          {spoolCount > 0 && (
            <Button variant="tonal" size="sm" onClick={handleDrainSpool}>
              Sync {spoolCount} queued
            </Button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => handleFileUpload(e.target.files)}
          />
          <input
            ref={folderInputRef}
            type="file"
            multiple
            // @ts-expect-error webkitdirectory is standard in modern browsers
            webkitdirectory=""
            className="hidden"
            onChange={(e) => handleFolderUpload(e.target.files)}
          />
          <Button variant="outlined" size="sm" onClick={() => setMkdirOpen(true)}>
            <FolderPlus className="h-3.5 w-3.5" /> New folder
          </Button>
          <Button variant="tonal" size="sm" onClick={() => folderInputRef.current?.click()}>
            <FolderUp className="h-3.5 w-3.5" /> Upload folder
          </Button>
          <Button variant="primary" size="sm" onClick={() => fileInputRef.current?.click()}>
            <Upload className="h-3.5 w-3.5" /> Upload file
          </Button>
        </div>
      </div>

      {/* Search & Breadcrumbs Bar */}
      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Breadcrumbs */}
          <nav className="flex flex-wrap items-center gap-1 text-sm">
            <button
              type="button"
              onClick={() => {
                setCwd('');
                setSearchHits(null);
              }}
              className={`rounded-full px-3 py-1 font-medium cursor-pointer transition-colors ${
                !cwd && !searchHits
                  ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)]'
                  : 'text-[var(--text-muted)] hover:bg-[var(--surface-2)]'
              }`}
            >
              My Drive
            </button>
            {breadcrumbs.map((seg, idx) => {
              const target = breadcrumbs.slice(0, idx + 1).join('/');
              return (
                <React.Fragment key={target}>
                  <ChevronRight className="h-4 w-4 text-[var(--text-dim)]" />
                  <button
                    type="button"
                    onClick={() => {
                      setCwd(target);
                      setSearchHits(null);
                    }}
                    className="rounded-full px-3 py-1 font-medium text-[var(--text)] hover:bg-[var(--surface-2)] cursor-pointer"
                  >
                    {seg}
                  </button>
                </React.Fragment>
              );
            })}
          </nav>

          {/* Search & View Toggle */}
          <div className="flex flex-wrap items-center gap-2">
            <form onSubmit={handleSearch} className="flex items-center gap-1.5">
              <div className="relative">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[var(--text-dim)]" />
                <Input
                  value={searchQuery}
                  onChange={(e) => {
                    setSearchQuery(e.target.value);
                    if (!e.target.value.trim()) setSearchHits(null);
                  }}
                  placeholder="Search inside files..."
                  className="pl-9 w-56 sm:w-64 h-9 text-xs"
                />
              </div>
              <Button type="submit" variant="outlined" size="sm" disabled={searching}>
                Search
              </Button>
            </form>

            <Button variant="ghost" size="sm" onClick={handleReindex} title="Reindex search">
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>

            <div className="inline-flex rounded-full bg-[var(--bg)] border border-[var(--line)] p-0.5">
              <button
                type="button"
                onClick={() => setViewMode('list')}
                className={`rounded-full p-1.5 cursor-pointer ${
                  viewMode === 'list' ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)]' : 'text-[var(--text-dim)]'
                }`}
                aria-label="List view"
              >
                <List className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode('grid')}
                className={`rounded-full p-1.5 cursor-pointer ${
                  viewMode === 'grid' ? 'bg-[var(--sec-soft)] text-[var(--sec-text-accent)]' : 'text-[var(--text-dim)]'
                }`}
                aria-label="Grid view"
              >
                <Grid className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>

        {/* Selection Toolbar */}
        {selectedPaths.size > 0 && (
          <div className="flex items-center justify-between gap-3 rounded-xl bg-[var(--sec-soft)] border border-[var(--sec-border)] px-4 py-2 text-xs">
            <span className="font-medium text-[var(--sec-text-accent)]">
              {selectedPaths.size} item(s) selected
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="tonal"
                size="sm"
                onClick={() => {
                  setMoveTargets(Array.from(selectedPaths));
                  setMoveDest(cwd);
                }}
              >
                <FolderInput className="h-3.5 w-3.5" /> Move
              </Button>
              <Button variant="danger" size="sm" onClick={handleBatchDelete}>
                <Trash2 className="h-3.5 w-3.5" /> Delete
              </Button>
            </div>
          </div>
        )}

        {/* Content Area */}
        {searchHits !== null ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs text-[var(--text-dim)]">
              <span>{searchHits.length} search match(es)</span>
              <button
                type="button"
                onClick={() => {
                  setSearchQuery('');
                  setSearchHits(null);
                }}
                className="text-[var(--sec-text-accent)] hover:underline cursor-pointer"
              >
                Clear search
              </button>
            </div>
            {searchHits.length === 0 ? (
              <EmptyState title="No matching files" description="Try another keyword or reindex." />
            ) : (
              <div className="space-y-2">
                {searchHits.map((hit) => (
                  <button
                    key={hit.path}
                    type="button"
                    onClick={() => setReaderFile(hit.path)}
                    className="w-full rounded-xl bg-[var(--bg)] border border-[var(--line)] hover:border-[var(--sec-border)] p-3.5 text-left cursor-pointer"
                  >
                    <div className="text-sm font-medium text-[var(--text)]">{hit.title || hit.path}</div>
                    <div className="text-xs text-[var(--sec-text-accent)] mt-0.5">{hit.path}</div>
                    {hit.snippet && (
                      <div
                        className="mt-1.5 text-xs text-[var(--text-dim)] line-clamp-2"
                        dangerouslySetInnerHTML={{ __html: hit.snippet }}
                      />
                    )}
                  </button>
                ))}
              </div>
            )}
          </div>
        ) : loading ? (
          <div className="py-12 text-center text-sm text-[var(--text-dim)]">Loading vault…</div>
        ) : itemsInCwd.length === 0 ? (
          <EmptyState
            icon={<Folder className="h-6 w-6" />}
            title="This folder is empty"
            description="Upload files, upload a folder, or create a subfolder to organize your notes."
          />
        ) : viewMode === 'grid' ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3">
            {itemsInCwd.map((item) => {
              const isSelected = selectedPaths.has(item.path);
              const isProtected = PROTECTED_FOLDERS.has(item.path);
              return (
                <div
                  key={item.path}
                  className={`group rounded-2xl border p-3.5 transition-colors ${
                    isSelected
                      ? 'bg-[var(--sec-soft)] border-[var(--sec-border)]'
                      : 'bg-[var(--bg)] border-[var(--line)] hover:border-[var(--line-hi)]'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <button
                      type="button"
                      onClick={() =>
                        item.type === 'folder' ? setCwd(item.path) : setReaderFile(item.path)
                      }
                      className="flex items-center gap-2.5 min-w-0 text-left cursor-pointer flex-1"
                    >
                      {item.type === 'folder' ? (
                        <Folder className="h-5 w-5 shrink-0 text-[var(--warn)]" />
                      ) : (
                        <FileText className="h-5 w-5 shrink-0 text-[var(--sec-text-accent)]" />
                      )}
                      <span className="text-sm font-medium text-[var(--text)] truncate">
                        {item.name}
                      </span>
                    </button>
                    {!isProtected && (
                      <button
                        type="button"
                        onClick={() => toggleSelect(item.path)}
                        className="text-[var(--text-dim)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                      >
                        {isSelected ? (
                          <CheckSquare className="h-4 w-4 text-[var(--sec-text-accent)]" />
                        ) : (
                          <Square className="h-4 w-4" />
                        )}
                      </button>
                    )}
                  </div>
                  <div className="mt-3 flex items-center justify-between text-xs text-[var(--text-dim)]">
                    <span>{item.type === 'folder' ? 'Folder' : item.size_str || ''}</span>
                    <div className="flex items-center gap-1">
                      {item.type === 'folder' ? (
                        <a
                          href={`/api/v2/vault/download-folder?path=${encodeURIComponent(item.path)}`}
                          className="rounded-full p-1 hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                          title="Download zip"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </a>
                      ) : (
                        <a
                          href={`/vault/${item.path}`}
                          download
                          className="rounded-full p-1 hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
                          title="Download"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </a>
                      )}
                      {!isProtected && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setRenameItem(item);
                              setRenameValue(item.name);
                            }}
                            className="rounded-full p-1 hover:bg-[var(--surface-2)] hover:text-[var(--text)] cursor-pointer"
                            title="Rename"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteOne(item.path)}
                            className="rounded-full p-1 hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                            title="Delete"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        ) : (
          <div className="overflow-x-auto rounded-2xl border border-[var(--line)]">
            <table className="w-full text-left text-sm">
              <thead className="bg-[var(--surface-2)] text-xs text-[var(--text-dim)] border-b border-[var(--line)]">
                <tr>
                  <th className="w-10 px-3 py-2.5"></th>
                  <th className="px-3 py-2.5 font-medium">Name</th>
                  <th className="px-3 py-2.5 font-medium">Modified</th>
                  <th className="px-3 py-2.5 font-medium">Size</th>
                  <th className="px-3 py-2.5 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {itemsInCwd.map((item) => {
                  const isSelected = selectedPaths.has(item.path);
                  const isProtected = PROTECTED_FOLDERS.has(item.path);
                  return (
                    <tr
                      key={item.path}
                      className={`hover:bg-[var(--surface-2)]/60 transition-colors ${
                        isSelected ? 'bg-[var(--sec-soft)]' : ''
                      }`}
                    >
                      <td className="px-3 py-2.5">
                        {!isProtected && (
                          <button
                            type="button"
                            onClick={() => toggleSelect(item.path)}
                            className="text-[var(--text-dim)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                          >
                            {isSelected ? (
                              <CheckSquare className="h-4 w-4 text-[var(--sec-text-accent)]" />
                            ) : (
                              <Square className="h-4 w-4" />
                            )}
                          </button>
                        )}
                      </td>
                      <td className="px-3 py-2.5">
                        <button
                          type="button"
                          onClick={() =>
                            item.type === 'folder' ? setCwd(item.path) : setReaderFile(item.path)
                          }
                          className="flex items-center gap-2.5 text-left font-medium text-[var(--text)] hover:text-[var(--sec-text-accent)] cursor-pointer"
                        >
                          {item.type === 'folder' ? (
                            <Folder className="h-4 w-4 text-[var(--warn)] shrink-0" />
                          ) : (
                            <FileText className="h-4 w-4 text-[var(--sec-text-accent)] shrink-0" />
                          )}
                          <span className="truncate">{item.name}</span>
                        </button>
                      </td>
                      <td className="px-3 py-2.5 text-xs font-time tabular text-[var(--text-dim)] whitespace-nowrap">
                        {item.mtime || '—'}
                      </td>
                      <td className="px-3 py-2.5 text-xs font-time tabular text-[var(--text-dim)] whitespace-nowrap">
                        {item.type === 'folder' ? 'Folder' : item.size_str || '—'}
                      </td>
                      <td className="px-3 py-2.5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1">
                          {item.type === 'folder' ? (
                            <a
                              href={`/api/v2/vault/download-folder?path=${encodeURIComponent(item.path)}`}
                              className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]"
                              title="Download zip"
                            >
                              <Download className="h-3.5 w-3.5" />
                            </a>
                          ) : (
                            <a
                              href={`/vault/${item.path}`}
                              download
                              className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--text)]"
                              title="Download"
                            >
                              <Download className="h-3.5 w-3.5" />
                            </a>
                          )}
                          {!isProtected && (
                            <>
                              <button
                                type="button"
                                onClick={() => {
                                  setRenameItem(item);
                                  setRenameValue(item.name);
                                }}
                                className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                                title="Rename"
                              >
                                <Edit3 className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setMoveTargets([item.path]);
                                  setMoveDest(cwd);
                                }}
                                className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--surface-3)] hover:text-[var(--text)] cursor-pointer"
                                title="Move"
                              >
                                <FolderInput className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleDeleteOne(item.path)}
                                className="rounded-full p-1.5 text-[var(--text-dim)] hover:bg-[var(--danger-soft)] hover:text-[var(--danger)] cursor-pointer"
                                title="Delete"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* New Folder Modal */}
      <Modal
        isOpen={mkdirOpen}
        onClose={() => setMkdirOpen(false)}
        title="New Folder"
        maxWidthClass="max-w-sm"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setMkdirOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleMkdir}>
              Create
            </Button>
          </>
        }
      >
        <form onSubmit={handleMkdir}>
          <Input
            value={mkdirName}
            onChange={(e) => setMkdirName(e.target.value)}
            placeholder="Folder name"
            autoFocus
          />
        </form>
      </Modal>

      {/* Rename Modal */}
      <Modal
        isOpen={Boolean(renameItem)}
        onClose={() => setRenameItem(null)}
        title="Rename Item"
        maxWidthClass="max-w-sm"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setRenameItem(null)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleRename}>
              Rename
            </Button>
          </>
        }
      >
        <form onSubmit={handleRename}>
          <Input
            value={renameValue}
            onChange={(e) => setRenameValue(e.target.value)}
            autoFocus
          />
        </form>
      </Modal>

      {/* Move Modal */}
      <Modal
        isOpen={moveTargets.length > 0}
        onClose={() => setMoveTargets([])}
        title={`Move ${moveTargets.length} item(s)`}
        maxWidthClass="max-w-sm"
        footer={
          <>
            <Button variant="ghost" size="sm" onClick={() => setMoveTargets([])}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" onClick={handleMove}>
              Move here
            </Button>
          </>
        }
      >
        <form onSubmit={handleMove} className="space-y-3">
          <label className="block text-xs font-medium text-[var(--text-muted)]">Destination Folder</label>
          <select
            value={moveDest}
            onChange={(e) => setMoveDest(e.target.value)}
            className="w-full rounded-xl bg-[var(--bg)] border border-[var(--line-hi)] px-3.5 py-2 text-sm text-[var(--text)]"
          >
            {allFolders.map((f) => (
              <option key={f || '__root__'} value={f}>
                {f ? `My Drive / ${f}` : 'My Drive (Root)'}
              </option>
            ))}
          </select>
        </form>
      </Modal>

      {/* Reader Overlay */}
      <OmniReaderModal filePath={readerFile} onClose={() => setReaderFile(null)} />
    </div>
  );
};
