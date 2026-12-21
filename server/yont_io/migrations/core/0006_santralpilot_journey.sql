-- The synthetic case snapshot and its bounded display/execution history belong to one run.
-- Existing trials retain their original evidence without being assigned retrospective geometry.
ALTER TABLE sw_sp_run ADD COLUMN journey jsonb;
