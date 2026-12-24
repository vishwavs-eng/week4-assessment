-- Read-only user for the assistant. Change this password outside local demo use.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT FROM pg_roles WHERE rolname = 'assistant_readonly'
    ) THEN
        CREATE ROLE assistant_readonly
            LOGIN PASSWORD 'assistant_readonly_password';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE orders TO assistant_readonly;
GRANT USAGE ON SCHEMA public TO assistant_readonly;
GRANT SELECT ON TABLE orders, order_items TO assistant_readonly;

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT ON TABLES TO assistant_readonly;

REVOKE CREATE ON SCHEMA public FROM assistant_readonly;
