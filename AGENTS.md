# OmniDash Workspace Rules

Before modifying any UI, typography, Dashboard, Calendar, Contests, Inbox, or Google sync logic in `/home/insan/omnidash`, read and follow the project skill at [omnidash-ui-conventions](.agents/skills/omnidash-ui-conventions/SKILL.md).

## Non-Negotiable Constraints
1. **No Dotted-Zero Time Font**: Use `.font-time.tabular` (`--font-time`, self-hosted `'Ubuntu Sans'` with `tnum`/`lnum`) on every clock, timer, countdown, calendar time, timestamp, and numeric counter. Never use `font-mono` (`JetBrains Mono`) for time displays.
2. **Minimalist Signal Over Noise**:
   - `TopBar`: inline `<svg>` logo only (no `OMNIDASH` text), no `[ / ]` pill, no PC stats (`CPU`/`RAM`/`uptime`).
   - `DashboardPage`: single combined top card containing greeting/date, ticking clock with quote directly underneath, and the reverse counter. Do not add redundant KPI cards (`Pending Tasks`, `Inbox Queue`, `Courses / Contests`, `Google Sync`), fake paths (`~/dashboard`), or profile subtitles.
3. **Tasks + Calendar Dual-Sync**: Adding a contest from the Contests tab or saving an Inbox candidate must always add to both `deadlines` and `timetable_events` and refresh `WeeklyTimetable`.
4. **Offline-First & Test Isolation**: Self-host all fonts/assets in `v2/frontend/public/` (zero external CDNs). Run backend tests against `omnidash_test` (`./venv/bin/python -m pytest v2/tests/ --ignore=v2/tests/e2e -q`) and frontend checks with `npx tsc -b && npm run build`.
