ALTER TABLE tool_execution.analytics_preference_events
    DROP CONSTRAINT analytics_preference_events_domain_check,
    ADD CONSTRAINT analytics_preference_events_domain_check
        CHECK (domain IN ('procurement', 'inventory', 'receivables', 'sales'));
