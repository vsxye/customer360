"""Curated bank vocabulary. Only published report IDs are labels.

Each line gives natural requests plus domain-specific fragments. They are
available to the local retrieval models, the keyword index, preview export
and BGE catalog. No customer questions or database values are training data.
"""

# A small set of deliberate phrasings per intent is more useful than repeating
# the same question with hundreds of different names, dates or identifiers.
PHRASES = {
    "c360-accounts": (
        "account balances|balances by account|cash in accounts|how much in savings|"
        "money in my account|cash held|customer balances|current balance|"
        "deposit accounts|checking account|current account|accounts linked|linked accounts|"
        "funds on deposit|savings balance|how much money left|all his accounts|accounts list|"
        "deposit account balance|deposit balance|cash balance|customer accounts|balances per account"
    ),
    "c360-month-end": (
        "monthly closing balances|balance trend|month close balance|end of month balance|"
        "balances over time|historical balances|monthly deposit balances|month wise balance|"
        "closing deposits|balance history|month end deposits|balance movement by month|"
        "account balance trend|closing account balances|past deposit balances|closing balance trend"
    ),
    "c360-loan-position": (
        "loan balance|balance on loan|loans outstanding|loan outstanding|outstanding loan|"
        "principal outstanding|unpaid principal|loan amount remaining|remaining debt|loan exposure|"
        "how much is owed|how much he owes|how much she owes|how much does he owe|"
        "how much do i owe|money owed|what is left to repay|loan book for customer|"
        "open loans|pending loan amount|outstanding dues|outstanding debt|loan details|loan status"
    ),
    "c360-loan-repayment": (
        "payments made|amount repaid|loan payments|paid against loan|monthly instalments|"
        "loan collections by month|loan payments by month|payments towards loan|cash repaid|"
        "loan paid back|monthly loan payments|instalment paid|repayment amounts|posted payments|"
        "paid on loans|repayments made|amount paid|how much has he paid|monthly debt payments"
    ),
    "c360-revenue": (
        "revenue from customer|customer income contribution|profit from customer|fees earned|"
        "income from customer|fees charged|interest and fees|interest contribution|"
        "customer profitability|interest earned and paid|relationship revenue|monthly fees|"
        "interest received|customer contribution|fee income for customer"
    ),
    "c360-products": (
        "what does customer hold|accounts and loan products|portfolio of products|product mix|"
        "product holdings|products the customer has|products owned|products used|holdings by product|"
        "customer holdings|customer products|which products|banking products|services held"
    ),
    "c360-last-30": (
        "recent movements|recent activity|recent cash flow|recent transactions|"
        "account activity|last thirty days|past thirty days|past 30 days|"
        "daily inflow and outflow|transactions in past thirty days|latest transactions|transaction summary|"
        "daily credits and debits|recent credits|recent debits"
    ),
    "c360-txn-volume": (
        "monthly transactions|money in money out|funds in and out|incoming and outgoing|"
        "monthly inflows|monthly outflows|cash coming in|cash going out|money coming in|"
        "money going out|inflows and outflows|net cash flow|credit debit|cashflow|cash movements|"
        "credit and debit|debits and credits|cash received|funds received|cash turnover|"
        "monthly turnover|inflow vs outflow|monthly credit|monthly debit|money in|money out"
    ),
    "c360-digital-channels": (
        "digital usage|digital banking|payment channels|electronic channels|online banking|"
        "mobile transactions|app transactions|digital payments|internet banking|channels used|"
        "channel usage|transactions by channel|mobile money|digital activity|channel mix|"
        "customer channels|online transfers"
    ),
    "c360-profile": (
        "customer record|customer information|client details|customer particulars|basic details|"
        "customer background|identity verification|verification status|kyc check|"
        "kyc complete|customer risk rating|risk category|customer grade|bureau rating|"
        "age of customer|when did he join|when did she join|time with bank|customer vintage|"
        "assigned manager|assigned rm|who handles this customer|customer rm|registered branch|"
        "customer classification|customer branch name|know your customer status"
    ),
    "c360-net-position": (
        "overall position|total assets and liabilities|assets and liabilities|assets minus liabilities|"
        "customer net balance|net deposits|net balance|deposit less debt|net financial position|"
        "total customer deposits|customer net position|liabilities and assets|total debt and savings|"
        "savings minus loans|overall balances|total holdings and debt"
    ),
    "c360-delinquency": (
        "dpd|past due days|days late|late payments|missed instalments|unpaid instalments|"
        "overdue loans|overdue amount|loan overdue|repayments overdue|payments in arrears|"
        "delayed payments|missed repayments|delinquent accounts|is customer behind|behind on payments|"
        "loan in arrears|late on loan|past due loans|payment delays|missed payment count"
    ),
    "c360-credit-history": (
        "past repayment behaviour|payment track record|loan track record|delinquency history|"
        "days overdue history|historical loan balances|payment behaviour|loan performance history|"
        "dpd history|loan snapshots|past loan records|loan repayment record|arrears history|"
        "historical credit performance|previous loan status"
    ),
    "c360-cross-border": (
        "international payments|foreign transfers|outward remittances|remittances abroad|"
        "payments abroad|money sent overseas|foreign currency transfers|foreign payments|"
        "overseas payments|international remittances|cross country transfers|international transactions|"
        "cross border payments|cross border transfers|fx transfers"
    ),
    "c360-credit-utilisation": (
        "credit limit|credit limits|facility usage|used credit|limit used|limit utilisation|"
        "limits consumed|drawn limit|how much credit used|credit usage|credit consumed|"
        "utilisation rate|facility utilisation|limit usage|credit line usage|unused limit"
    ),
    "ceo-yoy-pnl": (
        "annual profit and loss|annual pnl|yearly profit|pnl comparison|yoy profit|"
        "profit versus last year|profit loss comparison|year on year profit|earnings year over year|"
        "income statement comparison|yearly income statement|profit loss yoy|profit year on year|"
        "prior year earnings|pnl yoy|profit last year"
    ),
    "ceo-cost-income": (
        "cost income ratio|operating efficiency|cost over income|expense to income|"
        "expenses versus income|cost efficiency|branch efficiency|operating cost ratio|"
        "cost relative to income|cost vs income|income vs cost|branch cost ratio|"
        "cir by branch|costs to income|costs vs revenue|operating expenses by branch"
    ),
    "ceo-top-branches": (
        "top branches by fees|branches earning most fees|highest fees by branch|"
        "top fee earners|best fee branches|top commission earners|highest fee income branches|"
        "branch fee leaders|branch fee ranking|top performing branches by fees|"
        "branches with highest commission|best branches by commission"
    ),
    "ceo-bottom-branches": (
        "bottom branches by fees|branches earning least fees|lowest fees by branch|"
        "lowest fee earners|worst fee branches|bottom commission earners|weak fee branches|"
        "lowest fee income branches|lowest performing branches|bottom performing branches by fees|"
        "branches with lowest commission|worst branches by commission"
    ),
    "ceo-npl-segment": (
        "bad loans by segment|non performing by segment|npl by business segment|"
        "segment wise npl|npls by segment|segment bad loans|nonperforming by segment|"
        "non performing loans per segment|npl by customer segment|segment npl ratio|"
        "npl split by segment|bad debt by segment|npl across segments|npl per segment"
    ),
    "ceo-large-exposure": (
        "large borrowers|biggest borrowers|major borrowers|largest loan exposures|"
        "top borrowers|biggest debts|high exposure customers|largest corporate loans|"
        "concentration of credit|large loan exposures|borrower concentration|largest corporate borrowers|"
        "high value borrowers|top exposures|highest outstanding borrowers|corporate exposures"
    ),
    "cfo-mtd-pnl": (
        "month to date pnl|this month profit|daily pnl|monthly profit movement|"
        "pnl movements|income statement movement|mtd profit|mtd earnings|mtd pnl|"
        "profit movement|profits this month|pnl this month|day wise pnl|daily earnings|"
        "current month profit|profit and loss movement"
    ),
    "cfo-income-mix": (
        "revenue composition|earnings mix|sources of income|income composition|"
        "fee income mix|revenue breakdown|where income comes from|interest vs fees|"
        "components of income|types of income|funded and non funded income|income by category|"
        "income split|income structure|income sources breakdown"
    ),
    "cfo-branch-profit": (
        "branch profits|profit per branch|branch earnings|profitable branches|"
        "branch income and expenses|branch operating result|branch pnl|net profit by branch|"
        "branch profit loss|income by branch|income and expenses by branch|profitability by branch|"
        "profit across branches|net result by branch|branch wise profit|pnl by branch"
    ),
    "cfo-gl-summary": (
        "general ledger|ledger summary|gl balances|ledger indicators|financial kpis|"
        "gl figures|net interest margin ratio|interest margin|ledger performance|"
        "financial indicators|general ledger kpis|gl highlights|gl report|gl metrics|nim ratio"
    ),
    "rm-account-stats": (
        "account status by rm|managed accounts|portfolio account count|account status for manager|"
        "rm account statistics|rm account status|portfolio account breakdown|portfolio accounts|"
        "manager account status|accounts in portfolio|managed accounts by status|"
        "active and dormant accounts for rm|rm book status|my account statistics"
    ),
    "rm-deposit-trend": (
        "manager deposit trend|manager deposits|deposit book|deposits over time|"
        "rm deposits|portfolio deposits|rm deposit balances|monthly portfolio deposits|"
        "rm deposit history|deposits by rm|rm deposit trend|managed deposits|"
        "portfolio balance trend|deposits in my portfolio|manager deposit balance|rm deposits trend"
    ),
    "rm-loan-trend": (
        "rm hni loans|hni loans|portfolio loan trend|portfolio lending balances|"
        "hni loan balances|rm loan book|hni loan portfolio|rm loan trend|rm lending trend|"
        "high net worth loan trend|high net worth loans|hni portfolio loans|"
        "loan book trend|hni outstanding|principal trend"
    ),
    "rm-loan-repayment": (
        "rm loan repayments|repayments for rm|rm collections|portfolio repayments|"
        "payments in portfolio|managed loan repayments|loan repayments for manager|"
        "loan payments for rm|rm repayments|manager collections|portfolio loan collections|"
        "portfolio loan repayments|loans repaid in portfolio"
    ),
    "rm-best-by-branch": (
        "branch rm leaders|top rm in each branch|leading rm per branch|"
        "highest rm deposits per branch|top rm by branch|branch rm ranking|"
        "best manager per branch|top manager by branch|leading managers by branch|"
        "branch wise best rm|branch winners by deposits|rm leaderboard by branch"
    ),
    "rm-all-performance": (
        "manager leaderboard|all managers performance|rank managers|compare managers|"
        "manager performance|performance by rm|rm comparison|rm comparison table|"
        "rm performance|all rm performance|portfolio comparison by rm|rm league table|"
        "rank relationship managers|relationship managers performance|rm scorecard"
    ),
    "hob-revenue-kpis": (
        "segment interest|interest by segment|net interest by segment|"
        "net interest by business segment|interest by business segment|interest components|"
        "segment revenue|revenue by segment|segment wise revenue|net interest earned|"
        "credit and debit interest|interest spread by segment|interest revenue|segment net interest"
    ),
    "hob-deposit-trend": (
        "hni deposit growth|high net worth deposits|hni balances|hni deposits|"
        "high value customer deposits|hni savings|hni deposit history|"
        "hni deposit comparison|hni balance trend|high net worth deposit trend|"
        "hni yearly deposits|hni deposit totals|hni segment deposits"
    ),
    "hob-active-loans": (
        "active loan repayments|active loan payments|payments on active loans|"
        "repayments for active loans|active loans repaid|loan collections on active loans|"
        "payments from active loans|monthly active loan payments|active loan collections|"
        "repayment on open loans|open loan payments|monthly repayment on active loans"
    ),
    "mkt-customer-growth": (
        "new customers|new customers by month|customers added|new clients|customer acquisition|"
        "retail signups|new retail clients|customers onboarded|monthly customer growth|"
        "new customer registrations|new customer count|retail customer additions|"
        "retail customer growth|customer base growth|new customers joined|clients acquired"
    ),
    "mkt-deposit-mix": (
        "deposit composition|deposits by product|deposit breakdown|retail deposit mix|"
        "retail product mix|current savings and term deposits|deposit portfolio mix|"
        "product share of deposits|deposit share|deposit mix by product|"
        "retail deposit distribution|share by deposit type|deposit split|casa mix"
    ),
    "mkt-retail-status": (
        "active dormant split|retail account status|retail account counts|"
        "active versus dormant accounts|active and dormant retail accounts|retail active accounts|"
        "active vs inactive|retail account activity|retail status breakdown|"
        "active and inactive accounts|retail dormant accounts|retail accounts status"
    ),
    "mkt-deposit-growth": (
        "retail deposits over time|retail deposit movement|retail deposit trend|deposit change|"
        "retail balance growth|retail deposits growth|monthly deposit growth|retail closing balances|"
        "change in retail deposits|retail deposit history|retail monthly balances|"
        "deposit growth by month|retail balance trend|monthly retail deposits"
    ),
    "mkt-dormant-accounts": (
        "dormant account|inactive accounts|dormant account list|list of dormant accounts|"
        "inactive account list|accounts gone dormant|dormancy details|accounts dormant|"
        "sleeping accounts|accounts not active|which accounts are dormant|dormant balances|"
        "accounts with dormant status|dormant deposits"
    ),
    "mkt-dormant-by-branch": (
        "inactive accounts by branch|branch wise dormant accounts|dormant account count by branch|"
        "dormant account by branch|dormant accounts per branch|dormancy per branch|"
        "branch dormancy|branch dormant counts|dormant branch wise|dormant by branches|"
        "dormant accounts across branches|dormant count by branch|branch wise dormancy"
    ),
    "crd-npl-branch": (
        "bad loans by branch|non performing loans per branch|non performing by branch|"
        "nonperforming by branch|npl by branches|branch wise npl|npls by branch|"
        "npl per branch|branch npl|branch npl ratio|npl ratios by branch|"
        "bad debt by branch|npl across branches|npl split by branch|npl branch wise"
    ),
    "crd-arrears-branch": (
        "arrears per branch|branch overdue balances|branch wise arrears|arrears summary|"
        "branch past due|overdue by branch|overdue loans by branch|overdue amount by branch|"
        "branch overdue amounts|arrears by branches|unpaid dues by branch|arrears branch wise|"
        "penalty arrears|total arrears|loan arrears by branch|branch arrears summary"
    ),
    "crd-loans-branch": (
        "loan disbursements by branch|disbursements by branch|loans disbursed|loan disbursements|"
        "loans issued by branch|new lending by branch|branch financing|funded loans by branch|"
        "loan disbursal by branch|branch wise loans|branch wise disbursements|loans per branch|"
        "loans financed per branch|loan volume by branch|amount financed by branch"
    ),
    "agb-top-inflow": (
        "branch inflows|branch inflow|deposit inflow by branch|deposit inflows by branch|"
        "credits by branch|branch credits|cash inflows by branch|branch deposit inflows|"
        "incoming deposits|inflows by branch|branches by deposit inflow|top deposit inflows|"
        "branch wise inflow|branch wise credits|deposit credits|top credited branches"
    ),
    "agb-branch-deposits": (
        "deposits by branch|deposits per branch|deposit balances by branch|branches by deposits|"
        "branch balances|deposit balance by branch|deposit leaderboard|branch deposit ranking|"
        "highest deposits by branch|branches with largest deposits|deposit holdings by branch|"
        "branch wise deposits|branches ranked by deposits|top deposit branches"
    ),
    "agb-inflow-by-account-currency": (
        "inflows by currency|inflow by currency|deposit inflow by currency|deposit inflows by currency|"
        "credits by currency|currency wise inflow|currency wise deposit inflow|deposit inflows per currency|"
        "credits by account currency|account currency breakdown|account currency inflows|"
        "branch and account currency|branch credits by currency|currency split of inflows"
    ),
}
