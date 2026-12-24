"""Offline banking terms and definitions for the workbench.

General vocabulary stays separate from scoped reports. Where a term has many
industry conventions, describe the local report or point to the bank's policy.
No regulatory thresholds, current rates or customer facts are supplied here.
"""

from __future__ import annotations

import re
import unicodedata

from app.services.banking_language import routing_text

# Map exact phrases and their banking aliases to one reviewed explanation.
# Comparison questions can retrieve two definitions without language generation.
TERMS = {
    "cif|customer information file": "CIF means Customer Information File. The customer identifier links a person or business to accounts, loans and profile records. It differs from the number of a particular account.",
    "kyc|know your customer": "KYC means Know Your Customer. It covers identifying a customer and verifying their details. The profile report shows the recorded status. A status alone cannot verify that every document is current.",
    "aml|anti money laundering": "AML means anti-money laundering. It includes checks to identify and review potentially suspicious activity. An unusual balance or payment alone does not establish wrongdoing.",
    "cdd|customer due diligence": "Customer due diligence (CDD) involves identifying a customer, understanding the relationship and reviewing its activity against expectations.",
    "edd|enhanced due diligence": "Enhanced due diligence (EDD) means a more detailed review where the bank identifies higher risk. The applicable checks come from the bank’s policy.",
    "pep|politically exposed person": "PEP means politically exposed person. The designation concerns a prominent public function and guides additional review under the bank’s policy. It is not an allegation.",
    "beneficial owner|ubo|ultimate beneficial owner": "A beneficial owner is a person who ultimately owns or controls an entity, even when an intermediary holds the account.",
    "rm|relationship manager": "An RM is a relationship manager responsible for an assigned group of customers. Here, use an RM ID for one portfolio or ask for all RM performance to compare reported portfolios.",
    "hni|high net worth individual": "HNI means high net worth individual. The dashboard uses the bank’s recorded segment. It does not infer a customer’s segment from a balance.",
    "segment|business segment": "A segment is a bank-defined group of customers, such as retail or HNI. Segment and branch answer different questions about customer type and location.",
    "portfolio": "A portfolio is a collection of accounts, customers or loans under review. Choose an RM for the assigned portfolio or a bank-wide report for a wider view.",
    "casa|current and savings accounts": "CASA means current and savings accounts. These balances are generally accessible on demand. The retail deposit mix report separates current, savings and term products.",
    "current account|checking account": "A current or checking account supports regular deposits and payments. Any interest, overdraft and fee arrangements depend on its product terms.",
    "savings account|savings": "A savings account holds funds for future use and may earn interest. Product terms determine interest and withdrawal conditions.",
    "fixed deposit|term deposit|term deposits|fd|time deposit": "A fixed or term deposit places funds for an agreed term. Maturity, interest and early withdrawal conditions depend on the agreement.",
    "demand deposit": "A demand deposit is generally withdrawable when requested, subject to the account terms and any holds.",
    "account balance|book balance|ledger balance|current balance": "A book or ledger balance reflects posted entries at a point in time. The balances report shows the recorded balance. Holds and unsettled items can change what is available to spend.",
    "available balance": "An available balance is the amount the bank permits the holder to use after applicable holds and limits. This workbench cannot infer it from a posted balance alone.",
    "closing balance|month end balance": "The closing balance is the recorded amount at the end of a period. Adding successive closing balances would count the same funds repeatedly.",
    "dormant account|dormancy|dormant accounts": "A dormant account has the bank’s inactivity status. The report relies on recorded status and excludes frozen accounts from the dormant count. It does not assign an inactivity period.",
    "frozen account|account freeze": "A frozen account has restrictions on some or all transactions. Restrictions can apply independently of inactivity. Only an authorized review can establish the reason.",
    "debit|dr": "For a customer deposit account, a posted debit generally reduces the balance. Accounting entries on other types of ledger accounts can work differently.",
    "credit|cr": "A credit to a customer deposit account generally increases its balance. Lending also uses the word credit for money made available to a borrower.",
    "debit card": "A debit card generally draws on a linked payment account when a purchase is settled.",
    "credit card": "A credit card allows spending against a credit line. The issuer bills the borrower and applies the card agreement’s repayment and interest terms.",
    "overdraft|od": "An overdraft allows funds to be drawn beyond the account balance under agreed terms. A negative balance alone does not show the approved limit.",
    "cash flow|cashflow": "Cash flow describes money moving in and out over a period. Net cash flow equals inflows minus outflows. An account balance is a snapshot at one date.",
    "inflow|inflows": "Inflows are incoming funds. The branch report counts posted credits in its reporting window and expresses their value in local currency.",
    "outflow|outflows": "Outflows are outgoing funds over the reporting period. The monthly cash flow report uses debit amounts in local currency.",
    "remittance|remittances": "A remittance is a transfer of money to another recipient. The cross-border report covers recorded transfers matching its approved international payment scope.",
    "fx|foreign exchange": "FX means foreign exchange, the conversion of one currency into another. A recorded local equivalent does not give a current executable exchange rate.",
    "lcy|local currency": "LCY is the bank’s local reporting currency. The synthetic demonstration uses MWK. Local equivalents let the report compare balances with different account currencies.",
    "acy|account currency": "ACY is the currency in which the account is denominated. Group amounts by account currency before adding them, or use published local equivalents.",
    "currency|ccy": "CCY abbreviates currency. A currency code identifies the unit of a balance or payment. Compare native amounts only within the same currency.",
    "rtgs|real time gross settlement": "RTGS means real-time gross settlement. Payments are settled individually as they are processed instead of being netted together in a batch.",
    "upi|unified payments interface": "UPI means Unified Payments Interface. NPCI developed this system for instant payments between bank accounts in India.",
    "ifsc|ifsc code|indian financial system code": "IFSC means Indian Financial System Code. The 11-character code identifies a bank branch for routing payments such as NEFT. It does not identify a customer or verify a beneficiary.",
    "neft|national electronic funds transfer": "NEFT means National Electronic Funds Transfer. The Reserve Bank of India operates this nationwide payment system, which processes transfers in batches.",
    "imps|immediate payment service": "IMPS means Immediate Payment Service. NPCI provides this service for instant transfers between participating institutions in India, including outside branch hours.",
    "ach|automated clearing house": "An automated clearing house (ACH) exchanges electronic payment instructions, often in batches. Settlement schedules depend on the system.",
    "swift": "SWIFT is a messaging network for standardized financial instructions. A message does not by itself prove final settlement.",
    "iban": "IBAN means International Bank Account Number. It is a standardized account identifier used in participating countries. This workbench does not validate payment instructions.",
    "bic|bank identifier code": "A BIC is a Business Identifier Code identifying an institution or branch in financial messages. It does not identify an individual customer account.",
    "standing order": "A standing order is an instruction from the payer to send regular payments under specified terms.",
    "direct debit": "A direct debit lets a payee collect payments under a mandate authorized by the payer. It differs from a standing order initiated by the payer.",
    "settlement": "Settlement completes a transfer of funds or assets between parties. Authorization or a pending entry may precede settlement.",
    "reconciliation": "Reconciliation compares independent records, identifies unmatched amounts or dates and documents how differences were resolved.",
    "principal": "Principal is the underlying sum borrowed. Outstanding principal excludes separately recorded interest and fees.",
    "interest": "Interest is the charge for borrowing or the return on funds placed with a bank. A recorded interest amount and a quoted rate measure different things.",
    "simple interest": "Simple interest uses the principal as its base. For a constant principal, multiply principal by the rate per period and the number of matching periods.",
    "compound interest": "Compound interest is calculated on principal plus accumulated interest. Frequency and timing affect the result.",
    "fixed rate": "A fixed rate stays unchanged for the agreed fixed period. The loan agreement sets what happens after it ends.",
    "floating rate|variable rate": "A floating or variable rate can change as its reference rate or agreed pricing terms change.",
    "emi|equated monthly instalment": "An EMI is an equated monthly instalment. It typically includes principal and interest. A scheduled EMI is different from a payment actually posted.",
    "amortisation|amortization": "Amortisation spreads repayment over time. A schedule shows how each instalment reduces principal and pays interest.",
    "tenor|loan tenure|loan term": "Loan tenor is the repayment length. Customer tenure on the profile instead measures time since the customer record was created.",
    "maturity date|maturity": "Maturity is the contractual end date of a loan or deposit. The agreement determines what is payable then.",
    "collateral": "Collateral is an asset pledged to support a credit obligation. Its current value, enforceability and existing claims require separate verification.",
    "secured loan": "A secured loan is supported by specified collateral. The lender must still assess repayment capacity.",
    "unsecured loan": "An unsecured loan has no specific pledged collateral. It still creates a contractual repayment obligation.",
    "disbursement|loan disbursement": "Disbursement means releasing loan proceeds. The financed amount is the original amount advanced. The outstanding amount can change as payments are made.",
    "outstanding balance|loan balance": "The outstanding balance is the amount recorded as still owed. A formal payoff quote can differ because of interest, dates or other charges.",
    "arrears|loan arrears": "Arrears are amounts due but unpaid. The branch report separates principal, interest, penalties and other arrears. Days past due describes duration instead of amount.",
    "dpd|days past due": "DPD means days past due. It counts how late a scheduled obligation is. The loans report distinguishes overdue days from the number of missed instalments.",
    "delinquency": "Delinquency describes a repayment that has fallen behind schedule. Check overdue days, unpaid amounts and payment postings together.",
    "npl|npl ratio|non performing loan": "NPL means non-performing loan. In this workbench, the NPL ratio is disbursed amount on loans over 90 days past due divided by total disbursed amount, multiplied by 100. It is an amount ratio, not a loan count.",
    "npa|non performing asset|non performing assets|nonperforming asset|nonperforming assets": "NPA means non-performing asset. For Indian commercial banks, the RBI sets rules for classifying assets that have stopped generating income. The applicable test depends on the facility. The dashboard’s NPL ratio cannot establish NPA status.",
    "gnpa|gnpas|gross npa|gross non performing assets|gnpa ratio|gross npa ratio": "GNPA means gross non-performing assets. The gross NPA ratio expresses gross NPAs as a percentage of gross advances, before the deductions used to calculate net NPAs.",
    "nnpa|nnpas|net npa|net non performing assets|nnpa ratio|net npa ratio": "NNPA means net non-performing assets. The bank applies prescribed deductions, including eligible provisions, to gross NPAs. The net NPA ratio expresses net NPAs as a percentage of net advances.",
    "sma|special mention account|special mention accounts": "SMA means Special Mention Account. Indian banks use this classification to flag early signs of repayment stress. An SMA flag alone does not establish that an account is an NPA.",
    "pcr|provision coverage ratio|provisioning coverage ratio": "PCR means provisioning coverage ratio. It compares provisions against gross non-performing assets. Use the bank’s approved reporting basis for the provisions included.",
    "exposure|credit exposure": "Credit exposure is the amount at risk if a borrower fails to pay. The large exposures report ranks outstanding CIB borrower balances within each currency.",
    "credit utilisation|limit utilisation": "Credit utilisation is the used limit divided by the total limit, multiplied by 100. A missing or zero limit cannot support that ratio.",
    "credit risk": "Credit risk is the possibility that a borrower fails to meet a payment obligation. Review arrears, actual payments and exposure together. A balance alone cannot establish the cause.",
    "credit score|bureau score": "A credit score summarizes risk information on a provider-specific scale. A score needs its provider, assessment date and scale before interpretation. It is not an approval.",
    "foir|fixed obligation to income ratio": "FOIR is the fixed obligation to income ratio. Divide verified recurring monthly obligations by verified income for the same month and currency, then multiply by 100. A ratio alone cannot establish eligibility.",
    "dti|debt to income ratio": "DTI means debt-to-income ratio. It compares recurring debt payments with income on a consistent time basis. Which payments and income qualify depends on policy.",
    "dscr|debt service coverage ratio": "DSCR compares cash available for debt service with principal and interest due in the same period. The numerator must follow the bank’s definition.",
    "ltv|loan to value": "Loan-to-value (LTV) is the loan amount divided by the eligible collateral value, expressed as a percentage. An appraisal and policy determine the eligible value.",
    "pd|probability of default": "PD is probability of default over a stated horizon. A posted late payment by itself does not provide a calibrated probability.",
    "lgd|loss given default": "LGD is loss given default, the share of exposure expected to be lost if default occurs, taking account of recoveries.",
    "ead|exposure at default": "EAD means exposure at default, the amount expected to be outstanding when a default occurs.",
    "ecl|expected credit loss": "Expected credit loss (ECL) estimates credit losses over a specified horizon. Probability of default, exposure and loss severity are important inputs. A branch NPL percentage alone is insufficient.",
    "provision|provisioning": "Provisioning recognizes an estimate of losses in the accounts. It does not record a customer payment or automatically release the borrower from the debt.",
    "write off|writeoff": "A write-off reduces a loan’s carrying amount when recovery is no longer reasonably expected. It does not by itself establish that the debt has been forgiven.",
    "liquidity risk": "Liquidity risk is the risk of being unable to meet obligations when due without unacceptable cost. A positive net position alone does not establish liquidity.",
    "market risk": "Market risk is exposure to adverse changes in market prices, interest rates, exchange rates or similar factors.",
    "operational risk": "Operational risk concerns loss from inadequate or failed processes, people, systems or external events.",
    "concentration risk": "Concentration risk arises when exposure depends heavily on a small number of borrowers, industries or funding sources. A top-five list is not a complete portfolio.",
    "gl|general ledger": "The general ledger (GL) is the bank’s accounting record organized by account. The finance summary reports mapped categories and preserves the units of each KPI.",
    "pnl|p&l|profit and loss": "A profit and loss statement compares income and expenses over a reporting period. The CEO view compares years and the CFO view shows movements in the selected month.",
    "net interest income|nii": "Net interest income (NII) is interest income minus interest expense over the same period. Net interest margin expresses this relative to average earning assets.",
    "nim|net interest margin": "Net interest margin (NIM) is interest income less interest expense divided by average earning assets, multiplied by 100. The GL summary reports the mapped percentage.",
    "cir|cost to income|cost to income ratio": "The cost-to-income ratio (CIR) divides mapped operating expenses by mapped operating income and multiplies by 100. To combine branches, use total cost over total income instead of averaging their percentages.",
    "roe|return on equity": "Return on equity (ROE) compares net income to shareholders’ equity, commonly averaged over the period.",
    "roa|return on assets": "Return on assets (ROA) compares net income with assets, commonly averaged over the period.",
    "net position": "In Customer 360, net position equals reported assets minus reported liabilities on a comparable currency basis. It covers the recorded relationship and may exclude external assets or debts.",
    "yoy|year over year": "Year over year compares a value with its counterpart one year earlier. Relative change divides the difference by the earlier value when that comparison is meaningful.",
    "mtd|month to date": "Month to date (MTD) covers the first day of the reporting month through the selected date.",
    "ytd|year to date": "Year to date (YTD) covers the first day of the reporting year through the selected date.",
    "percentage points|percentage point": "Percentage points measure the difference between two percentages. A move from 3% to 5% is an increase of 2 percentage points.",
    "basis point|basis points|bps": "One basis point is 0.01 percentage points. A one-percentage-point move equals 100 basis points.",
}

_ALIASES = {key: answer for variants, answer in TERMS.items() for key in variants.split("|")}
_START = re.compile(
    r"^(?:please )?(?:(?:can you |help me )?(?:explain|define|describe|understand|tell me about|"
    r"what(?: is| are| does| s)?|how (?:is|do i calculate|to calculate)|meaning of|definition of|"
    r"meaning|full form of|difference between|compare|formula for))\s+"
)
_END = re.compile(r"\s+(?:mean|means|stand for|meaning|definition|formula|calculation|calculated|full form|explained)$")

# Check the original request, including a quoted chart title, before accepting
# a selected report or replaying a previous NPL result. Share the rule with
# the standalone preview. See BANKING_VALIDATION.md for sources and limits.
_ASSET_CLASSIFICATION = re.compile(
    r"\b(?:(?:[gn][. _-]*)?n[. _-]*p[. _-]*as?|s[. _-]*m[. _-]*as?[012]?|"
    r"p[. _-]*c[. _-]*r|non[ _-]*performing[ _-]*assets?|special[ _-]*mention[ _-]*accounts?|"
    r"provision(?:ing)?[ _-]*coverage[ _-]*ratio)(?:ratio|bybranch|bysegment|branchwise|segmentwise)?\b",
    re.I,
)
_ASSET_QUESTION = (
    "No approved report supplies the requested asset classification or provisioning measure. "
    "I cannot derive it from the NPL ratio. Would you like a definition or a separate NPL report?"
)


# Payment-channel aggregates remain available for explicit report filters.
# A directory lookup, payment instruction or payment status needs another source.
_PAYMENT_LOOKUP = re.compile(
    r"\b(?:ifsc|indian financial system code|(?:upi|imps|neft) (?:id|pin|status|reference|utr|"
    r"fees?|limits?|beneficiary|charges?|refund|mandate|(?:payment|transaction|transfer) status))\b",
    re.I,
)
_PAYMENT_QUESTION = (
    "These reports cannot verify a branch code or individual payment details. "
    "Would you like a definition instead? Never enter a PIN or an OTP here."
)

# NPL_COLUMNS in dashboard_queries.py uses disbursed value and od_days > 90.
# loan_accounts counts *all* loans. Only the separate RM performance report
# counts distinct >90 DPD loans. Neither report can apply a new cutoff.
_DPD_UNIT = r"(?:d[. -]?p[. -]?d|days?[ -]+(?:past[ -]+due|late|overdue|in arrears|delinquent)|overdue days?)"
_DAYS = r"(?:[0-9]+|ten|fifteen|thirty|forty[ -]five|sixty|ninety)"
_STRICT = r"(?:>|over\b|above\b|more than\b|greater than\b)"
_NPL = r"\b(?:n[. -]?p[. -]?ls?|non[ -]?performing(?: loans?)?|bad loans?)\b"
_DPD_LIMIT = re.compile(
    # "DPD >= 60", "days past due of 45", "DPD 30-60", "overdue days = 90".
    rf"\b{_DPD_UNIT}(?=\b|[0-9])(?!\s*{_STRICT}\s*(?:90|ninety)\b)\s*"
    rf"(?:[=<>:≥≤]+|of|is|exactly|over|above|under|below|at least|at most|more than|"
    rf"greater than|less than|from|between)?\s*{_DAYS}\b|"
    # "45 days late", "60+ DPD", "90 DPD" and "90+ DPD" are not strictly >90.
    rf"\b(?!90\b|ninety\b){_DAYS}\s*\+?[ -]*{_DPD_UNIT}\b|"
    rf"(?<!over )(?<!above )(?<!more than )(?<!greater than )(?<!> )(?<!>)"
    rf"\b(?:90|ninety)\s*\+?[ -]*{_DPD_UNIT}\b|"
    rf"\b(?:no more than|not greater than|not over)\s+{_DAYS}\s*{_DPD_UNIT}\b|"
    rf"\b(?:past due|overdue|late|in arrears)\s+(?:for\s+)?(?!{_STRICT}\s*(?:90|ninety)\b)"
    rf"(?:[=<>:≥≤]+\s*|(?:over|under|at least|more than|less than)\s+)?{_DAYS}\s+days?\b|"
    rf"\b{_DPD_UNIT}\s+(?:bands?|buckets?|slabs?|ranges?)\b|"
    rf"\b{_DAYS}[- ]days?\s+(?:(?:cut[ -]?off|threshold)\b.{{0,40}})?{_NPL}|"
    rf"{_NPL}.{{0,55}}\b(?:{_DAYS}[- ]days?\s+(?:cut[ -]?off|threshold)\b|"
    rf"(?:using|at|after|threshold of|cut[ -]?off of|at least|under|exactly)\s+(?:a\s+)?{_DAYS}[- ]days?\b|"
    rf"{_STRICT}\s*(?!(?:90|ninety)\b){_DAYS}[- ]days?\b|[0-9]+\+(?!\d))",
    re.I,
)

# Bound the relationship to one clause. "NPL by branch and outstanding
# balances" asks for two reports and must not redefine the NPL denominator.
_RISK_MEASURE = (
    rf"(?:{_NPL}|\b(?:90|ninety)\s*{_DPD_UNIT}\b|"
    rf"\b{_DPD_UNIT}\s*{_STRICT}\s*(?:90|ninety)\b)"
)
_SAME_CLAUSE = r"(?:(?!\b(?:and|plus|also)\b)[^;.!?\n]){0,90}"
_STOCK = (
    r"\b(?:outstanding|(?:loan |credit )?stock|(?:unpaid|remaining) principal|"
    r"principal balances?|exposures?|(?:gross|net|total) (?:assets|advances|deposits)|"
    r"(?:loan|book|portfolio) balances?|balance[ -]weighted|count[ -]weighted|"
    r"by (?:loan |account |borrower )?count|custom (?:formula|denominator))\b"
)
_COUNT = (
    r"\b(?:(?<!total loan )(?<!total account )(?:counts?|how many|number of)"
    r"(?! (?:branches|segments|currencies|all loans)\b)|"
    r"(?:share|percentage|proportion|fraction) of (?:borrowers|loan accounts))\b"
)
_NPL_BASIS = re.compile(
    rf"{_RISK_MEASURE}{_SAME_CLAUSE}{_STOCK}|{_STOCK}{_SAME_CLAUSE}{_RISK_MEASURE}|"
    rf"^(?!.*\b(?:rms?|relationship managers?)\b).*?"
    rf"(?:{_RISK_MEASURE}{_SAME_CLAUSE}{_COUNT}|{_COUNT}{_SAME_CLAUSE}{_RISK_MEASURE})",
    re.I,
)
_NPL_CHOICES = ("crd-npl-branch", "ceo-npl-segment")
_CONTEXT_ONLY = r"(?!\s+(?:review|meeting|briefing|deck|presentation|planning|workshop)\b)"
_SOURCE_RULES = (
    (_ASSET_CLASSIFICATION, _ASSET_QUESTION, _NPL_CHOICES),
    (_PAYMENT_LOOKUP, _PAYMENT_QUESTION, ()),
    (
        re.compile(r"\b(?:external (?:credit )?bureau|cibil|experian|equifax|transunion)\b.{0,42}\b(?:scores?|ratings?|reports?)\b|\b(?:scores?|ratings?)\b.{0,26}\b(?:from|at) (?:the )?(?:external |credit )?bureau\b", re.I),
        "I cannot verify external bureau data. The customer profile can show an internal risk grade. Would you like that instead?",
        ("c360-profile",),
    ),
    (
        re.compile(r"\b(?:recovery|collection|repayment|conversion) (?:rates?|percentages?|ratios?)\b", re.I),
        "An approved denominator is missing for that rate. Which repayment amount or balance would you like to review?",
        (),
    ),
    (
        re.compile(r"\b(?:per|by|for (?:each|every)) (?:staff member|employees?|staff|tellers?|fte|worker|headcount)\b", re.I),
        "The reporting sources do not include staffing counts. Would you like a branch total without a staff breakdown?",
        (),
    ),
    (
        re.compile(r"\b(?:budget(?:ed|s)?|sales targets?|(?:annual|approved|monthly) targets?)\b" + _CONTEXT_ONLY, re.I),
        "I cannot verify a budget or target from this catalog. Which actual figure should I show?",
        (),
    ),
    (
        re.compile(r"\b(?:campaigns?|referral codes?|acquisition channels?|marketing attribution)\b" + _CONTEXT_ONLY, re.I),
        "The customer growth report has no campaign attribution. Would you like monthly new customer counts?",
        ("mkt-customer-growth",),
    ),
    (
        re.compile(r"(?<!ai )(?<!assistant )\b(?:per agent|by agents?|individual agents?|each agent|agents? (?:with|who|had|that|receiving|ranked))\b", re.I),
        "These reports cover transaction branches only. Would you like the branch inflow ranking?",
        ("agb-top-inflow",),
    ),
    (
        _DPD_LIMIT,
        "The branch and segment NPL reports use loans strictly over 90 days past due. "
        "I cannot apply a different cutoff or an exact-day filter. Would you like the standard measure?",
        _NPL_CHOICES,
    ),
    (
        _NPL_BASIS,
        "The NPL ratio uses disbursed amounts for loans over 90 days past due divided by all disbursed amounts. "
        "It cannot supply an outstanding-balance ratio or a count of overdue loans. Would you like the standard measure?",
        _NPL_CHOICES,
    ),
    (
        re.compile(r"\b(?:three|four|five|six|seven|eight|nine|ten|[3-9]|\d{2,}) (?:years?|yrs?) (?:ago|earlier|back)\b", re.I),
        "I cannot infer that comparison from the built-in trend. Enter two exact reporting dates to check coverage.",
        (),
    ),
    (
        re.compile(
            r"\b(?:repayments?|payments?)\b.{0,35}\b(?:for|of|by|across) (?:all|every|each) (?:the )?(?:rms?|(?:relationship )?managers?)\b"
            r"|\b(?:all|every|each) (?:the )?(?:rms?|(?:relationship )?managers?)\b.{0,35}\b(?:loan (?:repayments?|payments?)|repayments?)\b",
            re.I,
        ),
        "The repayment series requires a single relationship manager. Which manager should I use?",
        ("rm-loan-repayment",),
    ),
    (
        re.compile(
            r"\b(?:overall|aggregate|total)\s+(?:cib|corporate)\s+(?:loans?|lending|portfolio|exposures?)\b",
            re.I,
        ),
        "The exposure report covers the five largest CIB borrowers per currency. It cannot supply a corporate portfolio total. Would you like the largest exposures?",
        ("ceo-large-exposure",),
    ),
    (
        re.compile(
            r"\b(?:dormant(?: accounts?)? and frozen|frozen(?: accounts?)? and dormant)\b.{0,55}\b(?:list|details|masked|numbers?)\b"
            r"|\b(?:list|details|masked|numbers?)\b.{0,55}\b(?:dormant(?: accounts?)? and frozen|frozen(?: accounts?)? and dormant)\b",
            re.I,
        ),
        "The individual dormant account list excludes frozen accounts. Would you like a status breakdown instead?",
        ("mkt-retail-status",),
    ),
)


def source_limit(prompt: str) -> tuple[str, tuple[str, ...]] | None:
    """Allow explanations but require a distinct source for unsupported measures."""
    text = unicodedata.normalize("NFKC", prompt).replace("_", " ")
    for pattern, question, choices in _SOURCE_RULES:
        if pattern.search(text):
            return question, choices
    return None


def preview_glossary() -> dict:
    return {
        "concepts": dict(_ALIASES),
        "definitionStart": _START.pattern,
        "definitionEnd": _END.pattern,
        "sourceLimits": [[pattern.pattern, question, list(ids)] for pattern, question, ids in _SOURCE_RULES],
    }


def glossary_reply(prompt: str) -> str | None:
    """Require the whole concept to match, avoiding silent loss of scope or qualifiers."""
    query = re.sub(r"[^a-z0-9&]+", " ", routing_text(prompt)).strip()
    query = re.sub(r"\s+(?:please|in simple terms|in simple words|in banking|for me)$", "", query)
    if not (_START.match(query) or _END.search(query) or re.search(r"\b(?:vs|versus)\b", query)):
        return None
    value = _END.sub("", _START.sub("", query))
    value = re.sub(r"^(?:the )?(?:difference between|meaning of|full form of|formula for) ", "", value)
    if re.fullmatch(r"gross (?:and|vs|versus) net (?:npas?|non performing assets?)", value):
        value = "gnpa vs nnpa"
    terms = re.split(r"\s+(?:vs|versus|and|or)\s+", value) if value not in _ALIASES else [value]
    if not 1 <= len(terms) <= 2:
        return None
    answers = [_ALIASES.get(re.sub(r"^(?:an?|the) ", "", term)) for term in terms]
    if any(answer is None for answer in answers):
        return None
    return "\n\n".join(dict.fromkeys(answers))
