# 25 banking features to try

These tools support staff helping customers or reviewing reports. A customer-facing portal would need separate customer authentication, account ownership checks and bank approval. Do not issue staff logins to customers.

## Tools for a customer conversation

Open **Tools** beside New chat. Choose a calculator, supply the figures and select **Calculate**. Use **Use as baseline**, change an input and calculate again to compare the two estimates. Percentage differences are shown in percentage points. Calculations use the figures you enter, with no live rate feeds, account access, transactions or credit approval. Switching calculators, closing Tools or ending the session clears inputs. Use consistent currency and periods.

| # | Tool | What to check |
| --- | --- | --- |
| 1 | Loan repayment schedule | Enter 1,200 at zero interest over 12 months. Open the schedule and check 12 payments of 100 and the final balance. |
| 2 | Early repayment | Enter an extra monthly principal payment and compare remaining term and interest. Check any fee separately. |
| 3 | Refinancing break-even | Compare current and replacement payments against the upfront fee. A scenario with no monthly savings should explain why the fee cannot be recovered this way. |
| 4 | Floating rate change | Apply a change in percentage points to the rate and inspect the new payment and difference. |
| 5 | Deposit maturity | Use the starting balance, nominal rate and term to see interest and maturity value. |
| 6 | Recurring savings | Compare principal contributed with the final value after monthly deposits. |
| 7 | Savings goal | Estimate the recurring payment required to meet a target. Test an already funded goal. |
| 8 | Emergency fund runway | Compare accessible cash with monthly cash shortfall. Try income that already covers expenses. |
| 9 | Debt to income | Compare monthly debt service with income. Change the proposed payment and inspect the ratio. |
| 10 | Debt service coverage | Compare available cash flow with the debt service due over the same period. |
| 11 | Loan to value | Test how changing a collateral valuation affects the exposure ratio. |
| 12 | Currency conversion and fees | Enter a quoted exchange rate and fees to see the net conversion. Confirm the direction of the quote. |

## Branch and portfolio tools

These five calculators are also under **Tools**. Values and limits come from the user. Figures are indicative and displayed with rounding. No posting or reserve change is made.

| # | Tool | What to check |
| --- | --- | --- |
| 13 | Teller reconciliation | With opening cash 100, receipts 5, payouts 40 and a count of 60, expect a difference of −5. |
| 14 | Vault replenishment | Compare projected cash with the branch minimum and maximum. Inspect how far the balance is outside that range. |
| 15 | Deposit runoff | Enter two deposit pools, independent outflow assumptions and a liquidity buffer. Check the remaining liquidity. |
| 16 | Collateral haircut | Check how a valuation reduction and realisation costs affect covered and uncovered exposure. |
| 17 | Provision coverage gap | Compare provisions with a supplied target on a positive non-performing balance. The target is a scenario input. |

## Report checks

Open **Checks** on Accounts and balances or another populated widget. Choose a numeric measure, optionally enter an upper limit and expand each result for the method and examples. Checks run on visible columns and returned rows across filtered pages. They do not run a second whole-database query. Chart top-N settings do not reduce the input. Limited samples are marked. A flag is a reason to inspect the source, never a finding of misconduct.

| # | Check | What to verify |
| --- | --- | --- |
| 18 | Missing values | Locate blank fields by visible column. Zero is a recorded value. |
| 19 | Repeated rows | Review rows with matching visible values. Distinct accounts may look alike after masking. |
| 20 | Unusual observations | Identify values outside the 1.5 × interquartile range fences when there are enough comparable values. |
| 21 | Negative values | Locate signed amounts and compare them to the source convention. |
| 22 | Top-three concentration | Measure the three largest absolute amounts as a share of the comparable absolute total. |
| 23 | Upper limit | Count values strictly greater than a user-supplied threshold. Change it and compare. |
| 24 | Distribution | Inspect the spread of valid numeric values in each comparable group. |
| 25 | Currency reconciliation | Review signed subtotals by known currency. Mixed units stay separate. Unknown monetary units are withheld from grouped totals. |

## Suggested rollout

1. **Offline testing.** Exercise all tools with fictional numbers. For rate changes and comparisons, independently verify monthly timing, rounding, fees and contract conventions. Reproduce the teller example and the credit examples in `DEMO.md`.
2. **Bank pilot.** Reconcile the 24 source mappings with data owners, run a date-matched comparison against existing reports and verify counts, units and null handling. Have compliance review private-field access and data retention. Test with staff representing each desk.
3. **Broader staff release.** Set service targets, test concurrent use, recovery and failed refreshes, and require approved policies before decision support. Maintain a reviewer and a source record for decisions.
4. **Future customer release.** Separate customer sign-in and entitlement checks, offer only authenticated owner-scoped data, and test accessibility, disclosures, consent and support escalation. A customer cannot use the current staff application for self-service.
