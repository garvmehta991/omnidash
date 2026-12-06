---
name: omnidash-ui-conventions
description: >-
  Enforces OmniDash UI, typography, minimalist signal-over-noise, and schedule
  sync conventions. Use whenever editing OmniDash frontend components, CSS
  tokens, Dashboard layout, TopBar, WeeklyTimetable, Contests, Inbox, or Google
  Drive syncing.
---

# OmniDash UI & Workflow Conventions

Follow these persistent design and behavior rules across every edit in OmniDash:

## 1. Typography: Never Use Dotted-Zero Fonts for Time or Counters
- **Rule**: Fonts that render `0` with a dot or slash in the middle (such as `JetBrains Mono` or `Share Tech Mono`) MUST NOT be used for clocks, countdowns, focus timers, calendar axis/event times, due timestamps, or numeric counters.
- **Implementation**:
  - Always use `.font-time.tabular` (`--font-time`: self-hosted `'Ubuntu Sans'` in `v2/frontend/public/fonts/fonts.css` with `font-variant-numeric: tabular-nums lining-nums; font-feature-settings: "tnum" 1, "lnum" 1;`).
  - Reserve `--font-mono` (`JetBrains Mono`) strictly for source code snippets, `<kbd>` shortcut chips, and short course code identifiers.
  - Format deadline timestamps cleanly in IST (e.g., `Dec 18, 23:59`) instead of raw ISO `+05:30` strings.

## 2. Signal Over Noise: Remove Extra Redundant Information
- **Top Bar (`TopBar.tsx`)**:
  - Render ONLY the inline `<svg>` brand mark on the left button — do NOT print `OMNIDASH` text next to it.
  - Do NOT display the `[ / ]` keybinding chip in the navigation bar.
  - Do NOT display PC hardware telemetry (`CPU %`, `RAM`, `uptime`, or `LIVE` pill) anywhere in the top bar.
- **Dashboard Hero (`DashboardPage.tsx`)**:
  - Combine the greeting/date, live ticking clock, daily quote, and reverse counter inside **one single unified `<Card>`**.
  - Place the ticking IST clock prominently with the daily quote directly underneath it.
  - Do NOT add redundant stat tiles (`Pending Tasks`, `Inbox Queue`, `Courses / Contests`, `Google Sync`), fake terminal breadcrumbs (`~/dashboard`), `T-MINUS // REVERSE COUNTER` eyebrows, `LVL/XP` badges, or profile `batch · target_role` subtitles on the Dashboard.

## 3. Dual-Sync to Tasks and Calendar
- **Contests (`ContestsCoursesCard.tsx` + `academic.py`)**: Adding a contest from the Contests tab MUST create both a Task (`deadlines`) and a Calendar event (`timetable_events`) directly via `schedule_sync.py` (`add_to_calendar: true`), and immediately refresh `WeeklyTimetable`.
- **Inbox (`InboxCard.tsx` + `inbox.py`)**: Saving an Inbox candidate MUST add it to both Tasks (`deadlines`) and Calendar (`timetable_events`, `add_to_calendar: true` by default) and immediately refresh `WeeklyTimetable`.
- Keep `WeeklyTimetable` extended through `24:00` (`END_HOUR = 24`) so `23:00–23:59` end-of-day deadlines and late-night contests display without clipping.

## 4. Google Drive Sync & Offline Assets
- **Primary Folder**: `Class Work` (`1Co78pDlkbp7Ins1l8Mk4dhZi2yKoDB1k`) maps to `/Class Work` in Vault and must sync subfolders recursively (while skipping cross-drive shortcuts to avoid quota exhaustion).
- **Zero External CDNs**: Keep all fonts and vendor scripts strictly self-hosted under `v2/frontend/public/`.
