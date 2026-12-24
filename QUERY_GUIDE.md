# Query guide

Use only authorised customer or account references in the signed-in app. The available desks and the figures depend on your grants and the selected reporting date.

| Tab | Supported starting questions |
|---|---|
| Customer 360 | Show accounts and balances · Show credit history · Show credit assessment for this customer · Should I give him a loan? |
| RM | Branchwise give me the best performing RM · Show the performance figures of all the relationship managers · Show portfolio deposit trend |
| CEO | Show profit comparison · Show cost to income · Show NPL by segment · Show largest borrowers |
| CFO | Show branch profitability · Show revenue mix · Show month to date profit · Show net interest margin |
| Head of Business | Show HNI deposit balances · Show active loan repayments · Show total revenue and net interest |
| Marketing | Show retail deposit growth · Show new retail customers · Show dormant accounts by branch |
| Credit | Show past due by branch · Show non-performing loans by branch · Show financed loans by branch |
| Agency Banking | Show deposit inflows · Show branch deposit balances · Show inflows by account currency |

Ask **Show everything** to open the available reports for the current dashboard. Choose a customer or RM when a report needs one. Ask for a specific report to narrow the evidence. A missing or unsupported feed is not proof of zero activity. The branch RM leaderboard measures deposit balances. For an overall RM ranking, specify the approved measure.

Try this hypothetical scenario.

Assume monthly income is MWK 600000, existing monthly obligations are MWK 270000, loan amount is MWK 5000000 at 12% for 48 months.

Follow up by changing one input.

- What if we increase the tenure to 60 months?
- What if we change the annual rate to 10%?
- What if we change the loan amount to 3000000 MWK?

Full inputs are required again after changing customer, dashboard or reporting date. Hypothetical values are separate from live evidence. The evidence section shows recorded source values even when they are unverified and excluded from monthly affordability inputs. No approval is issued.

## Try shorthand and incomplete questions

Start in the named dashboard in the full application. Authorization and data coverage still apply to a recognized question.

| Context | Type | What to expect |
| --- | --- | --- |
| Customer 360 | `shw acct bal` | Account balances, or a request to identify the customer |
| Customer 360 | `wht is foir` | A definition of the fixed obligation to income ratio |
| Customer 360 | `loan` | A choice of reports so the user can specify what they meant |
| Customer 360 | `show rsk assesment` | The whole-customer repayment review |
| Credit | `shw NPL by brnch` | Non-performing loan ratios by branch |
| RM | `top rm in each brnch` | Manager ranking by branch |
| Branch / Agency | `deposits inflows per ccy` | Deposit inflows grouped by account currency |
| Any | `KYC vs AML` | Definitions of the two terms |

Ask **What can I ask?** for the current approved catalog. Include the date and measure if they affect the answer. A language model can explain a concept. It cannot verify a bank-specific fee, policy or account fact without appropriate records. Review the scope in **Analysis & evidence** before reusing a result.

## Change the canvas in conversation

| Request | Intended effect |
| --- | --- |
| Show all widgets in red | Change the accent of all current report widgets, including tables. |
| Make them yellow now | Reuse the last applicable display selection. |
| Change the graphs to line graphs | Change compatible charts. Leave tables as tables. |
| Change all widgets to line charts | Include eligible numeric tables. |
| Switch first and third widgets to bar charts | Change the two positions together. |
| Make those lines instead | Reuse the last changed group. |
| Change the cost to income ratio to a line chart | Target a named report. |
| Do not change the graphs to bars | Preserve the display and request clarification. |
| Remove all widgets | Clear displayed reports without deleting bank data. |

A table is the usual starting point for numerical data. Overview reports can have preset charts. Some totals, percentages, unavailable datasets or mixed-currency rows cannot safely be converted to a requested chart. Review the response for skipped items. If the selection is ambiguous, name the report or use its visible position.

## Check the source

Ask **What is GNPA?** for a definition. **Show GNPA by branch** requires an approved regulatory data source. The available NPL ratios use their own measures. See [banking validation](BANKING_VALIDATION.md). Do not interpret a missing result as zero.
