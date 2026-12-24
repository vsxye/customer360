from __future__ import annotations

from dataclasses import dataclass

from app.services.dashboard_queries import DASHBOARD_METRICS, RM_CUSTOMERS


@dataclass(frozen=True)
class ApprovedQuerySpec:
    name: str
    required_params: tuple[str, ...]
    timeout_seconds: int
    max_rows: int
    scope: str  # "customer" | "account"
    description: str
    sql: str


APPROVED_QUERY_REGISTRY: dict[str, ApprovedQuerySpec] = {
    "BRANCH_NAME": ApprovedQuerySpec(
        name="BRANCH_NAME", required_params=("branch_code",), timeout_seconds=4, max_rows=1,
        scope="bank", description="Recorded branch name lookup.",
        sql="""SELECT MIN(TRIM(branch_name)) AS branch_name FROM dtmas_brn_details_fcubs
            WHERE branch_code = :branch_code HAVING COUNT(DISTINCT TRIM(branch_name)) = 1""",
    ),
    "NBS_RISK_RATING": ApprovedQuerySpec(
        name="NBS_RISK_RATING", required_params=("cust_no",), timeout_seconds=4, max_rows=1,
        scope="customer", description="Recorded NBS risk rating; not a numeric bureau score.",
        sql="SELECT MAX(risk_rating) AS risk_rating FROM dtmas_cif_details_fcubs_nbs WHERE cust_no = :cust_no",
    ),
    "ACCOUNT_CUSTOMER": ApprovedQuerySpec(
        name="ACCOUNT_CUSTOMER",
        required_params=("account_no",),
        timeout_seconds=5,
        max_rows=2,
        scope="account",
        description="Resolve a deposit or loan account to its unique customer number.",
        sql="""
            SELECT cust_no FROM tvmas_account_products WHERE account_no = :account_no
            UNION
            SELECT cust_no FROM tvmas_account_products_loans WHERE account_no = :account_no
        """,
    ),
    "CUSTOMER_REFERENCE": ApprovedQuerySpec(
        "CUSTOMER_REFERENCE", ("cust_no",), 5, 2, "customer",
        "Check identifier uniqueness in the primary and secondary reference sources.",
        """
            SELECT 'primary' AS origin, COUNT(*) AS matches FROM dtmas_cif_details
            WHERE cust_no = :cust_no
            UNION ALL
            SELECT 'secondary', COUNT(*) FROM dtmas_cif_details_fcubs
            WHERE cust_no = :cust_no
        """,
    ),
    "CUSTOMER_ACCOUNT_OPTIONS": ApprovedQuerySpec(
        "CUSTOMER_ACCOUNT_OPTIONS", ("cust_no", "exec_date"), 8, 201, "customer",
        "Linked products open by the selected date, with their recorded status and currency.",
        """
            SELECT account_no, 'deposit' AS kind, product, currency, account_status AS status
            FROM tvmas_account_products
            WHERE cust_no = :cust_no
              AND (open_date IS NULL OR open_date < :exec_date + 1)
              AND (module IS NULL OR UPPER(module) <> 'CL')
              AND (product_category IS NULL OR UPPER(product_category) <> 'LOAN')
            UNION ALL
            SELECT account_no, 'loan', product, currency, account_status
            FROM tvmas_account_products_loans
            WHERE cust_no = :cust_no AND (open_date IS NULL OR open_date < :exec_date + 1)
            ORDER BY kind, account_no
        """,
    ),
    "CUSTOMER_PERIODS": ApprovedQuerySpec(
        "CUSTOMER_PERIODS", ("cust_no",), 6, 36, "customer",
        "Recent available dates for deposit and loan snapshots. Not payment dates.",
        """
            SELECT DISTINCT exec_date, 'deposit' AS kind FROM tvmas_cas_details
            WHERE cif_no = :cust_no AND exec_date IS NOT NULL
            UNION ALL
            SELECT DISTINCT exec_date, 'loan' FROM tvmas_cl_details
            WHERE cif_id = :cust_no AND exec_date IS NOT NULL
            ORDER BY exec_date DESC, kind
        """,
    ),
    "RM_REFERENCE": ApprovedQuerySpec(
        "RM_REFERENCE", ("rm_id",), 5, 1, "relationship-manager",
        "Require an unambiguous non-pooled name for an explicit manager ID.",
        """
            SELECT MIN(TRIM(relationship_mngr)) AS rm_name
            FROM dtmas_cif_details_fcubs
            WHERE rm_id = :rm_id
            HAVING COUNT(DISTINCT TRIM(relationship_mngr)) = 1
               AND COUNT(TRIM(relationship_mngr)) = COUNT(*)
               AND UPPER(MIN(TRIM(relationship_mngr))) <> 'RETAIL'
        """,
    ),
    "RM_LINKED_CUSTOMERS": ApprovedQuerySpec(
        "RM_LINKED_CUSTOMERS", ("rm_id",), 8, 201, "relationship-manager",
        "Customer identifiers with a single recorded RM assignment. Entitlements are checked per CIF.",
        RM_CUSTOMERS + " ORDER BY c.cust_no",
    ),
    "RECENT_CASH_FLOW": ApprovedQuerySpec(
        name="RECENT_CASH_FLOW",
        required_params=("cust_no", "history_start", "exec_date"),
        timeout_seconds=8,
        max_rows=30,
        scope="customer",
        description="Daily local-currency credits and debits over the 30 days ending on the selected date.",
        sql="""
            SELECT TRUNC(atn.exec_date) AS transaction_date,
                   SUM(CASE WHEN atn.drcr_ind = 'C' THEN atn.lcy_amount ELSE 0 END) AS inflow,
                   SUM(CASE WHEN atn.drcr_ind = 'D' THEN atn.lcy_amount ELSE 0 END) AS outflow
            FROM ftmas_atn_balance_fcubs atn
            WHERE atn.related_customer = :cust_no
              AND atn.exec_date >= :history_start
              AND atn.exec_date >= :exec_date - 29
              AND atn.exec_date < :exec_date + 1
            GROUP BY TRUNC(atn.exec_date)
            ORDER BY transaction_date DESC
        """,
    ),
    "CUSTOMER_PROFILE": ApprovedQuerySpec(
        name="CUSTOMER_PROFILE",
        required_params=("cust_no",),
        timeout_seconds=5,
        max_rows=1,
        scope="customer",
        description="Customer identity, contact, KYC, risk profile, and credit rating from dtmas_cif_details.",
        sql="""
            SELECT
                cif.cust_name,
                cif.cust_no,
                cif.per_sex,
                cif.per_passport_no,
                cif.per_mobile_number,
                cif.per_e_mail,
                cif.hometelephone,
                cif.per_dt_of_birth,
                cif.kyc_details,
                cif.cust_type,
                cif.checker_dt_stamp AS cif_creation_date,
                cif.business_segment,
                cif.risk_profile,
                cif.credit_rating,
                cif.cif_branch,
                cif.rm_id,
                cif.relationship_mngr,
                cif.per_national_id,
                cif.ppt_exp_date
            FROM dtmas_cif_details cif
            WHERE cif.cust_no = :cust_no
        """,
    ),
    "TOTAL_ASSETS": ApprovedQuerySpec(
        name="TOTAL_ASSETS",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=5,
        max_rows=1,
        scope="customer",
        description="Total deposit/CASA balance (LCY) as of the selected date.",
        sql="""
            SELECT SUM(cas.ACC_CURRENT_BAL_LCY) AS total_assets
            FROM TVMAS_CAS_DETAILS cas
            WHERE cas.CIF_NO = :cust_no
              AND cas.EXEC_DATE = :exec_date
        """,
    ),
    "TOTAL_LIABILITIES": ApprovedQuerySpec(
        name="TOTAL_LIABILITIES",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=5,
        max_rows=1,
        scope="customer",
        description="Active MWK loan outstanding as of the selected date. Blank for mixed, unknown or non-local currencies.",
        sql="""
            SELECT CASE WHEN COUNT(*) = COUNT(CCY_CODE) AND COUNT(DISTINCT CCY_CODE) = 1
                               AND MIN(CCY_CODE) = 'MWK' THEN SUM(TOTAL_OUTSTANDING) END AS total_liabilities
            FROM TVMAS_CL_DETAILS
            WHERE CIF_ID = :cust_no
              AND LON_STATUS = 'A'
              AND EXEC_DATE = :exec_date
        """,
    ),
    "ACCOUNT_SUMMARY": ApprovedQuerySpec(
        name="ACCOUNT_SUMMARY",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=8,
        max_rows=100,
        scope="customer",
        description="Deposit, savings, and current accounts with ACY/LCY balances.",
        sql="""
            SELECT DISTINCT
                x.account_no,
                x.product,
                x.product_category,
                x.account_status,
                x.open_date,
                y.ACC_CURRENT_BAL_ACY,
                y.ACC_CCY AS currency,
                y.ACC_CURRENT_BAL_LCY
            FROM tvmas_account_products x
            JOIN tvmas_cas_details y
              ON x.account_no = y.CIF_ACC_NUM AND x.cust_no = y.CIF_NO
            WHERE x.cust_no = :cust_no
              AND y.exec_date = :exec_date
        """,
    ),
    "LOAN_SUMMARY": ApprovedQuerySpec(
        name="LOAN_SUMMARY",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=8,
        max_rows=100,
        scope="customer",
        description="Loan accounts with principal, interest, and arrears breakdown.",
        sql="""
            SELECT
                x.account_no,
                x.product,
                x.product_category,
                x.account_status,
                x.open_date,
                y.total_outstanding,
                y.ccy_code AS currency,
                y.principal_outstanding,
                y.interest_outstanding,
                y.interest_arr,
                y.principal_arr,
                y.total_arr
            FROM tvmas_account_products_loans x
            JOIN tvmas_cl_details y
              ON x.account_no = y.LON_ACC_NO AND x.cust_no = y.CIF_ID
            WHERE x.cust_no = :cust_no
              AND y.exec_date = :exec_date
        """,
    ),
    "DEPOSIT_HISTORY": ApprovedQuerySpec(
        name="DEPOSIT_HISTORY",
        required_params=("cust_no", "history_start", "exec_date"),
        timeout_seconds=10,
        max_rows=360,
        scope="account",
        description="Latest available closing balance per account per month.",
        sql="""
            SELECT t.CIF_ACC_NUM, EXTRACT(YEAR FROM t.calendar_date) AS year,
                   EXTRACT(MONTH FROM t.calendar_date) AS month,
                   t.calendar_date, t.ACC_CURRENT_BAL_LCY
            FROM (
                SELECT c.CIF_ACC_NUM, d.calendar_date, c.ACC_CURRENT_BAL_LCY,
                       ROW_NUMBER() OVER (
                           PARTITION BY c.CIF_ACC_NUM,
                                        EXTRACT(YEAR FROM d.calendar_date),
                                        EXTRACT(MONTH FROM d.calendar_date)
                           ORDER BY d.calendar_date DESC
                       ) AS rn
                FROM TVMAS_CAS_DETAILS c
                JOIN DTMAS_TIME_SERIES d ON c.EXEC_DATE = d.CALENDAR_DATE
                WHERE c.CIF_NO = :cust_no
                  AND c.exec_date >= :history_start
                  AND d.calendar_date <= :exec_date
            ) t
            WHERE t.rn = 1
            ORDER BY t.CIF_ACC_NUM, year, month
        """,
    ),
    "INFLOW_OUTFLOW": ApprovedQuerySpec(
        name="INFLOW_OUTFLOW",
        required_params=("cust_no", "history_start", "exec_date"),
        timeout_seconds=10,
        max_rows=120,
        scope="customer",
        description="Monthly credit inflows vs debit outflows.",
        sql="""
            SELECT
                SUM(CASE WHEN atn.DRCR_IND = 'C' THEN atn.LCY_AMOUNT ELSE 0 END) AS inflow,
                SUM(CASE WHEN atn.DRCR_IND = 'D' THEN atn.LCY_AMOUNT ELSE 0 END) AS outflow,
                dt.cal_month,
                dt.cal_year
            FROM ftmas_atn_balance_fcubs atn
            JOIN dtmas_time_series dt ON TRUNC(atn.exec_date) = dt.calendar_date
            WHERE atn.related_customer = :cust_no
              AND atn.exec_date >= :history_start
              AND atn.exec_date < :exec_date + 1
            GROUP BY dt.cal_month, dt.cal_year
            ORDER BY dt.cal_year DESC, MAX(dt.calendar_date) DESC
        """,
    ),
    "DELINQUENCY_HISTORY": ApprovedQuerySpec(
        name="DELINQUENCY_HISTORY",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=8,
        max_rows=100,
        scope="customer",
        description="Delinquent loans where OD_DAYS > 0 as of selected date.",
        sql="""
            SELECT lon_acc_no, exec_date, NVL(od_days, 0) AS od_days,
                   principal_arr, interest_arr, total_arr
            FROM tvmas_cl_details
            WHERE exec_date = :exec_date
              AND od_days > 0
              AND cif_id = :cust_no
        """,
    ),
    "CROSS_BORDER_TRANSACTIONS": ApprovedQuerySpec(
        name="CROSS_BORDER_TRANSACTIONS",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=8,
        max_rows=200,
        scope="customer",
        description="Cross-border transfers filtered by approved network codes.",
        sql="""
            SELECT ft.TXN_REF_NO, ft.TXN_BRANCH, ft.TRANSFER_CCY,
                   ft.TRANSFER_AMT, ft.NETWORK_CODE, dt.calendar_date,
                   cif.business_segment
            FROM ftmas_ft_fund_transfer_fcubs ft
            JOIN dtmas_time_series dt ON ft.EXEC_DATE = dt.calendar_date
            JOIN dtmas_cif_details_fcubs cif ON ft.CUSTOMER_NO = cif.CUST_NO
            WHERE cif.cust_no = :cust_no
              AND ft.network_code IN ('XCROSS_TRANSFER', 'XCROSS_MT', 'XCR_TRANSFER_IN', 'XCROSS_FC_TRF')
              AND ft.exec_date = :exec_date
        """,
    ),
    "TRANSACTION_CHANNELS": ApprovedQuerySpec(
        name="TRANSACTION_CHANNELS",
        required_params=("cust_no", "start_date", "exec_date"),
        timeout_seconds=8,
        max_rows=200,
        scope="customer",
        description="Channel-level transaction count and transfer amount by month.",
        sql="""
            SELECT x.ACCESS_CHANNEL, x.debit_Ac_no, x.transfer_ccy AS currency,
                   SUM(x.TRANSFER_AMT) AS transfer_amount,
                   COUNT(x.TRN_REF_NO) AS transaction_count,
                   y.cal_year, y.cal_month
            FROM tvmas_transaction_channel x
            JOIN dtmas_time_series y ON TRUNC(x.trn_dt) = y.calendar_date
            WHERE x.cust_no = :cust_no
              AND x.trn_dt >= :start_date
              AND x.trn_dt < :exec_date + 1
            GROUP BY x.ACCESS_CHANNEL, x.debit_Ac_no, x.transfer_ccy, y.cal_year, y.cal_month
            ORDER BY y.cal_year, y.cal_month
        """,
    ),
    "CREDIT_UTILISATION": ApprovedQuerySpec(
        name="CREDIT_UTILISATION",
        required_params=("cust_no", "exec_date"),
        timeout_seconds=8,
        max_rows=50,
        scope="customer",
        description="ELCM facility total limit, used limit, and utilisation %.",
        sql="""
            SELECT B.LIMIT_AMT AS TOTAL_LIMIT,
                   B.LIMIT_UTILISATION AS USED_LIMIT,
                   (NVL(B.LIMIT_UTILISATION, 0) / NULLIF(NVL(B.LIMIT_AMT, 0), 0)) * 100 AS UTILISATION_PERCENT,
                   'ELCM' AS MODULE,
                   B.EXEC_DATE
            FROM (SELECT LIAB_NO, MIN(CIF_ID) AS CIF_ID FROM DTMAS_ELCM_FACILITY_FCUBS
                  GROUP BY LIAB_NO HAVING COUNT(DISTINCT CIF_ID) = 1) A
            JOIN FTMAS_ELCM_FACILITY_FCUBS B ON A.LIAB_NO = B.LIAB_NO
            WHERE B.EXEC_DATE = :exec_date
              AND A.CIF_ID = :cust_no
        """,
    ),
}

APPROVED_QUERY_REGISTRY.update(
    {
        metric.tool: ApprovedQuerySpec(
            name=metric.tool,
            required_params=metric.binds,
            timeout_seconds=25,
            max_rows=metric.row_limit,
            scope=metric.scope,
            description=metric.description,
            sql=metric.sql,
        )
        for metric in DASHBOARD_METRICS.values()
    }
)

profile = APPROVED_QUERY_REGISTRY["CUSTOMER_PROFILE"]
APPROVED_QUERY_REGISTRY["CUSTOMER_PROFILE_FCUBS"] = ApprovedQuerySpec(
    name="CUSTOMER_PROFILE_FCUBS",
    required_params=profile.required_params,
    timeout_seconds=profile.timeout_seconds,
    max_rows=profile.max_rows,
    scope=profile.scope,
    description="Customer profile from the Flexcube customer dimension when the secondary profile feed has no match.",
    sql=profile.sql.replace("FROM dtmas_cif_details cif", "FROM dtmas_cif_details_fcubs cif").replace(
        "cif.checker_dt_stamp AS cif_creation_date", "cif.cif_creation_date",
    ) + " ORDER BY cif.checker_dt_stamp DESC NULLS LAST, cif.mod_no DESC NULLS LAST",
)


# Credit evidence only; these records do not establish verified monthly income.
APPROVED_QUERY_REGISTRY.update({
    "CREDIT_PROFILE_INCOME": ApprovedQuerySpec(
        name="CREDIT_PROFILE_INCOME", required_params=("cust_no",),
        timeout_seconds=5, max_rows=2, scope="customer",
        description="Customer-reference salary and other income; currency, frequency, effective date and verification are unknown.",
        sql="""SELECT salary, other_income FROM dtmas_cif_details_fcubs WHERE cust_no = :cust_no""",
    ),
    "CREDIT_NBS_PROFILE_INCOME": ApprovedQuerySpec(
        name="CREDIT_NBS_PROFILE_INCOME", required_params=("cust_no",),
        timeout_seconds=5, max_rows=2, scope="customer",
        description="NBS customer-reference salary and other income; currency, frequency, freshness and verification are unknown. Never substitute as verified monthly income.",
        sql="""SELECT salary, other_income FROM dtmas_cif_details_fcubs_nbs WHERE cust_no = :cust_no""",
    ),
    "CREDIT_APPLICATION_INCOME": ApprovedQuerySpec(
        name="CREDIT_APPLICATION_INCOME", required_params=("cust_no",),
        timeout_seconds=8, max_rows=101, scope="customer",
        description="Recorded loan-application income and EMI terms; loan currency does not establish income currency, and recorded income is not verified monthly income.",
        sql="""SELECT applicant_income, currency AS loan_currency, emi_amount, emi_freq,
                      emi_freq_unit, account_status, auth_stat
               FROM cltb_account_master_fcubs WHERE customer_id = :cust_no""",
    ),
    "CREDIT_RECORDED_INCOME": ApprovedQuerySpec(
        name="CREDIT_RECORDED_INCOME", required_params=("cust_no",),
        timeout_seconds=5, max_rows=2, scope="customer",
        description="Recorded income and expense fields; frequency and verification unknown.",
        sql="""SELECT salary, other_income, loan_payment, rent, insurance,
                      other_expenses, ccy_pers_incexp
               FROM STTM_CUST_PROFESSIONAL_FCUBS WHERE customer_no = :cust_no""",
    ),
    "CREDIT_LOAN_EVIDENCE": ApprovedQuerySpec(
        name="CREDIT_LOAN_EVIDENCE", required_params=("cust_no", "exec_date"),
        timeout_seconds=8, max_rows=101, scope="customer",
        description="Loan snapshot including repayment frequency and arrears.",
        sql="""SELECT lon_acc_no, lon_status, ccy_code, emi_amt, frequency, unit,
                      total_outstanding, od_days, total_arr, no_of_missed_schdl
               FROM TVMAS_CL_DETAILS WHERE cif_id = :cust_no AND exec_date = :exec_date""",
    ),
})


@dataclass(frozen=True)
class ReportFocus:
    """Reviewed predicates, applied before grouping, ranking and row limits."""

    anchor: str
    account: str = ""
    branch: str = ""
    currency: str = ""


# Only these fixed SQL expressions are eligible for a contextual bind. The
# anchor must match once so edits to a report cannot silently remove a filter.
REPORT_FOCUS = {
    "ACCOUNT_SUMMARY": ReportFocus("WHERE x.cust_no = :cust_no", "x.account_no", "y.acc_branch_code", "y.acc_ccy"),
    "LOAN_SUMMARY": ReportFocus("WHERE x.cust_no = :cust_no", "x.account_no", "y.branch_code", "y.ccy_code"),
    "DEPOSIT_HISTORY": ReportFocus("WHERE c.CIF_NO = :cust_no", "c.cif_acc_num", "c.acc_branch_code", "c.acc_ccy"),
    "INFLOW_OUTFLOW": ReportFocus("WHERE atn.related_customer = :cust_no", "atn.ac_no", "atn.txn_branch", "atn.ac_ccy"),
    "RECENT_CASH_FLOW": ReportFocus("WHERE atn.related_customer = :cust_no", "atn.ac_no", "atn.txn_branch", "atn.ac_ccy"),
    "TRANSACTION_CHANNELS": ReportFocus("WHERE x.cust_no = :cust_no", "x.debit_ac_no", currency="x.transfer_ccy"),
    "DELINQUENCY_HISTORY": ReportFocus("WHERE exec_date = :exec_date", "lon_acc_no", "branch_code", "ccy_code"),
    "CUSTOMER_CREDIT_HISTORY": ReportFocus("WHERE cif_id = :cust_no", "lon_acc_no", "branch_code", "ccy_code"),
    "CUSTOMER_LOAN_REPAYMENT": ReportFocus("WHERE p.paid_date >= :start_date", "p.account_number", currency="l.currency"),
    "CROSS_BORDER_TRANSACTIONS": ReportFocus("WHERE cif.cust_no = :cust_no", branch="ft.txn_branch", currency="ft.transfer_ccy"),
    "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY": ReportFocus("WHERE t.exec_date>=:month_start", branch="t.txn_branch", currency="t.ac_ccy"),
    "AGENCY_TOP_INFLOW_BRANCHES": ReportFocus("WHERE t.exec_date>=:month_start", branch="t.txn_branch", currency="t.ac_ccy"),
    "AGENCY_BRANCH_DEPOSIT_RANK": ReportFocus("WHERE a.exec_date=:exec_date", branch="a.acc_branch_code"),
    "CREDIT_NPL_BY_BRANCH": ReportFocus("WHERE l.exec_date=:exec_date", branch="l.branch_code", currency="l.ccy_code"),
    "CREDIT_BRANCH_ARREARS": ReportFocus("WHERE l.exec_date=:exec_date", branch="l.branch_code", currency="l.ccy_code"),
    "CREDIT_BRANCH_FINANCED": ReportFocus("WHERE l.exec_date=:exec_date", branch="l.branch_code", currency="l.ccy_code"),
    "MARKETING_DORMANT_ACCOUNTS": ReportFocus("WHERE a.exec_date=:exec_date", branch="a.acc_branch_code", currency="a.acc_ccy"),
    "MARKETING_DORMANT_BY_BRANCH": ReportFocus("WHERE a.exec_date=:exec_date", branch="a.acc_branch_code", currency="a.acc_ccy"),
    "CEO_COST_TO_INCOME": ReportFocus("WHERE g.leaf = 'Y'", branch="g.branch_code"),
    "CEO_TOP_FEE_BRANCHES": ReportFocus("WHERE v.exec_date = :exec_date", branch="v.branch_code"),
    "CEO_BOTTOM_FEE_BRANCHES": ReportFocus("WHERE v.exec_date = :exec_date", branch="v.branch_code"),
    "CEO_NPL_BY_SEGMENT": ReportFocus("WHERE l.exec_date = :exec_date", branch="l.branch_code", currency="l.ccy_code"),
    "CFO_BRANCH_PROFIT": ReportFocus("WHERE g.leaf='Y'", branch="g.branch_code"),
    "HOB_NET_INTEREST": ReportFocus("WHERE a.exec_date=:exec_date", branch="a.acc_branch_code", currency="a.acc_ccy"),
    "HOB_HNI_DEPOSIT_TREND": ReportFocus("WHERE c.business_segment='HNI'", branch="a.acc_branch_code", currency="a.acc_ccy"),
    "RM_BEST_BY_BRANCH": ReportFocus("WHERE a.exec_date = :exec_date", branch="a.acc_branch_code"),
    "RM_ACCOUNT_STATUS": ReportFocus("WHERE a.exec_date=:exec_date", branch="a.acc_branch_code", currency="a.acc_ccy"),
    "RM_DEPOSIT_HISTORY": ReportFocus("WHERE a.exec_date BETWEEN :start_date AND :exec_date", branch="a.acc_branch_code"),
    "RM_HNI_LOAN_HISTORY": ReportFocus("WHERE l.exec_date BETWEEN :start_date AND :exec_date", branch="l.branch_code", currency="l.ccy_code"),
    "RM_LOAN_REPAYMENT": ReportFocus("WHERE t.exec_date >= :start_date", branch="t.txn_branch", currency="t.ac_ccy"),
}


def focused_query(spec: ApprovedQuerySpec, params: dict) -> tuple[str, dict]:
    sql = spec.sql
    binds = {key: params[key] for key in spec.required_params}
    focus = REPORT_FOCUS.get(spec.name)
    conditions = []
    for dimension in ("account", "branch", "currency"):
        key = "selected_" + dimension
        if key not in params:
            continue
        column = getattr(focus, dimension, "")
        if not column or sql.count(focus.anchor) != 1:
            raise ValueError(f"This report does not support filtering by {dimension}.")
        conditions.append(f"{column} = :{key}")
        binds[key] = params[key]
    if conditions:
        sql = sql.replace(focus.anchor, focus.anchor + " AND " + " AND ".join(conditions))
    return sql, binds


def catalog_statements():
    """Compile all optional filters when checking import coverage and compatibility."""
    from datetime import date

    for spec in APPROVED_QUERY_REGISTRY.values():
        params = {
            key: date(2000, 1, 1) if key.endswith(("_date", "_start")) else
                 2000 if key == "year" else "0"
            for key in spec.required_params
        }
        focus = REPORT_FOCUS.get(spec.name)
        for key in ("account", "branch", "currency"):
            if getattr(focus, key, ""):
                params["selected_" + key] = "0"
        yield spec.name, *focused_query(spec, params)
