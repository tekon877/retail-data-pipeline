-- Project 1 schema: retail database
-- Safe to re-run: it drops and rebuilds the four tables.
DROP TABLE IF EXISTS order_items, orders, products, customers CASCADE;

CREATE TABLE customers (
    customer_id  TEXT PRIMARY KEY,
    segment      TEXT NOT NULL
);

CREATE TABLE products (
    product_key   SERIAL PRIMARY KEY,
    product_id    TEXT NOT NULL,
    product_name  TEXT NOT NULL,
    category      TEXT NOT NULL,
    sub_category  TEXT NOT NULL,
    UNIQUE (product_id, product_name)
);

CREATE TABLE orders (
    order_id     TEXT PRIMARY KEY,
    customer_id  TEXT NOT NULL REFERENCES customers (customer_id),
    order_date   DATE NOT NULL,
    ship_date    DATE NOT NULL,
    ship_mode    TEXT NOT NULL,
    city         TEXT NOT NULL,
    state        TEXT NOT NULL,
    region       TEXT NOT NULL,
    country      TEXT NOT NULL,
    CHECK (ship_date >= order_date)
);

CREATE TABLE order_items (
    row_id       INTEGER PRIMARY KEY,
    order_id     TEXT NOT NULL REFERENCES orders (order_id),
    product_key  INTEGER NOT NULL REFERENCES products (product_key),
    sales        NUMERIC(12,4) NOT NULL CHECK (sales >= 0),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    discount     NUMERIC(3,2) NOT NULL CHECK (discount BETWEEN 0 AND 1),
    profit       NUMERIC(12,4) NOT NULL
);

CREATE INDEX idx_orders_customer ON orders (customer_id);
CREATE INDEX idx_orders_date     ON orders (order_date);
CREATE INDEX idx_items_order     ON order_items (order_id);
CREATE INDEX idx_items_product   ON order_items (product_key);
