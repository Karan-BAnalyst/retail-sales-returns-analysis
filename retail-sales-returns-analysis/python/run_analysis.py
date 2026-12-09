"""Clean the bundled CSVs, load SQLite, and export the SQL views to CSV."""

import argparse
import csv
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = PROJECT_DIR / "raw-data"
START_DATE = date(2026, 1, 1)
END_DATE = date(2026, 6, 30)


def read_csv(filename):
    with (RAW_DATA_DIR / filename).open(encoding="utf-8-sig", newline="") as file:
        return [
            {field: value.strip() for field, value in row.items()}
            for row in csv.DictReader(file)
        ]


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def clean_sales(products, rows, rejected):
    clean = {}
    order_keys = {}
    for row in rows:
        line_id = row["line_id"]
        order_id = row["order_id"]
        product_id = row["product_id"]
        channel = row["channel"].title()
        status = row["status"].title()
        try:
            order_date = date.fromisoformat(row["order_date"])
            units = int(row["units"])
            price = int(row["unit_price_cents"])
            if not START_DATE <= order_date <= END_DATE:
                raise ValueError("date outside the reporting window")
            if not line_id or not order_id or product_id not in products:
                raise ValueError("missing key or unknown product")
            if units < 1 or price < 1:
                raise ValueError("non-positive units or price")
            if channel not in {"Online", "Store"} or status not in {"Fulfilled", "Cancelled"}:
                raise ValueError("unknown channel or status")
        except ValueError:
            rejected["sales_invalid"] += 1
            continue

        record = (line_id, order_id, order_date.isoformat(), product_id,
                  channel, status, units, price)
        if line_id in clean:
            reason = "sales_duplicate" if clean[line_id] == record else "sales_conflict"
            rejected[reason] += 1
            continue
        order_key = (order_date, channel, status)
        if order_id in order_keys and order_keys[order_id] != order_key:
            rejected["sales_conflict"] += 1
            continue
        clean[line_id] = record
        order_keys[order_id] = order_key
    return clean


def clean_returns(sales, rows, rejected):
    clean = {}
    returned_by_line = Counter()
    # Preserve file order when applying the quantity cap.
    for row in rows:
        return_id = row["return_id"]
        line_id = row["line_id"]
        sale = sales.get(line_id)
        try:
            return_date = date.fromisoformat(row["return_date"])
            units_returned = int(row["units_returned"])
            if not return_id or not sale or sale[5] != "Fulfilled" or units_returned < 1:
                raise ValueError("missing key, ineligible sale, or invalid quantity")
            age = (return_date - date.fromisoformat(sale[2])).days
            if not 0 <= age <= 30:
                raise ValueError("return outside the 30-day window")
        except ValueError:
            rejected["returns_invalid"] += 1
            continue

        record = (return_id, line_id, return_date.isoformat(), units_returned)
        if return_id in clean:
            reason = "returns_duplicate" if clean[return_id] == record else "returns_conflict"
            rejected[reason] += 1
            continue
        if returned_by_line[line_id] + units_returned > sale[6]:
            rejected["returns_invalid"] += 1
            continue
        clean[return_id] = record
        returned_by_line[line_id] += units_returned
    return clean


def prepare_data():
    products = {}
    for row in read_csv("products_raw.csv"):
        product_id = row["product_id"]
        price = int(row["list_price_cents"])
        if (not product_id or product_id in products or not row["product_name"]
                or not row["category"] or price < 1):
            raise ValueError(f"Invalid product catalog record {product_id!r}")
        products[product_id] = (product_id, row["product_name"], row["category"], price)

    sales_rows = read_csv("sales_raw.csv")
    return_rows = read_csv("returns_raw.csv")
    rejected = Counter()
    sales = clean_sales(products, sales_rows, rejected)
    returns = clean_returns(sales, return_rows, rejected)
    quality = [
        ("sales_raw", len(sales_rows)),
        ("sales_loaded", len(sales)),
        ("sales_duplicate", rejected["sales_duplicate"]),
        ("sales_invalid", rejected["sales_invalid"]),
        ("sales_conflict", rejected["sales_conflict"]),
        ("sales_cancelled_loaded", sum(sale[5] == "Cancelled" for sale in sales.values())),
        ("returns_raw", len(return_rows)),
        ("returns_loaded", len(returns)),
        ("returns_duplicate", rejected["returns_duplicate"]),
        ("returns_invalid", rejected["returns_invalid"]),
        ("returns_conflict", rejected["returns_conflict"]),
    ]
    assert len(sales_rows) - len(sales) == sum(
        rejected[f"sales_{reason}"] for reason in ("duplicate", "invalid", "conflict")
    )
    assert len(return_rows) - len(returns) == sum(
        rejected[f"returns_{reason}"] for reason in ("duplicate", "invalid", "conflict")
    )
    return products, sales, returns, quality


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_DIR / "build")
    output = parser.parse_args().output_dir
    products, sales, returns, quality = prepare_data()
    output.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(output / "retail.sqlite")) as connection, connection:
        connection.executescript("""
            PRAGMA foreign_keys = ON;
            BEGIN;
            DROP VIEW IF EXISTS category_performance;
            DROP VIEW IF EXISTS monthly_summary;
            DROP VIEW IF EXISTS segment_monthly;
            DROP VIEW IF EXISTS sales_fact;
            DROP TABLE IF EXISTS returns;
            DROP TABLE IF EXISTS sales;
            DROP TABLE IF EXISTS products;
            CREATE TABLE products (
                product_id TEXT PRIMARY KEY, product_name TEXT NOT NULL,
                category TEXT NOT NULL, list_price_cents INTEGER NOT NULL
            );
            CREATE TABLE sales (
                line_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, order_date TEXT NOT NULL,
                product_id TEXT NOT NULL REFERENCES products (product_id),
                channel TEXT NOT NULL, status TEXT NOT NULL, units INTEGER NOT NULL,
                unit_price_cents INTEGER NOT NULL
            );
            CREATE TABLE returns (
                return_id TEXT PRIMARY KEY, line_id TEXT NOT NULL REFERENCES sales (line_id),
                return_date TEXT NOT NULL, units_returned INTEGER NOT NULL
            );
        """ + (PROJECT_DIR / "sql" / "analysis.sql").read_text(encoding="utf-8"))
        connection.executemany("INSERT INTO products VALUES (?, ?, ?, ?)", products.values())
        connection.executemany("INSERT INTO sales VALUES (?, ?, ?, ?, ?, ?, ?, ?)", sales.values())
        connection.executemany("INSERT INTO returns VALUES (?, ?, ?, ?)", returns.values())

        # Each query reads an explicitly sorted view, so exports are easy to compare.
        queries = {
            "segment_monthly": "SELECT * FROM segment_monthly ORDER BY month_start, channel, category",
            "monthly_summary": "SELECT * FROM monthly_summary ORDER BY month_start",
            "category_performance": "SELECT * FROM category_performance ORDER BY net_sales_rank, category",
        }
        for name, query in queries.items():
            cursor = connection.execute(query)
            fields = [column[0] for column in cursor.description]
            write_csv(output / f"{name}.csv", fields, cursor)

    write_csv(output / "data_quality.csv", ["check", "row_count"], quality)
    print(f"Loaded {len(sales):,} sales lines and {len(returns):,} return events.")
    print(f"Exported 4 CSV reports and retail.sqlite to {output.resolve()}")


if __name__ == "__main__":
    main()
