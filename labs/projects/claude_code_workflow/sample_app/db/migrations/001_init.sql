-- 001_init.sql  (APPLIED in production — do not edit; add 002_*.sql instead)
-- up:
CREATE TABLE orders (
    id          TEXT PRIMARY KEY,
    created_at  TEXT NOT NULL,
    total_cents INTEGER NOT NULL CHECK (total_cents >= 0)
);
-- down:
DROP TABLE orders;
