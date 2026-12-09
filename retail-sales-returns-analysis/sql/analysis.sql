-- Returns are rolled up to order-line grain before the join.
-- This preserves sales totals when an order line has multiple return events.
CREATE VIEW sales_fact AS
WITH returns_by_line AS (
    SELECT line_id, SUM(units_returned) AS units_returned
    FROM returns
    GROUP BY line_id
)
SELECT
    s.line_id,
    s.order_id,
    SUBSTR(s.order_date, 1, 7) || '-01' AS month_start,
    s.channel,
    p.category,
    s.units AS sold_units,
    COALESCE(r.units_returned, 0) AS returned_units,
    s.units * s.unit_price_cents AS gross_sales_cents,
    COALESCE(r.units_returned, 0) * s.unit_price_cents AS refund_cents,
    (s.units - COALESCE(r.units_returned, 0)) * s.unit_price_cents AS net_sales_cents
FROM sales AS s
JOIN products AS p ON p.product_id = s.product_id
LEFT JOIN returns_by_line AS r ON r.line_id = s.line_id
WHERE s.status = 'Fulfilled';

-- The Excel workbook starts from this extract, with one row per combination.
CREATE VIEW segment_monthly AS
SELECT
    month_start,
    channel,
    category,
    SUM(sold_units) AS sold_units,
    SUM(returned_units) AS returned_units,
    SUM(gross_sales_cents) AS gross_sales_cents,
    SUM(refund_cents) AS refund_cents,
    SUM(net_sales_cents) AS net_sales_cents
FROM sales_fact
GROUP BY month_start, channel, category;

-- LAG provides the previous month on the same row as the current month.
CREATE VIEW monthly_summary AS
WITH monthly_totals AS (
    SELECT
        month_start,
        COUNT(DISTINCT order_id) AS fulfilled_orders,
        SUM(sold_units) AS sold_units,
        SUM(returned_units) AS returned_units,
        SUM(gross_sales_cents) AS gross_sales_cents,
        SUM(refund_cents) AS refund_cents,
        SUM(net_sales_cents) AS net_sales_cents
    FROM sales_fact
    GROUP BY month_start
),
with_previous AS (
    SELECT *,
        LAG(net_sales_cents) OVER (ORDER BY month_start) AS previous_net_sales_cents
    FROM monthly_totals
)
SELECT
    month_start,
    fulfilled_orders,
    sold_units,
    returned_units,
    gross_sales_cents,
    refund_cents,
    net_sales_cents,
    1.0 * returned_units / NULLIF(sold_units, 0) AS unit_return_rate,
    1.0 * net_sales_cents / NULLIF(previous_net_sales_cents, 0) - 1 AS mom_net_growth
FROM with_previous;

-- Ranking after aggregation keeps ties and comparable rates across categories.
CREATE VIEW category_performance AS
WITH category_totals AS (
    SELECT
        category,
        SUM(net_sales_cents) AS net_sales_cents,
        SUM(sold_units) AS sold_units,
        SUM(returned_units) AS returned_units,
        1.0 * SUM(returned_units) / NULLIF(SUM(sold_units), 0) AS unit_return_rate
    FROM sales_fact
    GROUP BY category
)
SELECT
    *,
    DENSE_RANK() OVER (ORDER BY net_sales_cents DESC) AS net_sales_rank,
    DENSE_RANK() OVER (ORDER BY unit_return_rate DESC) AS return_rate_rank
FROM category_totals;
