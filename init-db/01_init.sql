CREATE TABLE orders (
    id SERIAL PRIMARY KEY,
    customer_email TEXT NOT NULL,
    amount NUMERIC(10, 2),
    status TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);
INSERT INTO orders (customer_email, amount, status)
VALUES ('user1@example.com', 1200.50, 'paid'),
    ('user2@example.com', 450.00, 'pending'),
    ('user3@example.com', 899.00, 'paid');
-- Strictly read-only role (cannot start with pg_)
CREATE ROLE sentinel_ro WITH LOGIN PASSWORD 'readonly_pass';
GRANT CONNECT ON DATABASE appdb TO sentinel_ro;
GRANT pg_read_all_stats TO sentinel_ro;
GRANT USAGE ON SCHEMA public TO sentinel_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO sentinel_ro;