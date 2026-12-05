# OmniDash v2 — Terminal 4-Theme Design System

## 1. Visual Philosophy
OmniDash blends a **calm, high-contrast terminal instrument panel** aesthetic with **ergonomic, modern workspace layouts**:
- **Surfaces**: Deep neutral dark surfaces (`#0b0c0e` canvas, `#111214` card, `#17191c` elevated modals/headers) with crisp minimalist `1px` hairlines (`#23262b`, `#363b42`) and a centered top-middle accent glow (`ellipse 36% 210px at 50% 0%`) + `1px` top hairline.
- **4 Per-Section Themes & Tab Shortcuts**: Driven dynamically by `body[data-section]` in [`v2/frontend/src/App.tsx`](../frontend/src/App.tsx) and [`v2/frontend/src/styles/tokens.css`](../frontend/src/styles/tokens.css), updating `--sec-accent`, `--sec-text-accent`, `--sec-on-accent`, `--sec-soft`, `--sec-border`, and the top-middle ambient gradient. Users can cycle main tabs quickly via `[` and `]` (in addition to `Alt+1..5`).

---

## 2. Section Accent Palette

| Section | Route | `data-section` | Accent (`--sec-accent`) | Text Accent (`--sec-text-accent`) | Button Ink (`--sec-on-accent`) |
|---|---|---|---|---|---|
| **Dashboard** | `/` | `dashboard` | `#00ff88` | `#00ff88` | `#0b0c0e` |
| **Profile & Projects** | `/profile` | `profile` | `#6ea8fe` | `#6ea8fe` | `#0b0c0e` |
| **Practice Arena** | `/arena` | `arena` | `#9d4edd` | `#c77dff` | `#ffffff` |
| **Drive Vault** | `/vault` | `vault` | `#eab308` | `#eab308` | `#0b0c0e` |
| **Connections & Settings** | `/reference` | `reference` | `#58a6ff` | `#58a6ff` | `#0b0c0e` |

---

## 3. Core CSS Tokens (`tokens.css`)

```css
--bg: #0b0c0e;        /* page canvas */
--surface: #111214;   /* card / panel surface */
--surface-2: #17191c; /* elevated dialog / header / hover */
--surface-3: #1e2126; /* active hover */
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
- **Tabular Metrics**: Use `.font-mono.tabular` on clocks, XP counters, countdowns, and latencies so numbers never jitter.
- **Sanitization & External Links**: Sanitize rich HTML/Markdown/KaTeX via `DOMPurify` before rendering; guard external `<a>` tags with `isSafeHttpUrl()` and `rel="noopener noreferrer"`.
