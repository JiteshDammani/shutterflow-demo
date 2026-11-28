# ShutterFlow — PRD

## Original problem statement
Android-only photography/cinematography business app: inquiries, quotations (PDF, WhatsApp), bookings with configurable daily capacity (default 3), calendar (month/week/day with counts), team members with multiple roles, assignments with overlap prevention, client & team payment installments, payment/assignment/delivery WhatsApp messages from templates, event prep checklists, deliverables with Google Drive links & history, expenses & profit (accrual vs cash), reminders/notifications, reports, centralized editable settings & branding, data integrity, audit, backup. No hardcoded business values.

## User choices
- Emergent-managed Google Sign-In
- Owner + staff with limited access (staff: no quotations, payments, expenses, reports, settings)
- Default currency INR (₹), editable

## Architecture
- Expo Router (SDK 58) app, tabs: Home, Calendar, Work, More; stack screens for clients, quotes, bookings, team, reports, reminders, settings
- FastAPI single `server.py`, Supabase Postgres (via `pgdb.py`); all config in `settings` doc (key "main") merged over DEFAULT_SETTINGS
- Auth: Emergent Google session → `user_sessions`; first user = owner; staff via `settings.staff_emails`; others pending
- Capacity & assignment checks done at save time under asyncio locks (single-process server); quote conversion claimed atomically
- WhatsApp: wa.me deep link + user confirmation ("sent" only recorded when user confirms); share sheet fallback
- PDF via expo-print + expo-sharing; backup JSON via expo-file-system; local reminders via expo-notifications
- Logo stored as small data-URI in settings (≤400KB)

## Implemented (2026-11-28)
- Branding: original aperture icon/splash/logo, Plus Jakarta Sans, graphite + amber theme
- Clients (duplicate phone review, archive), quotation-first or client-first
- Quotations: services/packages/custom items, discount, tax, advance, terms, numbering, revisions on edit of sent quotes, duplicate, status, PDF, WhatsApp, convert
- Bookings: capacity warn/block (configurable limit & counted statuses), reschedule conflict checks, cancel frees team
- Calendar month/week/day with count badges, full-day styling, type/status filters
- Team: roles, per-role default rates, availability by date/time, assignment rate editable, individual WhatsApp messages
- Client payments (void with reason, cumulative receipts), team payments, expenses, finance summary (profit vs cash)
- Prep checklist (from settings + event-specific), deliverables with stages, links (validation, replace history)
- Dashboard, reminders (+ scheduled local notifications with permission flow), reports with PDF export, backup export
- Activity/audit log; staff activity view hides financial entries
- Settings: identity, currency, region, rules, toggles, reminders, all lists, services/packages/checklist, terms & templates, staff access

## Backlog
- P1: CSV export of reports; client-facing payment schedule/due dates per installment
- P1: Multi-day events / overnight time ranges
- P2: Object storage for logo/attachments; Google Drive API upload; WhatsApp Business API sending
- P2: Granular staff permissions

## 2026-11-28 — Owner access fix
- Real owner stuck on "Access pending": test owner had claimed first-user slot. Fixed: backend env OWNER_EMAILS (shreejeegas@gmail.com) always owner; when set, first-sign-in no longer auto-claims owner.
- Pending screen: "Check access again" button with loading + still-pending message.
