-- Canonicalize the two row-comparison predicates through PostgreSQL's own parser.
-- pg_dump deparses ROW equality as nested AND; reparse once so exact policy-body
-- digests are stable across restore. Do not change roles, commands or predicates.
DO $migration$
DECLARE
    item record;
    statement text;
BEGIN
    FOR item IN
        SELECT namespace.nspname, relation.relname, policy.polname,
               pg_get_expr(policy.polqual, policy.polrelid) AS qualifier,
               pg_get_expr(policy.polwithcheck, policy.polrelid) AS check_expression
        FROM pg_policy policy
        JOIN pg_class relation ON relation.oid=policy.polrelid
        JOIN pg_namespace namespace ON namespace.oid=relation.relnamespace
        WHERE namespace.nspname='tool_execution'
          AND (relation.relname,policy.polname) IN (
              ('record_follow_up_shares','follow_up_share_issue'),
              ('record_follow_up_acceptances','follow_up_shared_acceptance'))
    LOOP
        statement := format('ALTER POLICY %I ON %I.%I',item.polname,item.nspname,item.relname);
        IF item.qualifier IS NOT NULL THEN
            statement := statement || format(' USING (%s)',item.qualifier);
        END IF;
        IF item.check_expression IS NOT NULL THEN
            statement := statement || format(' WITH CHECK (%s)',item.check_expression);
        END IF;
        EXECUTE statement;
    END LOOP;
END
$migration$;
