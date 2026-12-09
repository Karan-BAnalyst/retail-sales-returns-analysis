"""Generate the fictional retail CSVs shipped with this project."""

import csv
import random
from calendar import monthrange
from datetime import date, timedelta
from pathlib import Path


RAW_DATA_DIR = Path(__file__).resolve().parents[1] / "raw-data"
PRODUCTS = [
    ("P01", "USB-C hub", "Electronics", 39_00),
    ("P02", "Wireless headphones", "Electronics", 69_00),
    ("P03", "Webcam", "Electronics", 49_00),
    ("P04", "Desk lamp", "Home", 32_00),
    ("P05", "Travel mug", "Home", 18_00),
    ("P06", "Storage basket", "Home", 24_00),
    ("P07", "Hiking flask", "Outdoor", 26_00),
    ("P08", "Day pack", "Outdoor", 45_00),
    ("P09", "Camp lantern", "Outdoor", 33_00),
]
CHANNELS = ["Online", "Store"]


def save(filename, fields, rows):
    with (RAW_DATA_DIR / filename).open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    RAW_DATA_DIR.mkdir(exist_ok=True)
    randomizer = random.Random(831)
    sales = []
    returns = []

    def add_return(line_id, order_date, quantity):
        return_date = order_date + timedelta(days=randomizer.randint(1, 30))
        returns.append([
            f"R{len(returns) + 1:04}",
            line_id,
            return_date.isoformat(),
            quantity,
        ])

    for month, order_count in enumerate([90, 91, 97, 102, 112, 128], start=1):
        for order_number in range(order_count):
            order_id = f"O{month:02}{order_number + 1:03}"
            last_day = monthrange(2026, month)[1]
            order_date = date(2026, month, randomizer.randint(1, last_day))
            channel = randomizer.choices(CHANNELS, weights=[month + 8, 11])[0]
            status = "Cancelled" if randomizer.random() < 0.055 else "Fulfilled"
            line_count = randomizer.choices([1, 2, 3], weights=[20, 55, 25])[0]
            for product_id, _, category, list_price in randomizer.sample(
                PRODUCTS, line_count
            ):
                line_id = f"L{len(sales) + 1:04}"
                units = randomizer.choices([1, 2, 3, 4], weights=[51, 31, 13, 5])[0]
                discount = randomizer.choice([0, 0, 0, 2_50, 5_00])
                sales.append([
                    line_id, order_id, order_date.isoformat(), product_id,
                    channel, status, units, list_price - discount,
                ])
                return_probability = {"Electronics": 0.18, "Home": 0.09, "Outdoor": 0.06}
                probability = return_probability[category]
                if channel == "Online":
                    probability += 0.045
                if status == "Fulfilled" and randomizer.random() < probability:
                    add_return(line_id, order_date, 1)
                    if units > 1 and randomizer.random() < 0.27:
                        add_return(line_id, order_date, 1)

    # The raw extracts include repeated events and a few invalid records to clean.
    sales[14][4] = " online " if sales[14][4] == "Online" else " store "
    sales.extend([row.copy() for row in sales[30:42]])
    sales.extend([
        ["BAD01", "O999", "2026-02-30", "P01", "Online", "Fulfilled", 1, 3900],
        ["BAD02", "O999", "2026-03-05", "P99", "Store", "Fulfilled", 1, 3900],
        ["BAD03", "O999", "2026-03-05", "P01", "Store", "Fulfilled", -1, 3900],
    ])
    returns.extend([row.copy() for row in returns[6:10]])
    returns.extend([
        ["BAD01", "L99999", "2026-03-09", 1],
        ["BAD02", returns[0][1], "2026-01-01", 9],
    ])

    save("products_raw.csv", ["product_id", "product_name", "category", "list_price_cents"],
         PRODUCTS)
    save("sales_raw.csv",
         ["line_id", "order_id", "order_date", "product_id", "channel", "status",
          "units", "unit_price_cents"], sales)
    save("returns_raw.csv", ["return_id", "line_id", "return_date", "units_returned"],
         returns)


if __name__ == "__main__":
    main()
