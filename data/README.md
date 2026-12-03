# Synthetic data — Aqualine Industries (fictional)

**Everything in this dataset is made up.** Aqualine Industries does not exist. Dealer names are random
combinations of common shop-name words, contact people are random first/last-name combinations, every
phone number is in the unused-looking `+91 90000 xxxxx` pattern and every email ends in `@example.com`.
Cities and states are real places, used only for geography. No real company's data, names or products are used.

```bash
python data/generate.py            # writes CSVs to data/generated/ (git-ignored)
python data/generate.py --seed 7   # a different but equally valid world
```

The backend loads the same tables into its database on first start (`python -m app.db.seed`), so you
normally never need the CSVs. Same seed → identical data (checked by the tests).

## Files

| File | Purpose |
|---|---|
| `generate.py` | Builds every table and writes CSVs. Entry point. |
| `catalog.py` | Static lists: zones/cities, name parts, products, seasonality, tiers, offers, problem mix. |
| `sales_sim.py` | Day-level sales engine for one dealer. Used for the 24-month history **and** reused by the 60-day forward simulation. |
| `response_model.py` | How a dealer reacts to outreach (reply / re-order / recovery), and how much recovers without contact. Simulation only. |

## Time window

24 full months: **2024-10-01 → 2026-09-30**. The default "as of" date for the agents is **2026-09-30**:
the end of the monsoon, when many dealers look weak compared with last quarter but are normal for the season.

## Tables

### `dealers` (300)
| Column | Meaning |
|---|---|
| `dealer_id` | `D0001`…`D0300` |
| `name` | Made-up shop name, e.g. "Sai Pipe Centre" |
| `city`, `state`, `zone` | Location; zone is `N`/`S`/`E`/`W` |
| `tier` | `Platinum` (~10%), `Gold` (~30%), `Silver` (~60%) |
| `credit_limit` | ₹, scales with tier |
| `contact_person`, `phone`, `email` | Fictional contact. Phone `+91 90000 0xxxx`, email `@example.com` |
| `whatsapp_opt_in` | Consent for WhatsApp; no opt-in → email only |
| `fso_id` | Field Sales Officer responsible (same zone) |
| `onboarded_on` | Date the dealer joined (2012–2023) |

### `sales_hierarchy` (57)
1 National Sales Head (`NH01`) → 4 Regional Sales Managers (`RSM-N/S/E/W`) → 12 Area Sales Managers
(`ASM-N1`…) → 40 Field Sales Officers (`FSO-N01`…). Columns: `employee_id`, `name`, `role`, `title`,
`zone`, `manager_id`, `email`, `phone` (`+91 90000 1xxxx`).

### `products` (60)
`sku`, `name`, `category` (`tanks`, `cpvc_pipes`, `upvc_pipes`, `fittings`, `solvents`), `category_label`,
`list_price` (₹), `margin_pct`.

### `offers` (15)
Approved schemes. `offer_id`, `name`, `offer_type` (discount, free_goods, rebate, credit_terms,
cash_discount), `eligible_tiers` (comma list), `category` (or `any`), `min_order_value`, `discount_pct`,
`max_discount_value`, `valid_from`, `valid_to`, `description`. At the default as-of date, one offer has
**expired** and one has **not started**, so the eligibility rules have real work to do.

### `targets` (7,200)
Monthly sales target per dealer (`dealer_id`, `month` `YYYY-MM`, `target_amount`). Set in advance from
planned demand +8%, so they do not "know" about problems that happen later.

### `invoices` (~195,000 lines)
One row per invoice line: `line_id`, `invoice_id` (one per dealer per order day), `invoice_date`,
`dealer_id`, `sku`, `category`, `qty`, `unit_price` (after the tier's trade discount), `amount`.

How lines are produced (`sales_sim.py`):
- **Size by tier**: typical monthly purchases ≈ ₹12 L (Platinum), ₹4.5 L (Gold), ₹1.6 L (Silver), varied per dealer.
- **Ordering rhythm**: ~9 / 6 / 3.5 orders a month by tier. Gaps between orders are gamma-distributed
  (regular, like a real restocking routine) and each order restocks what was sold since the last one.
- **Seasonality**: tanks peak in summer (Mar–May); pipes and fittings slow in the monsoon (Jul–Sep) and pick
  up in the festive/building season (Oct–Feb). Each dealer has its own seasonal strength.
- **Growth and noise**: a dealer-specific yearly trend, a random busy/quiet factor per month, random order sizes.
- **Product mix**: each dealer has a category mix and a few favourite SKUs per category, including one
  "key" SKU that carries a large share of its business.

### `payments` (~7,200)
Monthly statements: `dealer_id`, `month`, `billed_amount`, `due_date` (month end + 30 days), `paid_on`
(empty = still unpaid). Healthy dealers pay on time or a few days late.

## Injected problems (~25% of dealers)

| Cause | What happens in the data | Real problem? |
|---|---|---|
| `competitor_switch` | One big category (tanks / CPVC / uPVC) falls to 10–40% of normal over three weeks; other categories carry on | Yes |
| `credit_issue` | Statements go unpaid; about a month later orders almost stop (credit hold) | Yes |
| `lost_key_product` | The dealer's key SKU is never bought again; the rest of the range continues | Yes |
| `seasonal_dip` | A strongly seasonal dealer: deep monsoon dip **every year**. Looks alarming vs last quarter, normal vs last year | **No** — must not be flagged as serious |
| `slow_decline` | Demand erodes steadily over 5–9 months, ending 30–50% down | Yes |
| `inactive` | Orders stop completely 35–110 days before the as-of date (half of these are Platinum/Gold) | Yes |

## Hidden tables (never read by the agents)

| Table | Used by | Content |
|---|---|---|
| `ground_truth` → DB `hidden_ground_truth` | evaluation scripts | Cause, onset date, affected category/SKU, payment-delay start, `is_real_problem` |
| `dealer_profiles` → DB `hidden_dealer_profiles` | forward simulation | Each dealer's hidden behaviour (JSON) and responsiveness (0–1) |

The response model (`response_model.py`) uses the true cause, tier, offer relevance and responsiveness to
decide whether a contacted dealer replies, re-orders, and how much of the lost run-rate comes back. It also
gives every cause a chance of **recovering without any contact** (seasonal dips almost always do), which is
why the Measurement step compares contacted dealers against a matched control group instead of simply
reporting "sales went up".
