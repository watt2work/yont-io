ALTER TABLE sw_user
    ADD COLUMN ai_daily_quota integer CHECK (ai_daily_quota BETWEEN 1 AND 1000);
