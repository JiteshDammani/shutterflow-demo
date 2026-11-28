-- ShutterFlow schema for Supabase (Postgres).
-- OPTIONAL: the backend creates all of this automatically on first start.
-- Run it in Supabase > SQL Editor only if you want to create the tables yourself first.
-- Each collection is a table: seq (identity) + doc (jsonb).
-- Row Level Security is enabled with no policies, so the public/anon API can't read
-- these tables; the FastAPI backend connects directly as the postgres role.

CREATE TABLE IF NOT EXISTS "users" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "users" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_users_email" ON "users" ((doc->>'email'));
CREATE UNIQUE INDEX IF NOT EXISTS "ix_users_user_id" ON "users" ((doc->>'user_id'));

CREATE TABLE IF NOT EXISTS "user_sessions" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "user_sessions" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_user_sessions_token" ON "user_sessions" ((doc->>'session_token'));
CREATE INDEX IF NOT EXISTS "ix_user_sessions_uid" ON "user_sessions" ((doc->>'user_id'));
-- (TTL index on user_sessions replaced by the hourly purge in server.py)

CREATE TABLE IF NOT EXISTS "clients" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "clients" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_clients_id" ON "clients" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_clients_phone" ON "clients" ((doc->>'phone_key'));

CREATE TABLE IF NOT EXISTS "quotations" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "quotations" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_quotations_id" ON "quotations" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_quotations_cid" ON "quotations" ((doc->>'client_id'));

CREATE TABLE IF NOT EXISTS "bookings" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "bookings" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_bookings_id" ON "bookings" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_bookings_date" ON "bookings" ((doc->>'event_date'));
CREATE INDEX IF NOT EXISTS "ix_bookings_cid" ON "bookings" ((doc->>'client_id'));

CREATE TABLE IF NOT EXISTS "assignments" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "assignments" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_assignments_id" ON "assignments" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_assignments_bid" ON "assignments" ((doc->>'booking_id'));
CREATE INDEX IF NOT EXISTS "ix_assignments_mid" ON "assignments" ((doc->>'member_id'));

CREATE TABLE IF NOT EXISTS "team_members" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "team_members" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_team_members_id" ON "team_members" ((doc->>'id'));

CREATE TABLE IF NOT EXISTS "client_payments" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "client_payments" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_client_payments_id" ON "client_payments" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_client_payments_bid" ON "client_payments" ((doc->>'booking_id'));

CREATE TABLE IF NOT EXISTS "team_payments" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "team_payments" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_team_payments_id" ON "team_payments" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_team_payments_aid" ON "team_payments" ((doc->>'assignment_id'));

CREATE TABLE IF NOT EXISTS "expenses" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "expenses" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_expenses_id" ON "expenses" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_expenses_bid" ON "expenses" ((doc->>'booking_id'));

CREATE TABLE IF NOT EXISTS "deliverables" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "deliverables" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_deliverables_id" ON "deliverables" ((doc->>'id'));
CREATE INDEX IF NOT EXISTS "ix_deliverables_bid" ON "deliverables" ((doc->>'booking_id'));

CREATE TABLE IF NOT EXISTS "activities" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "activities" ENABLE ROW LEVEL SECURITY;
CREATE INDEX IF NOT EXISTS "ix_activities_bid" ON "activities" ((doc->>'booking_id'));
CREATE INDEX IF NOT EXISTS "ix_activities_cid" ON "activities" ((doc->>'client_id'));

CREATE TABLE IF NOT EXISTS "settings" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "settings" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_settings_key" ON "settings" ((doc->>'key'));

CREATE TABLE IF NOT EXISTS "counters" (seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, doc jsonb NOT NULL);
ALTER TABLE "counters" ENABLE ROW LEVEL SECURITY;
CREATE UNIQUE INDEX IF NOT EXISTS "ix_counters_key" ON "counters" ((doc->>'key'));

-- Optional: purge expired sessions in the database itself (needs the pg_cron extension)
-- select cron.schedule('purge-sessions','0 * * * *',$$delete from user_sessions where (doc->'expires_at'->>'__dt__')::timestamptz < now()$$);
