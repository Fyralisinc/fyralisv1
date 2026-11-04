-- Bounded read receipts freeze issued Goal pages for native and ordinary replay.
ALTER TABLE semantic_runs.runs ADD COLUMN goal_lookups jsonb NOT NULL DEFAULT '[]'::jsonb;
