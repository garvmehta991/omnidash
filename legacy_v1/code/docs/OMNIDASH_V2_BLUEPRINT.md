# OmniDash v2: The Next-Generation Terminal Instrument Panel
### Architecture Blueprint & Technical Specification for Greenfield Recreation
**Target Profile:** Garv Mehta (IIT Roorkee '29 • Core Systems / Quantitative Trading)  
**Design Philosophy:** High-Density Instrument Panel • Calm Obsidian Dark • Single Hairline Hierarchy • Zero-Latency Interaction

---

## 1. Executive Vision & Core Paradigm Shift

OmniDash v1 proved the immense value of a unified, offline-first command center for academic mastery, quant interview preparation, competitive programming tracking, and personal storage. However, v1's foundation as a Flask Jinja2 Multi-Page Application (MPA) created architectural ceilings:
- Hard page transitions force complex workarounds to preserve timer state, audio playback, and document position.
- Synchronous WSGI threading requires manual lock orchestration and polling loops.
- Storage failures (such as an external HDD remounting in read-only mode) can trigger unhandled system errors.

**OmniDash v2** is conceived as a **Persistent Client-First Single-Page Application (SPA) with a Live ASGI/WebSocket Engine**.

```
┌─────────────────────────────────────────────────────────────────────────────────────────┐
│                                OMNIDASH v2 ECOSYSTEM                                    │
├─────────────────────────────────────────────────────────────────────────────────────────┤
│                                PERSISTENT CLIENT SHELL                                  │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │ Global Workstation Header: Vitals • Timer Pill • Active Breadcrumbs • Ritual Tray │  │
│  ├───────────────────────────────────────────────────────────────────────────────────┤  │
│  │ Dynamic Route Canvas (Zero-Reload Transitions < 16ms):                            │  │
│  │   /dashboard (War Room) │ /profile (Analytics) │ /arena (Drills) │ /vault (Drive) │  │
│  ├───────────────────────────────────────────────────────────────────────────────────┤  │
│  │ Floating & Modal Overlays: OmniReader 2.0 • Command Palette • Zen Mode HUD        │  │
│  └───────────────────────────────────────────────────────────────────────────────────┘  │
│                                           │                                             │
│                       Multiplexed WebSocket (/ws/live)                                  │
│                                           │                                             │
│  ┌───────────────────────────────────────────────────────────────────────────────────┐  │
│  │ ASYNC BACKEND ENGINE (FastAPI / ASGI / Go):                                       │  │
│  │  - Real-time Bidirectional Streamer                                                │  │
│  │  - Dual-Tier Resilient Storage Engine (Auto RO-Fallback + Offline Write Queue)    │  │
│  │  - IMAP IDLE Push Engine & Scraping Supervisors                                   │  │
│  │  - SQLite WAL2 Database with AES-256 Encrypted Secrets                            │  │
│  └───────────────────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Technical Stack Specification

```
┌───────────────────────┬───────────────────────────────────┬───────────────────────────────────────────┐
│ Layer                 │ Technology                        │ Engineering Rationale                     │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Frontend Framework    │ Vite + Svelte 5 / React 19 + TS   │ Signals/Runes reactivity, zero VDOM bloat, │
│                       │                                   │ sub-millisecond route transitions.        │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ State Management      │ Zustand / Svelte Store + WebLocks │ Tab leader election for timer ticks;      │
│                       │                                   │ instant BroadcastChannel cross-tab sync.  │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Styling & Typography  │ Tailwind CSS v4 + JetBrains Mono  │ Strict design token mapping; tabular      │
│                       │ + Inter Display                   │ numbers for zero layout jitter on digits. │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Backend Application   │ Python 3.12+ FastAPI (or Go Chi)  │ Native async/await, zero thread locks,    │
│                       │                                   │ automatic OpenAPI schema generation.      │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Real-Time Layer       │ WebSockets (RFC 6455)             │ Replaces SSE & polling; live bidirectional│
│                       │ with MsgPack / Compact JSON       │ heartbeat, contest alerts, and progress.  │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Primary Database      │ SQLite 3.45+ (WAL2 Mode)          │ Single file, zero-ops, instant reads,     │
│                       │ with SQLModel / Drizzle ORM       │ ACID compliant, strict foreign key checks.│
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Document Engine       │ PDF.js v4 + Web Workers + Offscreen│ Canvas continuous virtualization; zero UI │
│                       │ Canvas Rendering                  │ freeze on 800+ page technical manuals.    │
├───────────────────────┼───────────────────────────────────┼───────────────────────────────────────────┤
│ Hardware Storage      │ Dual-Tier Storage Supervisor      │ Active write canaries; graceful read-only │
│                       │ with Spooled SQLite Write Queue   │ fallback when external drive is offline.  │
└───────────────────────┴───────────────────────────────────┴───────────────────────────────────────────┘
```

---

## 3. Design System & Aesthetics: "The Terminal Instrument Panel"

OmniDash v2 adheres strictly to the **Terminal Instrument Panel** design manifesto. Every visual element serves a diagnostic or navigational function with zero decorative bloat.

### 3.1 Palette & Aesthetic Tokens
```css
:root {
  /* Surfaces: Calm Obsidian Dark (One surface + one hairline, no nested boxes) */
  --bg:           #0b0c0e; /* Deep canvas void */
  --surface:      #111214; /* Panel instrument surface */
  --surface-elev: #17191c; /* Elevated popovers, command palette, tooltips */
  --surface-hover:#1c1f24; /* Subtle interactive hover state */

  /* Hairlines: Precision 1px Structural Dividers */
  --line:         #23262b; /* Subtle hairline grid */
  --line-active:  #363b42; /* Emphasized hairline / active focus border */

  /* Typography Colors (High contrast, WCAG AAA compliant) */
  --text-primary: #e7e9ee; /* Primary data / headings */
  --text-dim:     #9aa1ab; /* Secondary labels / table keys */
  --text-faint:   #6b7280; /* Timestamps / meta annotations */

  /* Semantic Telemetry Signals */
  --signal-ok:    #3fb950; /* Verified, solved, live contest, healthy */
  --signal-warn:  #d29922; /* Impending deadline, expiring session, pending */
  --signal-crit:  #f85149; /* Urgent deadline (<2h), drive offline, error */
  --signal-info:  #58a6ff; /* Informational note, syncing */

  /* Section Wayfinding Hues */
  --hue-dashboard:#00ff88; /* Terminal vivid green */
  --hue-profile:  #6ea8fe; /* Core system blue */
  --hue-arena:    #9d4edd; /* Violent shadow monarch purple */
  --hue-vault:    #eab308; /* Institutional gold */

  /* Typography Stacks */
  --font-mono:    'JetBrains Mono', ui-monospace, monospace;
  --font-ui:      'Inter', system-ui, -apple-system, sans-serif;
  --font-display: 'Share Tech Mono', var(--font-mono);
}
```

### 3.2 Visual Constraints
1. **Zero Nested Boxes**: A card placed on a surface must never place another bordered card inside itself. Use subtle hairline dividers (`border-b border-[var(--line)]`) or monospaced spacing instead.
2. **Tabular Numerics Everywhere**: All timers, ratings, memory counts, coordinates, and percentages use `font-variant-numeric: tabular-nums` to eliminate layout wobble during updates.
3. **Micro-Transitions**: All state transitions (hover, active tabs, modal overlays) run with 120ms cubic-bezier `(0.16, 1, 0.3, 1)` easing.

---

## 4. Subsystem Architectural Blueprint

```mermaid
flowchart TD
    subgraph Client["Persistent Client Shell (SPA)"]
        Nav["OmniNav (Alt+1..4)"]
        Store["OmniStore (Reactive State)"]
        Scope["KeyRegistry Scope Stack"]
        Router["Client Router (Instant Switch)"]
        Worker["PDF.js Worker Pool"]
        Audio["WebAudio Synth Engine"]
    end

    subgraph Backend["FastAPI Core Engine"]
        WS["/ws/live WebSocket Gateway"]
        Auth["Perimeter & Token Guard"]
        StorageEngine["Dual-Tier Vault Supervisor"]
        SyncWorker["Rclone & IMAP Background Workers"]
        DB[(SQLite WAL2 Database)]
    end

    subgraph Hardware["Storage Hardware"]
        Local["NVMe Local Storage (/user_vault)"]
        ExtHDD["300GB External HDD (/run/media/...)"]
    end

    Nav --> Scope
    Scope --> Store
    Store --> Router
    Router --> Worker
    Router --> Audio

    Store <==>|Bi-directional Multiplex| WS
    WS --> Auth
    Auth --> DB
    Auth --> StorageEngine
    StorageEngine --> Local
    StorageEngine --> ExtHDD
    SyncWorker --> DB
    SyncWorker --> StorageEngine
```

---

### Subsystem 1: Persistent Shell & Scoped Keyboard Engine

#### The Architectural Innovation
In v2, switching between Dashboard, Analytics, Practice Arena, and Vault takes **0 milliseconds of network loading**. The persistent shell keeps the Focus Timer and audio contexts active in the root application tree.

#### KeyRegistry 2.0 (Modal Scope Stack)
Global keys never leak into focused reader contexts:
```typescript
interface ShortcutRegistration {
  id: string;
  keys: string[];
  scope: 'global' | 'reader' | 'arena' | 'palette' | 'zen';
  priority: number;
  description: string;
  handler: (e: KeyboardEvent) => boolean | void;
}

class ScopedKeyboardRegistry {
  private stack: string[] = ['global'];
  private bindings: Map<string, ShortcutRegistration[]> = new Map();

  pushScope(scope: string) {
    this.stack.push(scope);
    window.dispatchEvent(new CustomEvent('omnidash:scope-change', { detail: scope }));
  }

  popScope(scope?: string) {
    if (this.stack.length > 1) {
      if (scope) {
        const idx = this.stack.lastIndexOf(scope);
        if (idx !== -1) this.stack.splice(idx, 1);
      } else {
        this.stack.pop();
      }
    }
  }

  getActiveScope(): string {
    return this.stack[this.stack.length - 1];
  }
}
```

#### Navigation Keybindings (Collision-Proof)
- **`Alt+1`**: Academic War Room (Dashboard)
- **`Alt+2`**: Profile & CP Metrics (Analytics)
- **`Alt+3`**: Practice Arena (Math, Typing, Puzzles, Focus)
- **`Alt+4`**: Personal Storage & Document Vault
- **`Alt+K` / `Cmd+K`**: Universal Command Palette
- **`[` / `]`**: Quick Page Cycling (when no input/reader is active)
- **`g`**: In Reader/Zen: instant Jump-to-Page input modal

---

### Subsystem 2: Dual-Tier Resilient Storage Engine

#### The Problem Solved
External mechanical hard drives frequently get unplugged, bumped, or remounted read-only (`emergency_ro`) by the OS. In v1, this resulted in 500 errors. In v2, the storage layer acts as a resilient state machine with a spooled offline queue.

```
┌────────────────────────────────────────────────────────────────────────┐
│                   DUAL-TIER STORAGE STATE MACHINE                      │
├────────────────────────────────────────────────────────────────────────┤
│                                                                        │
│   [DRIVE CONNECTED (RW)] ◄─────────────┐                               │
│           │                            │ Mount detected &              │
│           │ Unplugged / Kernel Error   │ Write Canary passes           │
│           ▼                            │                               │
│   [DRIVE READ-ONLY or OFFLINE] ────────┘                               │
│           │                                                            │
│           ├─► Reads: Serve cached index + local fallback docs          │
│           └─► Writes: Spool into SQLite `pending_vault_ops`            │
│                 │                                                      │
│                 ▼                                                      │
│         [Auto-Drain Worker] (Flushes queue when drive remounts RW)     │
└────────────────────────────────────────────────────────────────────────┘
```

#### Technical Implementation
```python
class StorageTier(Enum):
    ONLINE_RW = "online_rw"
    READ_ONLY = "read_only"
    DISCONNECTED = "disconnected"

class ResilientVaultSupervisor:
    def __init__(self, external_path: str, local_fallback: str, db_pool):
        self.ext_path = external_path
        self.local_path = local_fallback
        self.db = db_pool

    async def check_tier_health(self) -> StorageTier:
        if not os.path.exists(self.ext_path):
            return StorageTier.DISCONNECTED
        
        # Non-blocking write-probe canary
        canary = os.path.join(self.ext_path, ".omnidash_canary")
        try:
            with open(canary, "w") as f:
                f.write(str(time.time()))
            os.remove(canary)
            return StorageTier.ONLINE_RW
        except OSError:
            return StorageTier.READ_ONLY

    async def save_document(self, filename: str, content: bytes, target_rel_dir: str):
        tier = await self.check_tier_health()
        if tier == StorageTier.ONLINE_RW:
            # Immediate write
            return await self._direct_write(self.ext_path, target_rel_dir, filename, content)
        else:
            # Queue to local spool for zero data loss
            await self.db.spool_pending_write(filename, content, target_rel_dir)
            # Write to local cache so user sees it immediately
            await self._direct_write(self.local_path, target_rel_dir, filename, content)
            return {"status": "spooled", "tier": tier.value}
```

---

### Subsystem 3: High-Frequency Practice Arena 2.0

#### 1. Focus Timer with WebLocks Leader Election
Multi-tab synchronization without timer drift:
- Only the **Leader Tab** runs `requestAnimationFrame` and broadcasts ticks over `BroadcastChannel`.
- Followers only render received state. If the leader tab closes, `navigator.locks.request('omnidash_timer')` automatically elects a new leader in < 10ms.

#### 2. Zetamac Mental Math Engine
- **Target Audience**: Quantitative trading mental calculation speed.
- **Micro-Benchmark**: Sub-millisecond keystroke event listeners measuring reaction time per problem.
- **Dynamic Adaptive Difficulty**: Automatically increases frequency of operations where latency exceeds 800ms.

#### 3. Algorithm Typing Arena
- High-performance algorithm typing drills using AST-aware syntax parsing.
- WPM, accuracy, error-burst analysis, and rolling cadence sparklines.
- Auto-normalization of unicode quotes, hyphens, and tabs into pristine C++/Python competitive programming syntax.

#### 4. Quant Puzzles Spaced Repetition (SM-2)
- Mathematical puzzles rendered with native client-side KaTeX.
- Spaced repetition algorithm (SuperMemo-2) scheduling reviews based on user recall ratings (`Mastered`, `Review Soon`, `Failed`).

---

### Subsystem 4: OmniReader 2.0 (Zero-Freeze Document Engine)

#### High-Performance Continuous Virtualization
- **PDF.js v4 Web Worker Pipeline**: Offloads decompression and glyph extraction off the main UI thread.
- **Viewport Virtualization**: Only pages within the viewport plus a 1-page forward/backward buffer maintain active canvas DOM nodes. Prevents browser memory exhaustion when viewing 1,200-page academic texts.
- **Zen Mode HUD**:
  - Auto-hides on inactivity; reveals on mouse move.
  - Interactive page pill: displays `Page 42 / 318`. Pressing `g` or clicking turns it into a JetBrains Mono input field with automatic focus.
  - Solarized night mode inversion using SVG filter matrices rather than CSS `invert()` (preserves color fidelity on diagrams while darkening text backgrounds).

---

### Subsystem 5: Real-Time Telemetry & Background Sync

#### Multiplexed WebSocket Protocol (`/ws/live`)
Replaces HTTP polling and SSE limits with a single, highly efficient persistent socket:
```json
// Client -> Server Subscribe
{ "action": "subscribe", "channels": ["vitals", "contests", "gdrive_sync", "timer"] }

// Server -> Client Live Telemetry
{
  "channel": "vitals",
  "data": {
    "cpu": 14.2,
    "ram_used_gb": 6.8,
    "battery_pct": 94,
    "uptime": "18h 42m"
  }
}
```

#### Rclone Google Drive Sync Supervisor
- Manages institutional IIT Roorkee Course Drives (`Class Work`, `MSO-103`, `CSC-203`).
- Automatic background deduplication, extension repair (`.pdf`, `.png`), and structured JSON transfer telemetry (`transferred_bytes`, `total_bytes`, `current_file`, `speed_mbps`).

---

### Subsystem 6: Security Hardening & Zero-Trust Perimeter

1. **Strict Content Security Policy (CSP)**:
   ```http
   Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data: blob:; object-src 'self'; frame-ancestors 'self';
   ```
2. **Encrypted SQLite Vault**:
   - Google App Passwords and OAuth tokens are stored in the SQLite database encrypted via AES-256-GCM using an encryption key derived from machine-specific hardware IDs and `SECRET_KEY`.
3. **MIME & Sandbox Isolation for User Uploads**:
   - Every file served from user storage passes through strict extension allowlists and is served with `X-Content-Type-Options: nosniff`.
   - Scriptable media (HTML/SVG/XML) is served with `Content-Disposition: attachment` and `sandbox` CSP headers to prevent session hijacking.

---

## 5. Phased Implementation Roadmap

```mermaid
gantt
    title OmniDash v2 Greenfield Implementation Schedule
    dateFormat  YYYY-MM-DD
    section Phase 1: Foundation
    Vite + Svelte/React SPA Shell Setup       :p1_1, 2026-11-01, 3d
    Design Tokens & Tailwind v4 Setup        :p1_2, after p1_1, 2d
    Scoped Keyboard Registry Implementation   :p1_3, after p1_2, 2d

    section Phase 2: Backend Core
    FastAPI Core + SQLite WAL2 Engine         :p2_1, after p1_1, 3d
    Multiplexed WebSocket /ws/live Gateway    :p2_2, after p2_1, 3d
    Dual-Tier Resilient Storage Supervisor    :p2_3, after p2_2, 3d

    section Phase 3: Workstation Views
    War Room Dashboard & Live Timetable Engine:p3_1, after p2_2, 4d
    Practice Arena 2.0 (Math, Typing, Puzzles):p3_2, after p3_1, 5d
    OmniReader 2.0 Canvas Virtualized Engine :p3_3, after p3_2, 4d

    section Phase 4: Integrations & Hardening
    Rclone GDrive Supervisor & Gmail Connector:p4_1, after p3_3, 4d
    AES-256 Credentials Encryption & CSP Audit:p4_2, after p4_1, 3d
    Comprehensive E2E Verification & Benchmarks:p4_3, after p4_2, 3d
```

### Milestone Deliverables

#### Milestone 1: The Persistent Shell (Days 1–7)
- Zero-reload client application shell running on Vite + TypeScript.
- Complete design system token implementation matching the calm obsidian aesthetic.
- KeyRegistry 2.0 with modal scope stacks (`Alt+1..4`, scoped trapping).

#### Milestone 2: Async Backend & Storage Supervisor (Days 8–15)
- FastAPI ASGI server with SQLite WAL2 database and WebSocket gateway.
- Dual-tier storage engine with automatic read-only failover and offline write spooling.
- Scraper microservices for Codeforces, LeetCode, and AtCoder with TTL caching.

#### Milestone 3: The Complete Academic & Practice Suite (Days 16–25)
- Timetable engine with real-time slot progression and RFC 5545 calendar feed.
- High-frequency Arena: Zetamac mental math, algorithm typing, and KaTeX quant puzzles.
- OmniReader 2.0 with virtualized continuous scroll, night inversion, and Zen mode inline page jump.

#### Milestone 4: Storage, Email & Production Hardening (Days 26–32)
- Rclone background supervisor with live WebSocket progress telemetry.
- Gmail IMAP event extractor with DOMPurify email previews.
- Full security audit: AES-256 encrypted secrets, CSP sandbox, and complete automated test suite (> 150 tests).

---

## 6. Verification & Quality Gates

Every feature in v2 must pass four strict quality gates before sign-off:

1. **Latency Gate**: Route transitions complete in **< 16ms** (60fps budget). WebSocket ping/pong roundtrip **< 10ms** locally.
2. **Resilience Gate**: Unplugging the external HDD mid-operation must never throw an unhandled 500 or freeze the UI. Write operations must seamlessly buffer to the offline spool.
3. **Keyboard Gate**: No single-key navigation collision can occur while viewing documents, editing inputs, or using practice widgets.
4. **Security Gate**: Zero unescaped string interpolations in DOM templates. All Markdown and HTML previews must be sanitized via DOMPurify with strict CSP sandboxing.
