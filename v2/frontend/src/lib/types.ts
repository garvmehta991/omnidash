export type RouteId = 'dashboard' | 'profile' | 'arena' | 'vault' | 'reference';

export interface HabitItem {
  id: string;
  label: string;
  hint: string;
}

export interface HabitModeSummary {
  id: string;
  name: string;
  description?: string;
  count: number;
}

export type RitualCommitments = Record<string, boolean>;

export interface RitualData {
  date?: string;
  active_mode?: string;
  mode_name?: string;
  mode_description?: string;
  modes?: HabitModeSummary[];
  habits?: HabitItem[];
  commitments?: RitualCommitments;
  count?: number;
  total?: number;
  completed?: boolean;
  streak?: number;
}

export interface MilestoneItem {
  id: string;
  title: string;
  target_date: string;
  category?: string;
  is_primary?: boolean;
}

export interface ConfigData {
  display_name?: string;
  batch?: string;
  target_role?: string;
  cf_handle?: string;
  intern_target_date?: string;
  intern_target_title?: string;
  intern_target_compensation?: string;
  refresh_interval_seconds?: number;
  handles?: Record<string, string | undefined>;
}

export interface DeadlineItem {
  id: string;
  title: string;
  course: string;
  due_date: string;
  completed: boolean;
  completed_at?: string | null;
}

export interface CourseInfo {
  name: string;
  url: string;
  vault_path?: string;
  base_attended?: number;
  base_missed?: number;
}

export type CourseMap = Record<string, CourseInfo>;

export interface ContestItem {
  id?: string;
  name: string;
  platform: string;
  platform_id?: string;
  start_epoch?: number;
  start_time?: string;
  start_time_ist?: string;
  duration?: string;
  duration_str?: string;
  duration_seconds?: number;
  url?: string;
  is_ongoing?: boolean;
}

export interface InboxAttachment {
  idx: number;
  filename: string;
  size_str?: string;
  content_type?: string;
}

export interface InboxItem {
  id: string;
  msg_id?: string;
  subject: string;
  sender?: string;
  snippet?: string;
  body?: string;
  html_body?: string;
  guessed_date?: string;
  course?: string;
  category?: string;
  confidence?: string;
  status?: string;
  created_at?: string;
  attachments?: InboxAttachment[];
}

export interface InboxState {
  connected: boolean;
  configured: boolean;
  email_address?: string | null;
  mode?: string;
  last_synced?: string | null;
  last_error?: string | null;
  imap_connected?: boolean;
  oauth_connected?: boolean;
  items: InboxItem[];
  count: number;
}

export interface QuickNote {
  id: string;
  content: string;
  created_at: string;
  timestamp: number;
}

export interface QuoteData {
  text: string;
  author: string;
  date?: string;
  source?: string;
}

export interface GamificationLedgerEntry {
  id: number;
  source: string;
  source_ref_id?: string | null;
  xp_delta: number;
  reason: string;
  created_at?: string | null;
}

export interface GamificationSnapshot {
  xp_total: number;
  level: number;
  xp_current: number;
  xp_target: number;
  streak_days: number;
  longest_streak: number;
  last_active_date?: string | null;
  ritual_today: boolean;
  recent_ledger: GamificationLedgerEntry[];
}

export interface TimetableEventItem {
  id: string;
  title: string;
  course_code?: string | null;
  category: string;
  color?: string | null;
  day_of_week: number;
  event_date?: string | null;
  start_minutes: number;
  end_minutes: number;
  is_recurring: boolean;
  recurrence_rule?: string | null;
  location?: string | null;
  instructor?: string | null;
  notes?: string | null;
  has_conflict?: boolean;
  conflict_ids?: string[];
}

export interface TimetableConflict {
  event_a_id: string;
  event_b_id: string;
  day_of_week: number;
  titles: string[];
}

export type ProjectStatus = 'online' | 'degraded' | 'offline' | 'unknown';

export interface ProjectItem {
  id: string;
  name: string;
  description: string;
  url: string;
  health_url?: string | null;
  repo_url?: string | null;
  vault_path?: string | null;
  category: string;
  tech_stack: string[];
  display_order: number;
  is_pinned: boolean;
  last_status: ProjectStatus;
  last_status_code?: number | null;
  last_latency_ms?: number | null;
  last_checked_at?: string | null;
  last_error?: string | null;
}

export interface VaultItem {
  type: 'folder' | 'file';
  name: string;
  path: string;
  ext?: string;
  size?: number;
  size_str?: string;
  mtime?: string;
  is_md?: boolean;
  is_pdf?: boolean;
  is_image?: boolean;
  download_url?: string;
  children?: VaultItem[];
}

export interface VaultSearchHit {
  title: string;
  path: string;
  scope: string;
  snippet: string;
  rank?: number;
}

export interface Sm2ReviewState {
  is_new: boolean;
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  next_review_at: number;
  last_quality: number;
  preview_intervals?: Record<'again' | 'hard' | 'good' | 'easy', string>;
}

export interface WorkspaceTodoItem {
  file: string;
  line: number;
  checked: boolean;
  text: string;
}

export interface WorkspaceFileItem {
  type: 'folder' | 'file';
  name: string;
  rel: string;
  vault_path?: string;
  ext: string;
  size: number;
  mtime: string;
  is_text: boolean;
  is_pdf: boolean;
  is_image: boolean;
  is_markdown: boolean;
}

export interface WorkspaceContextData {
  path: string;
  resolved_dir: string;
  is_external: boolean;
  files: WorkspaceFileItem[];
  primary_doc: { name: string; rel: string; content: string } | null;
  todos: WorkspaceTodoItem[];
}
