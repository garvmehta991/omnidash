# OmniDash: Comprehensive Security Audit, State Management Architecture & Master Implementation Plan

---

## 1. Executive Summary & Root Cause Analysis

### 1.1 The Keyboard Shortcut Mishap (`1, 2, 3, 4` Collision in Vault Zen Mode)
When reading a document (e.g., PDF) in OmniDash Vault Zen mode, attempting to enter a page number or pressing any numeric key (`1`, `2`, `3`, `4`) immediately triggers a hard browser navigation to `/` (Dashboard), `/profile` (Analytics), `/arena` (Arena), or `/vault` (Storage), destroying the active reading session.

```
User types "2" in Vault Zen Mode 
  │
  ▼
OmniReader's document keydown listener (reader.js:885)
  ├─ Is target an INPUT/TEXTAREA? ──► NO (#readerZenPage is a <span>, toolbar is hidden in Zen)
  ├─ Does reader match "2"? ────────► NO (only handles j, k, n, p, w, d, z, r, t, f, /, +, -)
  └─ Did reader call stopPropagation()? ──► NO
  │
  ▼
Bubbles to document keydown listener (keys.js:104)
  ├─ isInputActive()? ──────────────► FALSE (activeElement is <body> or viewport)
  ├─ Matches binding "2"? ──────────► MATCH ([timer-global.js](file:///home/insan/omnidash/frontend/static/js/timer-global.js#L1166-L1173): keys: ['2', 'alt+2'])
  │
  ▼
Runs navigateTo('/profile') 
  │
  ▼
window.location.href = '/profile' (Hard Multi-Page Navigation)
  │
  ▼
Browser destroys DOM & JS heap ──► PDF session destroyed, Zen mode lost!
```

#### Underlying Root Causes
1. **Unqualified Single-Key Global Shortcuts**: In [timer-global.js](file:///home/insan/omnidash/frontend/static/js/timer-global.js#L1158-L1190), page navigation bindings are defined with unmodified single-digit keys (`keys: ['1', 'alt+1']`, `keys: ['2', 'alt+2']`, `keys: ['3', 'alt+3']`, `keys: ['4', 'alt+4']`).
2. **Missing Scoped Modal / Reader Trapping**: In [reader.js](file:///home/insan/omnidash/frontend/static/js/reader.js#L885-L963), OmniReader does not register with [keys.js](file:///home/insan/omnidash/frontend/static/js/utils/keys.js#L194) as an exclusive shortcut scope and fails to stop event propagation when the reader modal is visible.
3. **Non-Interactive Zen HUD**: In [vault.html](file:///home/insan/omnidash/frontend/templates/vault.html#L285-L300), the Zen HUD only contains `<span id="readerZenPage">Page 1 / 1</span>`. There is no `<input>` or click-to-edit page jump mechanism, so user clicks fail to focus an input element.

---

### 1.2 State Management Analysis: Why It Is Fragile & How to Modernize It

OmniDash currently operates as a hybrid Multi-Page Application (MPA) with fragmented, uncoordinated client-side state:

```
┌────────────────────────────────────────────────────────────────────────┐
│ Current Fragmented State Architecture (Notorious Global Spill)         │
├────────────────────────────────────────────────────────────────────────┤
│  window.globalTimer           window.coursesData      window.OmniReader │
│  window.keyRegistry           window.deadlinesData    window.bus        │
│  window.storage               window.vaultState       window.typingState│
│  window.soundEffects          window.mathArena        window.puzzleArena│
└────────────────────────────────────┬───────────────────────────────────┘
                                     │ Direct DOM & LocalStorage Writes
                                     ▼
                      ┌─────────────────────────────┐
                      │ localStorage (omnidash:*)   │
                      │  - Multi-tab race conditions│
                      │  - Timestamp desync / jitter│
                      └─────────────────────────────┘
```

#### Key Deficiencies
- **Hard Page Reloads vs. Long-Running Workflows**: Navigating between `/`, `/profile`, `/arena`, and `/vault` drops all execution state. The Focus Timer is forced to save state to `localStorage` every second and rehydrate itself upon every page load. Audio playback stops abruptly.
- **Multi-Tab Race Conditions**: Each open tab runs its own background ticker (`requestAnimationFrame` or `setInterval`) updating `omnidash:timer_state` in `localStorage`, leading to lock contention and state corruption.
- **Tight Coupling & DOM Mutation via String Templates**: Components update UI state by assembling raw HTML strings and assigning them directly to `.innerHTML` without reactive change detection or DOM diffing.

#### Solution: Unified Reactive State Store (`OmniStore`) & Scoped Contexts
- Implement a lightweight, zero-dependency reactive store (`OmniStore`) featuring an immutable state tree, centralized actions, and subscriber notifications via [bus.js](file:///home/insan/omnidash/frontend/static/js/utils/bus.js).
- Establish modal/scope stacks in `keyRegistry`: when a modal (OmniReader, Command Palette, Move Modal) opens, it pushes its scope to the registry, immediately suspending all global single-key navigation bindings.
- Introduce `BroadcastChannel` synchronization for cross-tab state coordination with a single leader tab managing timer ticks.

---

## 2. Comprehensive Security & Codebase Audit Findings

Every file in the backend, API layer, templates, and frontend assets was analyzed. Below is the itemized inventory of discovered vulnerabilities and design defects.

```
┌───────────────────────────────────────────────────────────────────────────────┐
│                                AUDIT SCORECARD                                │
├──────────────┬───────────────┬────────────────────────────────────────────────┤
│ SEVERITY     │ COUNT         │ CATEGORIES                                     │
├──────────────┼───────────────┼────────────────────────────────────────────────┤
│ CRITICAL     │ 2             │ Path Traversal (Arbitrary Write), Stored XSS   │
│ HIGH         │ 2             │ Origin Spoofing / MIME Confusion, Client XSS   │
│ MEDIUM       │ 3             │ Unauthenticated Configs, CSRF / URL Injection │
│ LOW / ARCH   │ 4             │ State Desync, Keyboard Collisions, Memory Leaks│
└──────────────┴───────────────┴────────────────────────────────────────────────┘
```

### Detailed Vulnerability Catalog

#### 1. [CRITICAL] Arbitrary File Write via Path Traversal in Email Attachment Vault Storage
- **File**: [backend/services/inbox.py#L1545-L1570](file:///home/insan/omnidash/backend/services/inbox.py#L1545-L1570)
- **Mechanism**:
  ```python
  clean_name = att.get("filename") or os.path.basename(file_path)
  final_dest = os.path.join(dest_dir, clean_name)
  ```
  `clean_name` is taken directly from the email attachment filename without passing through `secure_filename()`. If an email attachment has a malicious filename such as `../../../../home/insan/.bashrc` or `../../../../etc/cron.d/job`, `os.path.join(dest_dir, clean_name)` traverses outside the vault and writes arbitrary files.
- **Impact**: Remote arbitrary file overwrite / code execution.
- **Remediation**: Pass `att.get("filename")` through `werkzeug.utils.secure_filename()`, validate against `ALLOWED_VAULT_EXTENSIONS`, and verify that `os.path.realpath(final_dest).startswith(vault_root + os.sep)`.

#### 2. [CRITICAL] Stored DOM XSS in Vault Markdown Preview
- **File**: [frontend/static/js/vault.js#L855-L870](file:///home/insan/omnidash/frontend/static/js/vault.js#L855-L870)
- **Mechanism**:
  ```javascript
  const rawParsed = marked.parse(text);
  const safeHtml = DOMPurify ? DOMPurify.sanitize(rawParsed) : rawParsed;
  newContentEl.innerHTML = text.trim() ? safeHtml : ...;
  ```
  `DOMPurify` is never imported or bundled in the application. `DOMPurify` is `undefined`, so `safeHtml` evaluates to `rawParsed`. By default, `marked.parse()` passes raw `<script>` tags, inline event handlers (`<img onerror=...>`), and `<iframe>` embeds untouched.
- **Impact**: Any Markdown file containing HTML/JavaScript (either uploaded, created, or synced from Google Drive) triggers instant XSS in the OmniDash origin upon preview.
- **Remediation**: Bundle a self-hosted `dompurify.min.js` in `frontend/static/vendor/` or configure marked with an HTML entity sanitizer before rendering.

#### 3. [HIGH] Same-Origin HTML Execution / MIME Confusion in Vault Serving
- **File**: [backend/views/pages.py#L184-L199](file:///home/insan/omnidash/backend/views/pages.py#L184-L199)
- **Mechanism**:
  ```python
  @pages_bp.route("/vault/<path:filename>")
  def serve_vault_file(filename):
      ...
      response = send_from_directory(directory, name)
      ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
      if ext == "svg":
          response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
          response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
      return response
  ```
  While `.svg` files receive sandbox and attachment headers, `.html`, `.xhtml`, or `.xml` files synced from external sources (e.g. Google Drive sync) are served directly by `send_from_directory` with `Content-Type: text/html` in the primary application origin without a sandbox CSP.
- **Impact**: Stored XSS leading to session/token compromise.
- **Remediation**: Enforce `Content-Disposition: attachment` and `Content-Security-Policy: sandbox; default-src 'none';` on all non-image/non-PDF files served from `/vault/<path:filename>`.

#### 4. [HIGH] DOM XSS via Unescaped Error Interpolation in Vault Document Loader
- **File**: [frontend/static/js/vault.js#L878](file:///home/insan/omnidash/frontend/static/js/vault.js#L878)
- **Mechanism**:
  ```javascript
  wrapEl.innerHTML = `<div style="padding: 40px; text-align: center; color: #ef4444;">Error loading document: ${e.message}</div>`;
  ```
  Error message strings reflecting server responses or URI fragments are injected directly into `innerHTML` without HTML entity encoding.
- **Remediation**: Use `textContent` or pass through `escapeHtml(e.message)`.

#### 5. [MEDIUM] Missing URL Scheme Validation in Courses Endpoint (`javascript:` URI Execution)
- **Files**: [api/v1/routes/courses.py#L15-L45](file:///home/insan/omnidash/api/v1/routes/courses.py#L15-L45) & [frontend/static/js/app.js#L332-L338](file:///home/insan/omnidash/frontend/static/js/app.js#L332-L338)
- **Mechanism**:
  `POST /api/v1/courses` accepts arbitrary URL strings for course links without verifying that the scheme is `http` or `https`. In `frontend/static/js/app.js`, `handleCourseClick` executes:
  ```javascript
  window.handleCourseClick = function (courseCode) {
    const info = coursesData[courseCode];
    if (info && info.url) {
      window.open(info.url, "_blank");
    }
  };
  ```
  If a course URL is stored as `javascript:fetch('/api/v1/config').then(...)`, clicking the course table slot triggers script execution. Furthermore, `window.open` lacks `noopener,noreferrer` options.
- **Remediation**: Validate `url` strictly on both backend and frontend (`^https?://`), and call `window.open(safeUrl, "_blank", "noopener,noreferrer")`.

#### 6. [MEDIUM] Unauthenticated Sensitive Endpoints in API Layer
- **Files**: [api/v1/routes/vault.py#L49-L65](file:///home/insan/omnidash/api/v1/routes/vault.py#L49-L65) (`/vault/configure-drive`), [api/v1/routes/config.py#L14-L29](file:///home/insan/omnidash/api/v1/routes/config.py#L14-L29) (`/config`)
- **Mechanism**:
  While restricted to local/Tailscale IPs via [backend/factory.py](file:///home/insan/omnidash/backend/factory.py#L40-L46), any local device or compromised service on the subnet can trigger drive reconfigurations, initiate data migrations, or alter server settings.
- **Remediation**: Require admin authorization verification (`verify_typing_admin_password`) for `/vault/configure-drive` and structural config changes.

#### 7. [MEDIUM] Plaintext Credentials in SQLite Storage
- **File**: [backend/services/inbox.py#L750-L760](file:///home/insan/omnidash/backend/services/inbox.py#L750-L760)
- **Mechanism**:
  Google App Passwords for IMAP and OAuth access/refresh tokens are stored unencrypted in the `system_config` table in `omnidash.db`.
- **Remediation**: Encrypt stored secrets using an application key derived from `SECRET_KEY` via AES-256-GCM / Fernet.

---

## 3. Master Implementation Plan

The plan is organized into 5 phased work streams with zero downtime and regression-tested steps.

```mermaid
flowchart TD
    Phase1["Phase 1: Keyboard Shortcut Architecture & Scope Isolation"] --> Phase2["Phase 2: OmniReader Zen Mode Page Jump Widget"]
    Phase2 --> Phase3["Phase 3: Critical Security Hardening (XSS, Path Traversal, CSP)"]
    Phase3 --> Phase4["Phase 4: Unified Reactive State Store (OmniStore)"]
    Phase4 --> Phase5["Phase 5: Automated Verification & Test Suite"]
```

### Phase 1: Keyboard Shortcut Architecture & Scope Isolation

#### Objective
Eliminate single-key collisions (`1, 2, 3, 4`) and prevent global shortcuts from firing during modal, reader, or input interactions.

#### Actions
1. **Require Alt Modifier for Page Navigation**:
   - In [frontend/static/js/timer-global.js](file:///home/insan/omnidash/frontend/static/js/timer-global.js#L1158-L1190), change page navigation bindings to require `Alt`:
     - Dashboard: `keys: ['alt+1']`, `displayKey: 'Alt+1'` (remove bare `'1'`)
     - Profile: `keys: ['alt+2']`, `displayKey: 'Alt+2'` (remove bare `'2'`)
     - Arena: `keys: ['alt+3']`, `displayKey: 'Alt+3'` (remove bare `'3'`)
     - Vault: `keys: ['alt+4']`, `displayKey: 'Alt+4'` (remove bare `'4'`)
   - Change page cycle shortcuts to `keys: ['alt+[', 'alt+]']`.
   - Change daily ritual tray shortcut to `keys: ['alt+r', 'alt+shift+r']` (remove bare `'r'`).
2. **Implement Modal Scope Stack in `keyRegistry`**:
   - In [frontend/static/js/utils/keys.js](file:///home/insan/omnidash/frontend/static/js/utils/keys.js), add `pushScope(scopeName)` and `popScope(scopeName)`.
   - Update `handleKeydown`:
     ```javascript
     const activeScope = getActiveScope(); // 'global' by default
     // Bindings only execute if binding.scope === 'all' or binding.scope === activeScope
     ```
3. **Register OmniReader with Scoped Key Capture**:
   - In [frontend/static/js/reader.js](file:///home/insan/omnidash/frontend/static/js/reader.js), register OmniReader shortcuts inside scope `'reader'`.
   - Call `window.keyRegistry.pushScope('reader')` upon opening OmniReader, and `window.keyRegistry.popScope('reader')` upon closing.
   - Call `e.stopPropagation()` on all keydown events within the reader container.

---

### Phase 2: OmniReader Zen Mode Interactive Page Jump Widget

#### Objective
Allow smooth, intuitive page jumping in Zen mode without leaving fullscreen or triggering navigation shortcuts.

#### Actions
1. **Redesign Zen HUD Page Element**:
   - In [frontend/templates/vault.html](file:///home/insan/omnidash/frontend/templates/vault.html#L285-L300), replace the static `<span>` with an interactive, accessible control:
     ```html
     <div class="reader-zen-page-wrap" id="readerZenPageWrap">
       <button type="button" class="reader-zen-page-btn" id="readerZenPageBtn" onclick="OmniReader.startZenPageEdit()" title="Jump to page (Click or press 'g')">
         <span id="readerZenPage">Page 1 / 1</span>
       </button>
       <input type="number" id="readerZenPageInput" class="reader-zen-page-input" min="1" style="display: none;" onkeydown="OmniReader.handleZenPageInputKey(event)" onblur="OmniReader.commitZenPageEdit()">
     </div>
     ```
2. **Implement Inline Page Jump Logic**:
   - In [frontend/static/js/reader.js](file:///home/insan/omnidash/frontend/static/js/reader.js):
     - `startZenPageEdit()`: Reveals the input, sets its value to `this.currentPage`, selects the text, and focuses the input.
     - `commitZenPageEdit()`: Reads the parsed page number, validates range (`1` to `totalPages`), calls `goToPage(val)`, and toggles back to the button display.
     - Add `'g'` shortcut to immediately trigger page jump dialog / focus the input.
3. **Style Zen Page Input**:
   - In [frontend/static/css/modules/reader.css](file:///home/insan/omnidash/frontend/static/css/modules/reader.css), style `.reader-zen-page-input` with JetBrains Mono, clear active borders, and seamless background contrast.

---

### Phase 3: Critical Security Hardening

#### Objective
Remediate all identified vulnerabilities across backend services, views, and frontend renderers.

#### Actions
1. **Fix Attachment Path Traversal in Inbox**:
   - In [backend/services/inbox.py](file:///home/insan/omnidash/backend/services/inbox.py#L1545-L1570):
     ```python
     raw_filename = att.get("filename") or os.path.basename(file_path)
     clean_name = secure_filename(raw_filename)
     if not clean_name:
         clean_name = f"attachment_{int(time.time())}.dat"
     
     # Validate extension
     ext = clean_name.rsplit(".", 1)[-1].lower() if "." in clean_name else ""
     if ext not in ALLOWED_VAULT_EXTENSIONS:
         return False, f"Attachment file type .{ext} not permitted in vault", {}
     
     final_dest = os.path.realpath(os.path.join(dest_dir, clean_name))
     vault_root = os.path.realpath(get_vault_dir())
     if not final_dest.startswith(vault_root + os.sep):
         return False, "Destination path escapes vault boundaries", {}
     ```
2. **Add DOMPurify to Frontend & Sanitize Markdown Previews**:
   - Place `dompurify.min.js` (v3.2.0+) in `frontend/static/vendor/` and include it in [frontend/templates/vault.html](file:///home/insan/omnidash/frontend/templates/vault.html).
   - In [frontend/static/js/vault.js](file:///home/insan/omnidash/frontend/static/js/vault.js#L860), ensure `DOMPurify.sanitize(marked.parse(text))` is unconditionally executed.
3. **Harden Vault Raw Asset Endpoint with CSP Sandbox**:
   - In [backend/views/pages.py](file:///home/insan/omnidash/backend/views/pages.py#L184-L199):
     ```python
     @pages_bp.route("/vault/<path:filename>")
     def serve_vault_file(filename):
         ...
         ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
         if ext in ("html", "htm", "xml", "xhtml", "svg"):
             response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
             response.headers["Content-Security-Policy"] = "default-src 'none'; sandbox"
         response.headers["X-Content-Type-Options"] = "nosniff"
         return response
     ```
4. **Harden Course URLs & Link Click Handlers**:
   - In [api/v1/routes/courses.py](file:///home/insan/omnidash/api/v1/routes/courses.py), validate that all submitted URLs match `^https?://`.
   - In [frontend/static/js/app.js](file:///home/insan/omnidash/frontend/static/js/app.js), sanitize URL before opening:
     ```javascript
     if (/^https?:\/\//i.test(info.url)) {
       window.open(info.url, "_blank", "noopener,noreferrer");
     }
     ```
5. **Escape Error Message Interpolation**:
   - In [frontend/static/js/vault.js](file:///home/insan/omnidash/frontend/static/js/vault.js#L878), change `${e.message}` to `${escapeHtml(e.message)}`.

---

### Phase 4: State Management Modernization (`OmniStore`)

#### Objective
Replace ad-hoc global variables and multi-tab `localStorage` thrashing with a clean, centralized reactive state store.

#### Architecture
```
┌─────────────────────────────────────────────────────────────┐
│                    OmniStore (Reactive State)               │
├─────────────────────────────────────────────────────────────┤
│ State:                                                      │
│  - route: current view mode & active params                 │
│  - timer: status, remaining, mode, activeTask               │
│  - reader: isOpen, file, currentPage, totalPages, isZen     │
│  - sync: gdriveSyncStatus, lastSynced                       │
│  - activeModal: null | 'reader' | 'palette' | 'move'        │
├─────────────────────────────────────────────────────────────┤
│ Methods:                                                    │
│  - dispatch(action, payload)                                │
│  - subscribe(selector, callback)                            │
│  - syncWithBroadcastChannel() (Leader Election)             │
└─────────────────────────────────────────────────────────────┘
```

#### Actions
1. **Build `frontend/static/js/utils/store.js`**:
   - Create a lightweight observable store with action reducers.
   - Implement `BroadcastChannel('omnidash_state')` so that state changes (e.g. Timer start/pause, Ritual completion) propagate instantaneously to all open tabs without polling `localStorage`.
2. **Tab Leader Election for Timer**:
   - Designate one tab as the timer "Leader" using `navigator.locks` or `BroadcastChannel`. Only the leader tab ticks and writes snapshots; follower tabs simply render the shared state.
3. **Unify Active Modals with Key Registry**:
   - Whenever any modal opens (OmniReader, Command Palette, Move Modal, Help Modal), update `OmniStore.state.activeModal`.
   - `keyRegistry` checks `OmniStore.state.activeModal` and enforces isolation automatically.

---

### Phase 5: Automated Verification & Testing

#### Test Matrix
1. **Shortcut & Navigation Tests**:
   - Unit test `keyRegistry` verifying that pressing `'1'`, `'2'`, `'3'`, `'4'` does NOT trigger navigation.
   - Verify that `'alt+1'`, `'alt+2'`, `'alt+3'`, `'alt+4'` correctly navigate.
   - Test that opening OmniReader activates `'reader'` scope and suppresses all global navigation.
2. **Zen Mode Input Tests**:
   - Test clicking `#readerZenPageBtn` opens `#readerZenPageInput`.
   - Test typing numbers into the Zen page input jumps to the specified page and does not switch routes.
   - Test pressing `Escape` cancels page input editing.
3. **Security Regression Tests**:
   - Run pytest test cases for `save_attachment_to_vault` verifying that `../../evil.sh` is rejected and sanitized.
   - Verify that raw Markdown previews with `<script>` tags are sanitized by DOMPurify.
   - Verify that `/vault/test.html` returns `Content-Disposition: attachment` with sandbox CSP.
   - Verify course URLs reject `javascript:` schemes.
4. **End-to-End Suite**:
   - Run the full test suite (`pytest`) and ensure all existing and new tests pass with 100% success.

---

## 4. Verification Checklist

- [x] Page navigation shortcuts migrated from single-digit (`1, 2, 3, 4`) to `Alt+1`, `Alt+2`, `Alt+3`, `Alt+4`.
- [x] Keyboard shortcut registry updated with modal/reader scoping stack.
- [x] OmniReader traps keystrokes and stops propagation during document viewing.
- [x] Vault Zen HUD upgraded with an interactive click/type page jump widget.
- [x] Inbox attachment saving hardened with `secure_filename`, extension whitelist, and vault boundary checks.
- [x] DOMPurify self-hosted in `frontend/static/vendor/` and integrated into Markdown preview rendering.
- [x] Raw vault file serving hardened against HTML/MIME execution via CSP sandbox and attachment disposition.
- [x] Course URLs validated strictly against `http://` and `https://` protocols with `noopener,noreferrer`.
- [x] Error messages in `vault.js` escaped before injection into DOM.
- [x] Reactive state store (`OmniStore`) and BroadcastChannel tab synchronization deployed.
- [x] Full regression test suite passing.
