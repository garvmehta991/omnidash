# OmniDash v2 — Terminal 4-Theme Design System

## 1. Visual Philosophy
OmniDash blends a **calm, high-contrast terminal instrument panel** aesthetic with **ergonomic, modern workspace layouts**:
- **Surfaces**: Deep neutral dark embedded terminal surfaces (`#0b0c0e` canvas & cards, `#121417` / `#191c21` elevated dialogs/hover) with crisp minimalist `1px` hairlines (`#23262b`, `#363b42`) and a centered radial ambient glow (`ellipse 56% 48% at 50% 50%`).
- **Section Themes & Tab Shortcuts**: Driven dynamically by `body[data-section]` in [`v2/frontend/src/App.tsx`](../frontend/src/App.tsx) and [`v2/frontend/src/styles/tokens.css`](../frontend/src/styles/tokens.css), updating `--sec-accent`, `--sec-text-accent`, `--sec-on-accent`, `--sec-soft`, `--sec-border`, and the centered ambient gradient. Users can navigate tabs via `Alt+1..5` (or `[` / `]`).

---

## 2. Section Accent Palette

| Section | Route | `data-section` | Accent (`--sec-accent`) | Text Accent (`--sec-text-accent`) | Button Ink (`--sec-on-accent`) |
|---|---|---|---|---|---|
| **Dashboard** | `/` | `dashboard` | `#00ff88` | `#00ff88` | `#0b0c0e` |
| **Profile & Projects** | `/profile` | `profile` | `#6ea8fe` | `#6ea8fe` | `#0b0c0e` |
| **Practice Arena** | `/arena` | `arena` | `#ff4757` | `#ff6b6b` | `#0b0c0e` |
| **Drive Vault** | `/vault` | `vault` | `#eab308` | `#eab308` | `#0b0c0e` |
| **Connections & Settings** | `/reference` | `reference` | `#a855f7` | `#c084fc` | `#0b0c0e` |

---

## 3. Core CSS Tokens (`tokens.css`)

```css
--bg: #0b0c0e;        /* page canvas */
--surface: #0b0c0e;   /* embedded panel surface */
--surface-2: #121417; /* elevated dialog / hover */
--surface-3: #191c21; /* active hover */
--line: #23262b;      /* default hairline border */
--line-hi: #363b42;   /* emphasized border */
--text: #e7e9ee;      /* primary foreground */
--text-muted: #c4c7c5;
--text-dim: #9aa1ab;
--text-faint: #6b7280;
--ok: #3fb950;
--warn: #d29922;
--danger: #f85149;
--info: #58a6ff;
```

---

## 4. Shared UI Primitives (`v2/frontend/src/components/ui/`)
Always reuse existing UI primitives rather than duplicating markup or inline modal code:
- **`Primitives.tsx`**: `Button` (`primary`, `tonal`, `outlined`, `ghost`, `danger`), `Card`, `Badge`, `PillTabs`, `Input`, `Select`, `Textarea`, `EmptyState`.
- **`Modal.tsx`**: Accessible dialog with Esc key handling via `keyRegistry.pushScope('modal')`.
- **`Toast.tsx`**: Non-blocking bottom-left notifications via `useToast().showToast(msg, variant)` (never use `window.alert()`).

---

## 5. Typography, Offline Assets & Safety Rules
- **Zero External CDNs**: Fonts (`/fonts/fonts.css`) and libraries (`/vendor/{dompurify,highlight,marked,katex,pdfjs}`) load strictly from `v2/frontend/public/`.
- **Clean Time & Tabular Metrics (No Dotted Zeros)**: Use `.font-time.tabular` (`--font-time`: self-hosted `'Ubuntu Sans'` with `tnum` + `lnum` and open `0`) on all clocks, countdowns, timers, timetable hours, due dates, and numeric counters. Reserve `.font-mono` (`JetBrains Mono`) for code snippets, `<kbd>`, and short course codes.
- **Minimalist TopBar & Unified Dashboard Card**: Render the brand logo as an inline `<svg>` without `OMNIDASH` text, omit PC telemetry (`CPU`/`uptime`) and `[ / ]` hints from the top bar, and keep the Dashboard hero as a single combined card (greeting/date, ticking clock + quote below it, and reverse counter without redundant KPI tiles).
- **Sanitization & External Links**: Sanitize rich HTML/Markdown/KaTeX via `DOMPurify` before rendering; guard external `<a>` tags with `isSafeHttpUrl()` and `rel="noopener noreferrer"`.
