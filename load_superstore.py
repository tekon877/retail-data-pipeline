"""Load the Sample Superstore CSV into the retail_db PostgreSQL database.

Pipeline:  extract (read CSV) -> clean (fix text and dates) -> build tables
(split into customers, products, orders, order_items) -> load (one transaction).

Usage:
    python load_superstore.py data/superstore.csv --dry-run   # everything except the database
    python load_superstore.py data/superstore.csv             # load into PostgreSQL

The database password is read from the RETAIL_DB_PASSWORD environment variable.
Never write a password into this file: it goes on GitHub.
"""
import os
import sys
from decimal import Decimal

import pandas as pd

DB_USER = "retail_admin"
DB_HOST = "127.0.0.1"
DB_PORT = 5432
DB_NAME = "retail_db"


# ---------------------------------------------------------------- extract
def extract(path):
    """Read the CSV with every column as text.

    dtype=str stops pandas guessing types, which can silently damage values
    (for example, turning a code like '01510' into the number 1510).
    keep_default_na=False stops pandas turning text such as 'NA' into a missing value.
    """
    return pd.read_csv(path, dtype=str, keep_default_na=False)


# ------------------------------------------------------------------ clean
def clean_text(series):
    """Replace non-breaking spaces, collapse repeated spaces, trim the ends."""
    return (
        series.str.replace(" ", " ", regex=False)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )


def parse_mixed_dates(series):
    """Parse a column that mixes two month-first styles: '11-08-2016' and '4/15/2017'.

    Each style is parsed with its own explicit format. Parsing the whole column in one
    go would either fail or quietly misread some rows.
    """
    dashed = series.str.contains("-", regex=False)
    dash_dates = pd.to_datetime(series.where(dashed), format="%m-%d-%Y")
    slash_dates = pd.to_datetime(series.where(~dashed), format="%m/%d/%Y")
    return dash_dates.fillna(slash_dates)


def clean(df):
    df = df.copy()

    for col in df.columns:
        df[col] = clean_text(df[col])

    empty_cells = int((df == "").sum().sum())
    if empty_cells:
        raise ValueError(f"{empty_cells} empty cells found after cleaning")

    df["Order Date"] = parse_mixed_dates(df["Order Date"])
    df["Ship Date"] = parse_mixed_dates(df["Ship Date"])
    if df[["Order Date", "Ship Date"]].isna().any().any():
        raise ValueError("some dates could not be parsed")

    df["Row ID"] = df["Row ID"].astype(int)
    df["Quantity"] = df["Quantity"].astype(int)
    # Decimal keeps the exact digits from the file; float could introduce rounding noise.
    for col in ["Sales", "Discount", "Profit"]:
        df[col] = df[col].map(Decimal)

    shipped_early = int((df["Ship Date"] < df["Order Date"]).sum())
    if shipped_early:
        raise ValueError(f"{shipped_early} rows ship before they were ordered")

    return df


# ------------------------------------------------------------ build tables
def require_unique(table, columns, name):
    duplicated = int(table.duplicated(subset=columns).sum())
    if duplicated:
        raise ValueError(f"{name}: {duplicated} duplicate keys on {columns}")


def build_tables(df):
    """Split the flat file into the four tables of the schema."""
    customers = (
        df[["Customer ID", "Segment"]]
        .drop_duplicates()
        .rename(columns={"Customer ID": "customer_id", "Segment": "segment"})
    )
    require_unique(customers, ["customer_id"], "customers")

    orders = (
        df[["Order ID", "Customer ID", "Order Date", "Ship Date", "Ship Mode",
            "City", "State", "Region", "Country"]]
        .drop_duplicates()
        .rename(columns={
            "Order ID": "order_id", "Customer ID": "customer_id",
            "Order Date": "order_date", "Ship Date": "ship_date",
            "Ship Mode": "ship_mode", "City": "city", "State": "state",
            "Region": "region", "Country": "country",
        })
    )
    orders["order_date"] = orders["order_date"].dt.date
    orders["ship_date"] = orders["ship_date"].dt.date
    require_unique(orders, ["order_id"], "orders")

    products = (
        df[["Product ID", "Product Name", "Category", "Sub-Category"]]
        .drop_duplicates()
        .rename(columns={
            "Product ID": "product_id", "Product Name": "product_name",
            "Category": "category", "Sub-Category": "sub_category",
        })
    )
    require_unique(products, ["product_id", "product_name"], "products")

    # Order lines still carry product_id and product_name here. The database hands out
    # product_key when the products are inserted, so we look the key up after that.
    items = df[["Row ID", "Order ID", "Product ID", "Product Name",
                "Sales", "Quantity", "Discount", "Profit"]].rename(columns={
        "Row ID": "row_id", "Order ID": "order_id",
        "Product ID": "product_id", "Product Name": "product_name",
        "Sales": "sales", "Quantity": "quantity",
        "Discount": "discount", "Profit": "profit",
    })
    require_unique(items, ["row_id"], "order_items")

    return {"customers": customers, "products": products,
            "orders": orders, "items": items}


def attach_product_keys(items, lookup):
    """Replace (product_id, product_name) on each order line with the product_key."""
    merged = items.merge(
        lookup, on=["product_id", "product_name"], how="left", validate="many_to_one"
    )
    if merged["product_key"].isna().any():
        raise ValueError("some order lines have no matching product")
    merged["product_key"] = merged["product_key"].astype(int)
    return merged.drop(columns=["product_id", "product_name"])[
        ["row_id", "order_id", "product_key", "sales", "quantity", "discount", "profit"]
    ]


# ------------------------------------------------------------------- load
def make_engine():
    from sqlalchemy import create_engine
    from sqlalchemy.engine import URL

    try:
        password = os.environ["RETAIL_DB_PASSWORD"]
    except KeyError:
        sys.exit("Set the RETAIL_DB_PASSWORD environment variable first.")
    url = URL.create("postgresql+psycopg2", username=DB_USER, password=password,
                     host=DB_HOST, port=DB_PORT, database=DB_NAME)
    return create_engine(url)


def load(engine, tables, expected):
    """Write all four tables in ONE transaction: either everything loads or nothing does."""
    from sqlalchemy import text

    with engine.begin() as conn:
        # Emptying first makes the script safe to re-run without duplicating rows.
        conn.execute(text(
            "TRUNCATE order_items, orders, products, customers RESTART IDENTITY CASCADE"))

        tables["customers"].to_sql("customers", conn, if_exists="append", index=False)
        tables["products"].to_sql("products", conn, if_exists="append", index=False)

        lookup = pd.read_sql(
            text("SELECT product_key, product_id, product_name FROM products"), conn)
        items = attach_product_keys(tables["items"], lookup)

        tables["orders"].to_sql("orders", conn, if_exists="append", index=False)
        items.to_sql("order_items", conn, if_exists="append", index=False,
                     method="multi", chunksize=1000)

        # Verify inside the transaction. Raising here rolls everything back.
        for name in ("customers", "products", "orders", "order_items"):
            count = conn.execute(text(f"SELECT COUNT(*) FROM {name}")).scalar_one()
            if count != expected[name]:
                raise RuntimeError(f"{name}: loaded {count} rows, expected {expected[name]}")
            print(f"  {name}: {count} rows")
        total_sales, total_profit = conn.execute(
            text("SELECT SUM(sales), SUM(profit) FROM order_items")).one()
        if total_sales != expected["sales"] or total_profit != expected["profit"]:
            raise RuntimeError("sales or profit totals differ from the CSV")
        print(f"  total sales {total_sales}, total profit {total_profit} match the CSV")


# ------------------------------------------------------------------- main
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry_run = "--dry-run" in sys.argv
    if len(args) != 1:
        sys.exit("Usage: python load_superstore.py PATH_TO_CSV [--dry-run]")

    raw = extract(args[0])
    print(f"read {len(raw)} rows, {raw.shape[1]} columns")
    df = clean(raw)
    print("cleaned: text tidied, dates parsed, numbers converted")
    tables = build_tables(df)
    expected = {
        "customers": len(tables["customers"]),
        "products": len(tables["products"]),
        "orders": len(tables["orders"]),
        "order_items": len(tables["items"]),
        "sales": df["Sales"].sum(),
        "profit": df["Profit"].sum(),
    }
    for name in ("customers", "products", "orders"):
        print(f"  {name}: {len(tables[name])} rows ready")
    print(f"  order_items: {len(tables['items'])} rows ready")

    if dry_run:
        print("dry run: nothing was written to the database")
        return

    load(make_engine(), tables, expected)
    print("done")


if __name__ == "__main__":
    main()
