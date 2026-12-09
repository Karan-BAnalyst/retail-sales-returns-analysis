# Retail Sales and Returns Analysis

Which categories drove net sales from January through June 2026, and where should a retailer investigate returns? This project uses fictional order lines and return events from online and store sales. All amounts are in USD.

## Findings

- The retailer recorded **$64,790 in net sales** across 580 fulfilled orders. June led at **$13,037**, up **44.9%** from January’s $8,998.50.
- **Electronics** led net sales at **$27,540**, or **42.5%** of the total. It also had the highest unit return rate at **14.8%** versus **8.3%** overall.
- Investigate Electronics returns first. The sample has no return-reason field, so use product-level and channel-level results to narrow the review, then collect return reasons before deciding on a fix.

## Project folders

| Folder | Contents |
| --- | --- |
| `raw-data/` | Three source CSVs for products, sales lines, and returns |
| `excel/` | Interactive Excel dashboard |
| `sql/` | Standalone MySQL 8 script and the SQLite queries used by Python |
| `python/` | Data generator and analysis pipeline |
| `power-bi/` | Power BI entry file, report, model, and notices |
| `results/` | Four reference analysis CSVs |

[Complete file list](FILE-LIST.md)

## Run in MySQL

Open [Retail Sales and Returns - MySQL.sql](sql/Retail%20Sales%20and%20Returns%20-%20MySQL.sql) in MySQL Workbench connected to MySQL 8. Select an existing practice schema and run the entire file in one tab with an account that can create temporary tables. The script embeds the cleaned synthetic records and returns four reports.

## Run the Python pipeline

Run these commands from this project folder with Python 3.10+.

```bash
python python/run_analysis.py
```

Python reads the three raw CSVs, trims text, standardizes labels, validates keys, dates and quantities, and removes duplicate records. It loads clean rows into SQLite and runs the SQL in [analysis.sql](sql/analysis.sql). The script writes a fresh database and four CSVs to `build/` on each run. The `results/` folder contains the four reference reports. Use `python python/run_analysis.py --output-dir path/to/folder` to choose a different destination.

Open [retail_dashboard.xlsx](excel/retail_dashboard.xlsx) in Excel and change the Category dropdown in cell C5. The KPI rows and chart update when the category changes. The workbook uses SUMIFS for monthly totals, INDEX/MATCH to find the first peak month, and conditional formatting to flag above-average return rates. Its Data tab contains the supplied SQL extract, with cents converted to dollars. To refresh this fixed January–June report from an updated extract with the same 36 month/channel/category rows, paste the eight columns of values into `Data!B7:I42` in the same order. Keep month values as Excel dates and divide the three money columns by 100 before pasting.

The synthetic CSVs are included. To reproduce them, `python python/generate_data.py` regenerates the three raw files with a fixed random seed.

## Power BI report

1. Extract the full repository. Keep the `.Report` and `.SemanticModel` folders beside [Retail Sales and Returns.pbip](power-bi/Retail%20Sales%20and%20Returns.pbip).
2. Open the `.pbip` file in Power BI Desktop for Windows. On first open, select **Home → Refresh** to load the embedded CSV snapshot. The model requires no file-path changes or credentials.
3. Check the unfiltered view against **$64,790 net sales** and an **8.3% unit return rate**. Set Category to Electronics to see **$27,540 net sales** and a **14.8% unit return rate**.

Power Query imports the 36 rows from the bundled `results/segment_monthly.csv` snapshot, sets the field types and converts cents to USD. The model links Calendar, Product Category and Sales Channel to the monthly retail table so each slicer filters the same measures. DAX calculates the weighted unit return rate and previous-month net sales. The month-over-month calculation shows a blank for January because it has no previous-month result.

To update the embedded snapshot after rerunning SQL, open **Transform data**, select **Retail Segments**, then replace the items inside `CsvLines` in **Advanced Editor** with the updated CSV header and rows (one quoted line per item). Select **Close & Apply**. The calendar and slicer tables update from that snapshot. See the Microsoft guide for saving and opening project folders. [Power BI Desktop projects](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-overview)

## Data dictionary

| Raw file | One row represents | Key and fields |
| --- | --- | --- |
| [products_raw.csv](raw-data/products_raw.csv) | A catalog product | `product_id` identifies the product. `product_name` and `category` describe it. `list_price_cents` is the catalog price in cents. |
| [sales_raw.csv](raw-data/sales_raw.csv) | An item line on an order | `line_id` identifies a line and `order_id` groups its lines. `order_date` is YYYY-MM-DD. `product_id` joins to the catalog. `channel` is Online or Store. `status` is Fulfilled or Cancelled. `units` is the line quantity and `unit_price_cents` is the realized price per item after discounts. |
| [returns_raw.csv](raw-data/returns_raw.csv) | A return event against a sales line | `return_id` identifies a return event. `line_id` joins to the sales line. `return_date` is YYYY-MM-DD. `units_returned` is the event quantity. One line can have several return events. |

| Report | Contents |
| --- | --- |
| [data_quality.csv](results/data_quality.csv) | Input, accepted and excluded row counts. The pipeline kept 1,283 of 1,298 sales lines and 170 of 176 return event rows. Cancelled sales stay in SQLite for audit and are excluded from KPIs. |
| [segment_monthly.csv](results/segment_monthly.csv) | 36 records at month, channel and category grain. Money fields use cents. |
| [monthly_summary.csv](results/monthly_summary.csv) | Fulfilled orders, units, gross sales, refunds, net sales, unit return rate and monthly net sales growth. |
| [category_performance.csv](results/category_performance.csv) | Net sales and unit return-rate rankings by category across the six months. |

## Metric definitions

- **Gross sales** equals fulfilled units multiplied by realized unit price before returns. **Refunds** equals eligible returned units multiplied by the same price. **Net sales** equals gross sales minus refunds.
- **Unit return rate** equals returned units divided by sold units. The total uses total returned and total sold units, so months or categories with more sales carry more weight.
- **Fulfilled orders** counts distinct order IDs that have fulfilled lines. **Net sales MoM** equals current-month net sales divided by the previous month’s net sales, minus one. January’s result is blank because there is no December baseline.
- Returns issued within 30 days count against the original sale month. The supplied returns cover the full window for June orders. Orders and return events both use calendar days.

## SQL walkthrough

Aggregate valid returns to one record per sales line before the left join. Joining individual return events would repeat the sale amounts for a line with multiple returns. Join products to add categories, then group the line-level results into monthly and segment totals. Use `LAG` for month-over-month growth and `DENSE_RANK` to retain ties in category rankings.
