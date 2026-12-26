# Billing data quality and reconciliation

A Python and SQL pipeline that finds errors in utility billing data, corrects the ones it can prove, and shows how much those errors distort collections reporting.

**All data is synthetic.** The generator invents customers, meters, readings, bills and payments, then plants known errors. Because the true answer is known, every result below is measured.

## Results

One run: 1,500 accounts, 18 months, 24,727 bills and 21,299 payments.

| KPI | Raw data | After cleaning | True value |
|---|---:|---:|---:|
| Total billed | £692,817 | £687,153 | £686,995 |
| Cash collected | £566,865 | £564,572 | £565,491 |
| Overdue arrears | £84,132 | £78,578 | £74,964 |
| Collection rate | 86.97% | 87.72% | 88.30% |

![Error in each KPI before and after cleaning](docs/images/kpi_error.png)

- Raw data overstated arrears by £9,168. Cleaning cut that to £3,615.
- 1,343 of 1,500 accounts agree with the CRM balance to the penny. Another 12 differ only by payments in transit, 96 have a known open data issue, and 49 are unexplained and listed for review.

### How well the checks work

I adjusted the rules while looking at the dataset above, so it is not a fair test of them. These figures pool five other datasets, generated with different random seeds.

| Check | Planted | Precision | Recall |
|---|---:|---:|---:|
| Missing or invalid postcode | 300 | 100% | 100% |
| Orphan meter | 100 | 100% | 100% |
| Missing meter reading | 400 | 100% | 99.8% |
| Misread meter | 400 | 100% | 93.0% |
| Tariff miscalculation | 350 | 100% | 99.7% |
| Billed units do not match the meter | 300 | 91.3% | 98.0% |
| Duplicate bill | 300 | 100% | 100% |
| Missing bill | 250 | 100% | 100% |
| Duplicate payment | 350 | 99.7% | 97.1% |
| Payment with unknown bill | 300 | 100% | 95.7% |
| Payment dated in the future | 200 | 100% | 100% |
| CRM balance mismatch | 250 | 94.0% | 94.0% |
| Duplicate customer | 250 | 99.5% | 79.2% |
| High usage (possible leak) | 325 | 93.6% | 98.8% |

Precision is the share of flagged records that were real errors. Recall is the share of planted errors that were found. Many checks score 100% because the error breaks an exact rule. Real data would be harder.

## Collections KPIs

![Overdue arrears by age](docs/images/arrears_ageing.png)

![Share of billing collected within 60 days](docs/images/collected_within_60_days.png)

The 60-day measure leaves out months without a full 60 days of follow-up. Otherwise recent months would always look worse than they are.

## How it works

```mermaid
flowchart LR
    A[Raw CSVs] --> B[Python: parse, standardise]
    B --> C[(SQLite staging)]
    B --> D[Python checks]
    C --> E[SQL checks]
    D --> F[(dq_issues)]
    E --> F
    F --> G[Clean tables]
    G --> H[CRM reconciliation]
    G --> I[KPIs and charts]
```

Python handles parsing, fuzzy customer matching and meter sequence logic. SQL handles gaps, orphans, duplicates, recalculation and reconciliation, with one commented file per check in [`src/billing_dq/sql`](src/billing_dq/sql).

Decisions worth knowing about:

- **Fix only what can be proved.** Formatting is repaired. A bill is corrected only when the tariff table or the meter readings prove the right amount, and the raw amount is kept beside it. Everything else is flagged for a person.
- **Find the cause, not the symptom.** One bad meter reading makes two correct bills look wrong. The pipeline spots that pattern and blames the reading.
- **Protect genuine behaviour.** Two people at one address are not merged, and two equal part-payments are not called a duplicate unless the bill ends up overpaid.
- **Keep the answers separate.** The pipeline never reads the list of planted errors. Only the evaluation step does.

## Run it

Needs Python 3.10 or later.

```bash
pip install -e ".[dev]"
python -m billing_dq run         # generate data, run checks, write reports and charts
python -m billing_dq stability   # repeat the evaluation on five new datasets
pytest
```

`run` also writes clean tables to `data/clean/`, ready to load into Power BI or another BI tool.

| Path | Contents |
|---|---|
| `src/billing_dq/generate.py` | Synthetic data and planted errors |
| `src/billing_dq/validate.py` | Parsing and the Python checks |
| `src/billing_dq/sql/` | SQL checks, clean tables, reconciliation |
| `src/billing_dq/kpis.py` | Collections KPIs |
| `src/billing_dq/evaluate.py` | Scoring against the planted errors |
| `reports/` | Results of the latest run as CSV |

## Limitations

- Duplicate customers are the weakest check. It misses pairs where the first name is cut to an initial and the email is blank, because matching those would also merge real households.
- A misread first or last reading often cannot be proved, since there is nothing on one side to compare it with. The bill is flagged but not corrected.
- Cleaned arrears are still too high. Payments with an unknown bill reference are counted as cash but not matched to a bill, and future-dated payments are held back until someone confirms the date.
- Holding those payments back means cleaned cash collected is slightly too low. Averaged over the five test datasets, its error was £1,042 after cleaning against £880 before.
- Error types and rates are my assumptions, not measurements from a real utility.
