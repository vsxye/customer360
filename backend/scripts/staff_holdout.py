"""Manually worded staff requests reserved for evaluation."""

HOLDOUT = {
    "customer-360": {
        "c360-accounts": [
            "balances on each linked deposit account",
            "the customer's savings and current account balances",
        ],
        "c360-month-end": [
            "month-end deposit balances for this customer",
            "closing account balances for each month",
        ],
        "c360-loan-position": [
            "outstanding debt on the customer's loans",
            "the current loan position for this borrower",
        ],
        "c360-loan-repayment": [
            "monthly loan payments made by this borrower",
            "the customer's posted repayments by loan currency and month",
        ],
        "c360-revenue": [
            "revenue contributed by this customer",
            "this customer's deposit interest and fee contribution",
        ],
        "c360-products": [
            "the customer's deposit and lending products",
            "banking products already held by this client",
        ],
        "c360-last-30": [
            "cash flow over the last thirty days",
            "money in and out over the past 30 days",
        ],
        "c360-txn-volume": [
            "the customer's monthly cash inflows and outflows",
            "cash flow for each reporting month",
        ],
        "c360-digital-channels": [
            "transaction activity by channel",
            "the channels used for this customer's transactions",
        ],
        "c360-profile": [
            "the selected customer's profile details",
            "the client's recorded CIF profile",
        ],
        "c360-net-position": [
            "the customer's net financial position",
            "customer assets less total liabilities",
        ],
        "c360-delinquency": [
            "delinquency on this borrower's loans",
            "loan delinquency records for the selected customer",
        ],
        "c360-credit-history": [
            "the borrower's recorded credit history with us",
            "historical loan snapshots with missed schedules",
        ],
        "c360-cross-border": [
            "cross-border money transfers for this customer",
            "the client's international transfer activity",
        ],
        "c360-credit-utilisation": [
            "credit utilisation for the selected customer",
            "the share of this client's credit limit already used",
        ],
    },
    "ceo": {
        "ceo-yoy-pnl": [
            "year-on-year profit and loss by category",
            "P&L balances against the prior year",
        ],
        "ceo-cost-income": [
            "the cost to income ratio for each branch",
            "branch expenses as a share of income",
        ],
        "ceo-top-branches": [
            "the five leading branches for fees and commissions",
            "branches with the highest fee and commission balances",
        ],
        "ceo-bottom-branches": [
            "the five weakest branches on fees and commissions",
            "branches with the smallest fee and commission balances",
        ],
        "ceo-npl-segment": [
            "NPL ratios across business segments",
            "the non-performing loan share within each segment",
        ],
        "ceo-large-exposure": [
            "the largest CIB loan exposures per currency",
            "the top five borrowers by exposure in each currency",
        ],
    },
    "cfo": {
        "cfo-mtd-pnl": [
            "month-to-date P&L movements by day",
            "daily changes in profit and loss this month",
        ],
        "cfo-income-mix": [
            "the composition of ledger income",
            "the revenue split across investment, interest and non-funded income",
        ],
        "cfo-branch-profit": [
            "net profit for each reporting branch",
            "branch income and expenses with the net result",
        ],
        "cfo-gl-summary": [
            "GL category balances and net interest margin",
            "the ledger KPI summary including NIM",
        ],
    },
    "rm": {
        "rm-all-performance": [
            "the performance summary for all relationship managers",
            "customer counts and deposit balances across all RMs",
        ],
        "rm-best-by-branch": [
            "the leading relationship manager at each branch by deposit balance",
            "each branch's top RM for deposits",
        ],
        "rm-account-stats": [
            "account counts by status for this RM",
            "the status breakdown of accounts under the selected manager",
        ],
        "rm-deposit-trend": [
            "monthly deposit balances for this RM's portfolio",
            "this manager's CASA and time deposit trend",
        ],
        "rm-loan-trend": [
            "the RM's monthly HNI loan balances",
            "outstanding HNI principal by month for this manager",
        ],
        "rm-loan-repayment": [
            "loan repayment activity under this RM",
            "loan payments across the selected manager's portfolio",
        ],
    },
    "head-of-business": {
        "hob-revenue-kpis": [
            "total revenue and net interest by segment",
            "booked and accrued CASA interest across segments",
        ],
        "hob-deposit-trend": [
            "HNI deposit balances against the prior two years",
            "the historical trend in high net worth customer deposits",
        ],
        "hob-active-loans": [
            "payments received on active loans by currency",
            "repayment activity for loans still open",
        ],
    },
    "marketing": {
        "mkt-customer-growth": [
            "new retail customers by month",
            "monthly counts of newly created retail CIFs",
        ],
        "mkt-deposit-mix": [
            "the retail deposit mix across account types",
            "current, savings and term deposit shares for retail customers",
        ],
        "mkt-retail-status": [
            "retail CASA accounts split by status",
            "active, dormant and frozen retail account totals",
        ],
        "mkt-deposit-growth": [
            "monthly growth in retail deposits",
            "the change in retail deposit balances between months",
        ],
        "mkt-dormant-by-branch": [
            "dormant account counts for each branch",
            "the number of dormant CASA accounts per branch",
        ],
        "mkt-dormant-accounts": [
            "the list of individual dormant deposit accounts",
            "masked account details and balances for dormant accounts",
        ],
    },
    "credit": {
        "crd-npl-branch": [
            "branch NPL ratios by loan currency",
            "the non-performing loan share at each branch",
        ],
        "crd-arrears-branch": [
            "principal and interest arrears by branch",
            "branch totals for overdue amounts and penalties",
        ],
        "crd-loans-branch": [
            "loans booked by branch this reporting year",
            "year-to-date loan originations for each branch",
        ],
        "ceo-large-exposure": [
            "the five largest loan exposures per currency",
            "CIB borrowers with the greatest exposure in each currency",
        ],
    },
    "agency-banking": {
        "agb-top-inflow": [
            "the top ten branches for deposit inflows",
            "branches ranked highest for incoming deposit credits",
        ],
        "agb-branch-deposits": [
            "branches ranked by total deposit balance",
            "the branch ranking for combined CASA and term deposit balances",
        ],
        "agb-inflow-by-account-currency": [
            "deposit inflows split by branch and account currency",
            "incoming credits at each branch by credited account currency",
        ],
    },
}
