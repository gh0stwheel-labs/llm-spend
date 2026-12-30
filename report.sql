BEGIN;
CREATE TEMP TABLE batch AS
SELECT convert_from(decode(:'payload', 'base64'), 'UTF8')::jsonb AS doc;

CREATE TEMP TABLE charges (
    day date CHECK (day BETWEEN '2025-09-01' AND '2025-09-14'),
    channel text, model text, resource text, cents bigint NOT NULL,
    source text NOT NULL, line integer NOT NULL,
    PRIMARY KEY (day, channel, model, resource)
);
INSERT INTO charges
SELECT r.* FROM batch, jsonb_populate_recordset(NULL::charges, doc->'charges') r;

CREATE TEMP TABLE usage_counts (
    day date, channel text, model text, resource text,
    input_tokens bigint NOT NULL CHECK (input_tokens >= 0),
    PRIMARY KEY (day, channel, model, resource),
    FOREIGN KEY (day, channel, model, resource) REFERENCES charges
);
INSERT INTO usage_counts
SELECT r.* FROM batch, jsonb_populate_recordset(NULL::usage_counts, doc->'usage') r;

-- This export contract has one daily charge per channel. Reject partial snapshots.
DO $$
BEGIN
    IF EXISTS (
        WITH actual AS (
            SELECT channel, count(DISTINCT day) AS days, count(*) AS rows,
                   jsonb_build_array(sum(cents) FILTER (WHERE day < '2025-09-08'),
                                     sum(cents) FILTER (WHERE day >= '2025-09-08')) AS totals
            FROM charges GROUP BY channel
        ), expected AS (
            SELECT key AS channel, value AS totals FROM batch, jsonb_each(doc->'controls')
        )
        SELECT FROM actual FULL JOIN expected USING (channel)
        WHERE actual.totals IS DISTINCT FROM expected.totals OR days <> 14 OR rows <> 14
    ) OR (SELECT count(*) FROM charges) <> 84 THEN
        RAISE EXCEPTION 'Incomplete export or weekly billing control mismatch';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS snapshots (
    id text PRIMARY KEY, loaded_at timestamptz DEFAULT now(), payload jsonb NOT NULL
);
INSERT INTO snapshots SELECT :'revision', now(), doc FROM batch ON CONFLICT DO NOTHING;

WITH facts AS (
    SELECT c.*, b.doc->'owners'->>resource AS team, u.input_tokens
    FROM charges c LEFT JOIN usage_counts u USING (day,channel,model,resource)
    CROSS JOIN batch b
)
SELECT jsonb_agg(facts ORDER BY day, channel) FROM facts;
COMMIT;
