Current build: 2026.12.23.5. Reports use the local PostgreSQL snapshot copied from Oracle. Missing source data remains explicit. See LOCAL_REPORTING.md for refresh instructions.

# Query guide

These examples use approved report routes. Live results depend on Oracle access, reporting date and source coverage. The same request can return missing data for one customer and records for another.

| Tab | Supported starting questions |
|---|---|
| Customer 360 | Show accounts and balances; Show credit history; Show credit assessment for this customer; Should I give him a loan? |
| RM | Branchwise give me the best performing RM; Show the performance figures of all the relationship managers; Show portfolio deposit trend |
| CEO | Show profit comparison; Show cost to income; Show NPL by segment; Show largest borrowers |
| CFO | Show branch profitability; Show revenue mix; Show month to date profit; Show net interest margin |
| Head of Business | Show HNI deposit balances; Show active loan repayments; Show total revenue and net interest |
| Marketing | Show retail deposit growth; Show new retail customers; Show dormant accounts by branch |
| Credit | Show past due by branch; Show non-performing loans by branch; Show financed loans by branch |
| Agency Banking | Show deposit inflows; Show branch deposit balances; Show inflows by account currency |

On every tab, show everything opens all approved widgets. Ask for a specific report to narrow the evidence. A missing or unsupported feed is not proof of zero activity. Best RM per branch defaults explicitly to deposit balance, not overall performance.

For a hypothetical calculation, use:

Assume monthly income is MWK 600000, existing monthly obligations are MWK 270000, loan amount is MWK 5000000 at 12% for 48 months.

Then use:

- What if we increase the tenure to 60 months?
- What if we change the annual rate to 10%?
- What if we change the loan amount to 3000000 MWK?

Full inputs are required again after changing customer, dashboard or reporting date. Hypothetical values are separate from live evidence. The evidence section shows recorded source values even when they are unverified and excluded from monthly affordability inputs. No approval is issued.
