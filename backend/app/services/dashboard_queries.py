"""Read-only, date-bound definitions for the enterprise dashboard metrics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DashboardMetric:
    title: str
    tool: str
    binds: tuple[str, ...]
    scope: str
    description: str
    sql: str
    row_limit: int = 100


# Collapse reference rows to a single classification per GL code. Codes mapped to
# conflicting report categories are excluded instead of multiplying ledger balances.
PL_MAP = """
    SELECT gl_code, MIN(caption_2) AS category, MIN(caption_3) AS direction
    FROM siastm_rep_maint_detail
    WHERE rep_id = 'PROFIT_AND_LOSS' AND caption_3 IN ('INCOME', 'EXPENSE')
    GROUP BY gl_code
    HAVING COUNT(DISTINCT caption_2) = 1 AND COUNT(DISTINCT caption_3) = 1
"""
BRANCHES = """
    SELECT branch_code, MAX(branch_name) AS branch_name
    FROM dtmas_brn_details_fcubs
    GROUP BY branch_code
    HAVING COUNT(DISTINCT TRIM(branch_name)) = 1
"""
CIF_SEGMENTS = """
    SELECT cust_no, MIN(business_segment) AS business_segment
    FROM dtmas_cif_details_fcubs
    GROUP BY cust_no
    HAVING COUNT(DISTINCT business_segment) <= 1
"""
RM_CUSTOMERS = """
    SELECT c.cust_no FROM dtmas_cif_details_fcubs c
    WHERE c.cust_no IS NOT NULL
    GROUP BY c.cust_no
    HAVING COUNT(*) = COUNT(c.rm_id) AND COUNT(DISTINCT c.rm_id) = 1
       AND MIN(c.rm_id) = :rm_id
       AND COUNT(DISTINCT TRIM(c.relationship_mngr)) = 1
       AND UPPER(MIN(TRIM(c.relationship_mngr))) <> 'RETAIL'
"""
# Current data uses the first column for CASA customer class and the LD view for
# term deposits. The report uses the local-currency balances published by each feed.
RETAIL_BALANCES = """
    SELECT c.exec_date,
           CASE c.acc_type WHEN 'S' THEN 'Savings' WHEN 'U' THEN 'Current' WHEN 'Y' THEN 'Term deposit' END AS product,
           c.acc_current_bal_lcy AS balance
    FROM tvmas_cas_details c
    WHERE c.exec_date >= :start_date AND c.exec_date <= :exec_date
      AND (c.exec_date = LAST_DAY(c.exec_date) OR c.exec_date = :exec_date)
      AND c.acc_type IN ('S', 'U', 'Y')
      AND EXISTS (SELECT 1 FROM dtmas_cif_details_fcubs r
                  WHERE r.cust_no = c.cif_no AND r.business_segment = 'Retail')
    UNION ALL
    SELECT d.exec_date, 'Term deposit', d.lcy_amount
    FROM tvmas_ld_deposit d
    WHERE d.exec_date >= :start_date AND d.exec_date <= :exec_date
      AND (d.exec_date = LAST_DAY(d.exec_date) OR d.exec_date = :exec_date)
      AND EXISTS (SELECT 1 FROM dtmas_cif_details_fcubs r
                  WHERE r.cust_no = d.counterparty AND r.business_segment = 'Retail')
"""
CAS_STATUS = """
    CASE WHEN a.record_stat = 'C' THEN 'Attrition'
         WHEN a.record_stat = 'O' AND a.acc_frozen_stat = 'Y' THEN 'Frozen'
         WHEN a.record_stat = 'O' AND a.acc_dormant_stat = 'Y' THEN 'Dormant'
         WHEN a.record_stat = 'O' AND a.acc_dormant_stat = 'N' AND a.acc_frozen_stat = 'N' THEN 'Active'
         ELSE 'Inactive' END
"""
NPL_COLUMNS = """
    COUNT(DISTINCT l.lon_acc_no) AS loan_accounts,
    SUM(l.lon_dis_amt) AS disbursed_amount,
    SUM(CASE WHEN l.od_days > 90 THEN l.lon_dis_amt ELSE 0 END) AS nonperforming_amount,
    ROUND(100 * SUM(CASE WHEN l.od_days > 90 THEN l.lon_dis_amt ELSE 0 END)
          / NULLIF(SUM(l.lon_dis_amt), 0), 2) AS npl_pct
"""
DATE_ONLY = ("exec_date",)
HISTORY = ("start_date", "exec_date")
CUSTOMER_HISTORY = ("cust_no", *HISTORY)
RM_SNAPSHOT = ("rm_id", "exec_date")
RM_HISTORY = ("rm_id", *HISTORY)


def _fee_ranking(order: str) -> str:
    return f"""
        SELECT v.branch_code, b.branch_name, SUM(v.balance) AS net_fees_and_commission_lcy
        FROM vw_gl_bal v
        LEFT JOIN ({BRANCHES}) b ON b.branch_code = v.branch_code
        WHERE v.exec_date = :exec_date AND v.category = 'FEES AND COMMISSIONS'
        GROUP BY v.branch_code, b.branch_name
        ORDER BY net_fees_and_commission_lcy {order} NULLS LAST, v.branch_code
        FETCH FIRST 5 ROWS ONLY
    """


DASHBOARD_METRICS: dict[str, DashboardMetric] = {
    "c360-credit-history": DashboardMetric(
        "Recorded Loan History", "CUSTOMER_CREDIT_HISTORY", CUSTOMER_HISTORY, "customer",
        "Historical bank loan snapshots in the selected reporting range, including recorded overdue days, missed schedules, arrears and outstanding by loan currency. These are not an external bureau report or proof that every scheduled instalment was paid on time.",
        """
        SELECT exec_date, ccy_code AS currency, lon_acc_no,
               od_days, no_of_missed_schdl, total_arr, total_outstanding
        FROM tvmas_cl_details
        WHERE cif_id = :cust_no AND exec_date >= :start_date AND exec_date <= :exec_date
        ORDER BY exec_date, lon_acc_no
        """, 1000,
    ),
    "c360-loan-repayment": DashboardMetric(
        "Loan Repayment Trend", "CUSTOMER_LOAN_REPAYMENT", CUSTOMER_HISTORY, "customer",
        "Posted loan payments by month and loan currency for the selected customer.", """
        SELECT TRUNC(p.paid_date, 'MM') AS month_start, l.currency,
               SUM(p.amount_paid) AS amount_paid
        FROM cltb_amount_paid_fcubs p
        JOIN (SELECT account_number, MAX(currency) AS currency
              FROM cltb_account_master_fcubs GROUP BY account_number
              HAVING COUNT(DISTINCT customer_id) = 1 AND MIN(customer_id) = :cust_no
                 AND COUNT(DISTINCT currency) = 1) l
          ON l.account_number = p.account_number
        WHERE p.paid_date >= :start_date AND p.paid_date < :exec_date + 1
        GROUP BY TRUNC(p.paid_date, 'MM'), l.currency
        ORDER BY month_start, l.currency
        """,
    ),
    "c360-revenue": DashboardMetric(
        "Revenue Contribution", "CUSTOMER_REVENUE", CUSTOMER_HISTORY, "customer",
        "CASA accrued and booked interest at monthly snapshots, plus mapped posted fee and commission entries in LCY.",
        f"""
        WITH interest AS (
            SELECT TRUNC(d.exec_date, 'MM') AS month_start,
                   SUM(NVL(d.accr_cr_int, 0) + NVL(d.credit_interest, 0)) AS credit_interest,
                   SUM(NVL(d.accr_dr_int, 0) + NVL(d.debit_interest, 0)) AS debit_interest
            FROM tvmas_cas_details d
            WHERE d.cif_no = :cust_no AND d.exec_date BETWEEN :start_date AND :exec_date
              AND (d.exec_date = LAST_DAY(d.exec_date) OR d.exec_date = :exec_date)
            GROUP BY TRUNC(d.exec_date, 'MM')
        ), fees AS (
            SELECT TRUNC(t.exec_date, 'MM') AS month_start,
                   SUM(CASE t.drcr_ind WHEN 'C' THEN t.lcy_amount WHEN 'D' THEN -t.lcy_amount END) AS fees_lcy
            FROM ftmas_atn_revenue_details_fcubs t
            WHERE t.related_customer = :cust_no AND t.exec_date >= :start_date AND t.exec_date < :exec_date + 1
              AND EXISTS (SELECT 1 FROM ({PL_MAP}) m
                          WHERE m.gl_code = t.ac_no AND m.category = 'NON FUNDED INCOME')
            GROUP BY TRUNC(t.exec_date, 'MM')
        )
        SELECT COALESCE(i.month_start, f.month_start) AS month_start,
               i.credit_interest AS credit_interest_snapshot_lcy, i.debit_interest AS debit_interest_snapshot_lcy,
               f.fees_lcy
        FROM interest i FULL OUTER JOIN fees f ON f.month_start = i.month_start
        ORDER BY month_start
        """,
    ),
    "ceo-yoy-pnl": DashboardMetric(
        "Year-over-year Profit and Loss", "CEO_YOY_PNL", ("exec_date", "prior_date"), "bank",
        "Comparable dated GL closing balances by mapped P&L category, in LCY.", f"""
        SELECT g.exec_date, p.category,
               SUM(NVL(g.close_cr_lcy, 0) - NVL(g.close_dr_lcy, 0)) AS amount_lcy
        FROM tvmas_gl_det g JOIN ({PL_MAP}) p ON p.gl_code = g.gl_code
        WHERE g.leaf = 'Y' AND g.exec_date IN (:exec_date, :prior_date)
        GROUP BY g.exec_date, p.category
        ORDER BY g.exec_date, p.category
        """,
    ),
    "ceo-cost-income": DashboardMetric(
        "Cost to Income Ratio", "CEO_COST_TO_INCOME", DATE_ONLY, "bank",
        "Mapped debit-net expenses divided by mapped credit-net income per branch. Zero denominators are blank.", f"""
        SELECT branch_code, branch_name, cost_lcy, income_lcy,
               ROUND(100 * cost_lcy / NULLIF(income_lcy, 0), 2) AS cost_to_income_pct
        FROM (
            SELECT g.branch_code, b.branch_name,
                   SUM(CASE WHEN p.direction = 'EXPENSE' THEN NVL(g.close_dr_lcy,0)-NVL(g.close_cr_lcy,0) ELSE 0 END) AS cost_lcy,
                   SUM(CASE WHEN p.direction = 'INCOME' THEN NVL(g.close_cr_lcy,0)-NVL(g.close_dr_lcy,0) ELSE 0 END) AS income_lcy
            FROM tvmas_gl_det g JOIN ({PL_MAP}) p ON p.gl_code = g.gl_code
            LEFT JOIN ({BRANCHES}) b ON b.branch_code = g.branch_code
            WHERE g.leaf = 'Y' AND g.exec_date = :exec_date
            GROUP BY g.branch_code, b.branch_name
        )
        ORDER BY cost_to_income_pct DESC NULLS LAST, branch_code
        """, 250,
    ),
    "ceo-top-branches": DashboardMetric(
        "Top 5 Branches by Fees and Commission", "CEO_TOP_FEE_BRANCHES", DATE_ONLY, "bank",
        "Five branches with the highest fees and commission balance in VW_GL_BAL.", _fee_ranking("DESC"), 5,
    ),
    "ceo-bottom-branches": DashboardMetric(
        "Bottom 5 Branches by Fees and Commission", "CEO_BOTTOM_FEE_BRANCHES", DATE_ONLY, "bank",
        "Five branches with the lowest fees and commission balance in VW_GL_BAL.", _fee_ranking("ASC"), 5,
    ),
    "ceo-npl-segment": DashboardMetric(
        "NPL Ratios by Segment", "CEO_NPL_BY_SEGMENT", DATE_ONLY, "bank",
        "Disbursed amounts on loans over 90 days overdue divided by all disbursed amounts, separately by segment and currency.",
        f"""
        SELECT NVL(c.business_segment, 'Unclassified') AS business_segment, l.ccy_code AS currency, {NPL_COLUMNS}
        FROM tvmas_cl_details l LEFT JOIN ({CIF_SEGMENTS}) c ON c.cust_no = l.cif_id
        WHERE l.exec_date = :exec_date
        GROUP BY NVL(c.business_segment, 'Unclassified'), l.ccy_code
        ORDER BY business_segment, currency
        """,
    ),
    "ceo-large-exposure": DashboardMetric(
        "Large Loan Exposures", "CEO_LARGE_LOAN_EXPOSURES", DATE_ONLY, "bank",
        "Five largest CIB borrower exposures per currency, with masked customer identifiers.", f"""
        SELECT borrower_ref, currency, outstanding_amount, exposure_rank
        FROM (
            SELECT CASE WHEN LENGTH(l.cif_id) > 4 THEN SUBSTR(l.cif_id,LENGTH(l.cif_id)-3,4)
                           ELSE 'MASKED' END AS borrower_ref, l.ccy_code AS currency,
                   SUM(l.total_outstanding) AS outstanding_amount,
                   ROW_NUMBER() OVER (PARTITION BY l.ccy_code ORDER BY SUM(l.total_outstanding) DESC, l.cif_id) AS exposure_rank
            FROM tvmas_cl_details l
            JOIN ({CIF_SEGMENTS}) c ON c.cust_no=l.cif_id AND c.business_segment='CIB'
            WHERE l.exec_date=:exec_date AND l.cif_id IS NOT NULL
            GROUP BY l.cif_id, l.ccy_code
            HAVING SUM(l.total_outstanding) > 0
        )
        WHERE exposure_rank <= 5
        ORDER BY currency, exposure_rank
        """, 25,
    ),
    "cfo-mtd-pnl": DashboardMetric(
        "MTD Profit and Loss Movement", "CFO_MTD_PNL", DATE_ONLY, "bank",
        "Mapped GL period movements per reporting day with the difference from the preceding date.", f"""
        SELECT exec_date, category, movement_lcy,
               movement_lcy - LAG(movement_lcy) OVER (PARTITION BY category ORDER BY exec_date) AS daily_change_lcy
        FROM (
            SELECT g.exec_date, p.category, SUM(NVL(g.cr_mov_lcy,0)-NVL(g.dr_mov_lcy,0)) AS movement_lcy
            FROM tvmas_gl_det g JOIN ({PL_MAP}) p ON p.gl_code = g.gl_code
            WHERE g.leaf='Y' AND g.exec_date BETWEEN TRUNC(:exec_date, 'MM') AND :exec_date
            GROUP BY g.exec_date, p.category
        )
        ORDER BY exec_date, category
        """, 200,
    ),
    "cfo-income-mix": DashboardMetric(
        "Revenue and Fee Composition", "CFO_INCOME_COMPOSITION", DATE_ONLY, "bank",
        "Income from GL report captions, including interest, investment and non-funded income.", f"""
        SELECT p.category, SUM(NVL(g.close_cr_lcy,0)-NVL(g.close_dr_lcy,0)) AS amount_lcy
        FROM tvmas_gl_det g JOIN ({PL_MAP}) p ON p.gl_code = g.gl_code
        WHERE g.leaf='Y' AND g.exec_date=:exec_date AND p.direction='INCOME'
        GROUP BY p.category
        ORDER BY amount_lcy DESC NULLS LAST, p.category
        """,
    ),
    "cfo-branch-profit": DashboardMetric(
        "Branch Profitability", "CFO_BRANCH_PROFIT", DATE_ONLY, "bank",
        "Mapped branch GL income, expense and net result from MWK-denominated leaf accounts.", f"""
        SELECT g.branch_code, b.branch_name,
               SUM(CASE WHEN p.direction='INCOME' THEN NVL(g.close_cr_lcy,0)-NVL(g.close_dr_lcy,0) ELSE 0 END) AS income_lcy,
               SUM(CASE WHEN p.direction='EXPENSE' THEN NVL(g.close_dr_lcy,0)-NVL(g.close_cr_lcy,0) ELSE 0 END) AS expense_lcy,
               SUM(NVL(g.close_cr_lcy,0)-NVL(g.close_dr_lcy,0)) AS net_result_lcy
        FROM tvmas_gl_det g JOIN ({PL_MAP}) p ON p.gl_code=g.gl_code
        LEFT JOIN ({BRANCHES}) b ON b.branch_code=g.branch_code
        WHERE g.leaf='Y' AND g.exec_date=:exec_date AND g.currency_code='MWK'
        GROUP BY g.branch_code,b.branch_name
        ORDER BY net_result_lcy DESC NULLS LAST,g.branch_code
        """, 250,
    ),
    "cfo-gl-summary": DashboardMetric(
        "GL Category KPI Summary", "CFO_GL_SUMMARY", DATE_ONLY, "bank",
        "GL reporting-category balances and dated net interest margin from published NIM report inputs.", f"""
        SELECT p.category AS metric, 'LCY' AS unit,
               SUM(NVL(g.close_cr_lcy,0)-NVL(g.close_dr_lcy,0)) AS metric_value
        FROM tvmas_gl_det g JOIN ({PL_MAP}) p ON p.gl_code=g.gl_code
        WHERE g.leaf='Y' AND g.exec_date=:exec_date GROUP BY p.category
        UNION ALL
        SELECT 'NET INTEREST MARGIN', '%',
               ROUND(100 * (SUM(interest_income)-SUM(interest_expense))
                      / NULLIF(SUM(average_earning_assets),0),2)
        FROM nim_report
        WHERE report_date = :exec_date
        HAVING COUNT(*) > 0
        ORDER BY metric
        """,
    ),
    "rm-account-stats": DashboardMetric(
        "RM Account Statistics", "RM_ACCOUNT_STATUS", RM_SNAPSHOT, "relationship-manager",
        "Account counts by status for the selected relationship manager.", f"""
        SELECT {CAS_STATUS} AS account_status, COUNT(DISTINCT a.cif_acc_num) AS account_count
        FROM tvmas_cas_details a JOIN ({RM_CUSTOMERS}) r ON r.cust_no=a.cif_no
        WHERE a.exec_date=:exec_date
        GROUP BY {CAS_STATUS}
        ORDER BY account_status
        """,
    ),
    "rm-deposit-trend": DashboardMetric(
        "RM Deposit Historical Trend", "RM_DEPOSIT_HISTORY", RM_HISTORY, "relationship-manager",
        "Monthly closing CASA and time-deposit balances for the selected relationship manager.", f"""
        SELECT a.exec_date, SUM(a.lcy_bal) AS deposit_balance_lcy
        FROM tvmas_cas_count_det a JOIN ({RM_CUSTOMERS}) r ON r.cust_no=a.cif_no
        WHERE a.exec_date BETWEEN :start_date AND :exec_date
          AND (a.exec_date=LAST_DAY(a.exec_date) OR a.exec_date=:exec_date)
          AND TRIM(a.ac_type) IN ('Demand Account','Savings Account','TD Account','Time Deposit')
        GROUP BY a.exec_date ORDER BY a.exec_date
        """,
    ),
    "rm-loan-trend": DashboardMetric(
        "RM HNI Loan Portfolio Trend", "RM_HNI_LOAN_HISTORY", RM_HISTORY, "relationship-manager",
        "Monthly HNI outstanding principal for the selected relationship manager, by currency.", f"""
        SELECT l.exec_date, l.ccy_code AS currency, SUM(l.lon_pro_out) AS principal_outstanding
        FROM tvmas_cl_details l JOIN ({RM_CUSTOMERS}) r ON r.cust_no=l.cif_id
        JOIN ({CIF_SEGMENTS}) c ON c.cust_no=l.cif_id AND c.business_segment='HNI'
        WHERE l.exec_date BETWEEN :start_date AND :exec_date
          AND (l.exec_date=LAST_DAY(l.exec_date) OR l.exec_date=:exec_date)
        GROUP BY l.exec_date,l.ccy_code ORDER BY l.exec_date,l.ccy_code
        """,
    ),
    "rm-loan-repayment": DashboardMetric(
        "RM Loan Repayment Trend", "RM_LOAN_REPAYMENT", RM_HISTORY, "relationship-manager",
        "CL credit activity in LCY for the selected relationship manager.", f"""
        SELECT TRUNC(t.exec_date, 'MM') AS month_start, SUM(t.lcy_amount) AS repayments_lcy
        FROM ftmas_atn_balance_fcubs t JOIN ({RM_CUSTOMERS}) r ON r.cust_no=t.related_customer
        WHERE t.exec_date >= :start_date AND t.exec_date < :exec_date + 1
          AND t.module='CL' AND t.drcr_ind='C'
        GROUP BY TRUNC(t.exec_date,'MM') ORDER BY month_start
        """,
    ),
    "rm-best-by-branch": DashboardMetric(
        "Top RM by Branch · Deposit Balance", "RM_BEST_BY_BRANCH", DATE_ONLY, "bank",
        "Highest deposit balance (LCY) per deposit-account branch at the reporting date; includes tied leaders. Uses unique recorded customer RM assignments, excludes the pooled Retail bucket, blank managers, missing branch codes and missing balances. This is a deposit leaderboard, not an overall staff rating.",
        f"""
        WITH rm_map AS (
            SELECT cust_no, MIN(TRIM(relationship_mngr)) AS rm_name
            FROM dtmas_cif_details_fcubs
            GROUP BY cust_no
            HAVING COUNT(DISTINCT TRIM(relationship_mngr)) = 1
        ), deposits AS (
            SELECT a.acc_branch_code AS branch_code, r.rm_name,
                   COUNT(DISTINCT a.cif_no) AS deposit_customers,
                   SUM(a.lcy_bal) AS deposit_balance_lcy
            FROM tvmas_cas_count_det a JOIN rm_map r ON r.cust_no = a.cif_no
            WHERE a.exec_date = :exec_date
              AND TRIM(a.ac_type) IN ('Demand Account','Savings Account','TD Account','Time Deposit')
              AND r.rm_name IS NOT NULL AND UPPER(r.rm_name) <> 'RETAIL'
              AND TRIM(a.acc_branch_code) IS NOT NULL AND a.lcy_bal IS NOT NULL
            GROUP BY a.acc_branch_code, r.rm_name
        ), ranked AS (
            SELECT d.*, DENSE_RANK() OVER (
                PARTITION BY branch_code ORDER BY deposit_balance_lcy DESC
            ) AS branch_rank
            FROM deposits d
        )
        SELECT r.branch_code, b.branch_name, r.rm_name,
               r.deposit_customers, r.deposit_balance_lcy, r.branch_rank
        FROM ranked r LEFT JOIN ({BRANCHES}) b ON b.branch_code = r.branch_code
        WHERE r.branch_rank = 1
        ORDER BY r.branch_code, r.rm_name
        """, 1000,
    ),
    "rm-all-performance": DashboardMetric(
        "Relationship Manager Performance", "RM_ALL_PERFORMANCE", DATE_ONLY, "bank",
        "Bank-wide performance summary across all uniquely assigned relationship managers: customers, deposit balances (LCY), loan accounts, MWK loan outstanding, and >90 DPD loans. Note: 'Retail' is the pooled retail bucket rather than an individual manager.",
        """
        WITH rm_map AS (
            SELECT cust_no, MIN(relationship_mngr) AS rm_name
            FROM dtmas_cif_details_fcubs
            WHERE relationship_mngr IS NOT NULL
            GROUP BY cust_no
            HAVING COUNT(DISTINCT relationship_mngr) = 1
        ),
        deps AS (
            SELECT r.rm_name, COUNT(DISTINCT a.cif_no) AS deposit_customers, SUM(a.lcy_bal) AS deposit_balance_lcy
            FROM tvmas_cas_count_det a JOIN rm_map r ON r.cust_no = a.cif_no
            WHERE a.exec_date = :exec_date
              AND TRIM(a.ac_type) IN ('Demand Account','Savings Account','TD Account','Time Deposit')
            GROUP BY r.rm_name
        ),
        loans AS (
            SELECT r.rm_name, COUNT(DISTINCT l.lon_acc_no) AS loan_accounts,
                   SUM(CASE WHEN l.ccy_code = 'MWK' THEN l.total_outstanding ELSE 0 END) AS mwk_loan_outstanding,
                   COUNT(DISTINCT CASE WHEN l.od_days > 90 THEN l.lon_acc_no END) AS npl_loans
            FROM tvmas_cl_details l JOIN rm_map r ON r.cust_no = l.cif_id
            WHERE l.exec_date = :exec_date
            GROUP BY r.rm_name
        )
        SELECT COALESCE(d.rm_name, l.rm_name) AS rm_name,
               NVL(d.deposit_customers, 0) AS customers,
               ROUND(NVL(d.deposit_balance_lcy, 0), 2) AS deposit_balance_lcy,
               NVL(l.loan_accounts, 0) AS loan_accounts,
               ROUND(NVL(l.mwk_loan_outstanding, 0), 2) AS mwk_loan_outstanding,
               NVL(l.npl_loans, 0) AS npl_loans
        FROM deps d FULL OUTER JOIN loans l ON l.rm_name = d.rm_name
        ORDER BY deposit_balance_lcy DESC NULLS LAST, rm_name
        """, 250,
    ),
    "hob-revenue-kpis": DashboardMetric(
        "Total Revenue and Net Interest", "HOB_NET_INTEREST", DATE_ONLY, "bank",
        "CASA booked and accrued interest components by segment. Net interest follows the Head of Business source formula.", f"""
        SELECT NVL(m.business_segment,'Unclassified') AS business_segment,
               SUM(NVL(a.accr_cr_int,0)+NVL(a.credit_interest,0)) AS credit_interest,
               SUM(NVL(a.debit_interest,0)+NVL(a.accr_dr_int,0)) AS debit_interest,
               SUM(NVL(a.accr_cr_int,0)+NVL(a.credit_interest,0)-NVL(a.debit_interest,0)-NVL(a.accr_dr_int,0)) AS net_interest
        FROM tvmas_cas_details a LEFT JOIN ({CIF_SEGMENTS}) m ON m.cust_no=a.cif_no
        WHERE a.exec_date=:exec_date
        GROUP BY NVL(m.business_segment,'Unclassified') ORDER BY business_segment
        """,
    ),
    "hob-deposit-trend": DashboardMetric(
        "HNI Deposit Trend", "HOB_HNI_DEPOSIT_TREND", ("exec_date", "prior_date", "prior_two_date"), "bank",
        "HNI CASA deposit balances on the reporting date and the corresponding dates in the preceding two years.", f"""
        SELECT a.exec_date, SUM(a.acc_current_bal_lcy) AS hni_balance_lcy
        FROM tvmas_cas_details a JOIN ({CIF_SEGMENTS}) c ON c.cust_no=a.cif_no
        WHERE c.business_segment='HNI' AND a.exec_date IN (:exec_date,:prior_date,:prior_two_date)
        GROUP BY a.exec_date ORDER BY a.exec_date
        """,
    ),
    "hob-active-loans": DashboardMetric(
        "Active Loan Repayments", "HOB_ACTIVE_LOAN_REPAYMENTS", HISTORY, "bank",
        "Actual payments during the reporting window for loans active on the selected date, by loan currency.", """
        SELECT TRUNC(p.paid_date,'MM') AS month_start, l.ccy_code AS currency, SUM(p.amount_paid) AS amount_paid
        FROM cltb_amount_paid_fcubs p
        JOIN (SELECT lon_acc_no, MAX(ccy_code) AS ccy_code FROM tvmas_cl_details
              WHERE exec_date=:exec_date AND lon_status='A'
              GROUP BY lon_acc_no) l ON l.lon_acc_no=p.account_number
        WHERE p.paid_date >= :start_date AND p.paid_date < :exec_date + 1
        GROUP BY TRUNC(p.paid_date,'MM'),l.ccy_code ORDER BY month_start,l.ccy_code
        """,
    ),
    "mkt-customer-growth": DashboardMetric(
        "Retail Customer Growth", "MARKETING_RETAIL_GROWTH", ("year_start", "exec_date"), "bank",
        "Distinct retail CIFs created in each month of the reporting year.", """
        SELECT TRUNC(cif_creation_date,'MM') AS month_start, COUNT(DISTINCT cust_no) AS new_customers
        FROM dtmas_cif_details_fcubs
        WHERE business_segment='Retail' AND cif_creation_date>=:year_start AND cif_creation_date<:exec_date+1
        GROUP BY TRUNC(cif_creation_date,'MM') ORDER BY month_start
        """,
    ),
    "mkt-deposit-mix": DashboardMetric(
        "Retail Deposit Mix", "MARKETING_RETAIL_DEPOSIT_MIX", DATE_ONLY, "bank",
        "Current, savings and term deposit balances and percentage shares for retail CIFs.", f"""
        SELECT product, balance_lcy, ROUND(100*balance_lcy/NULLIF(SUM(balance_lcy) OVER (),0),2) AS share_pct
        FROM (
            SELECT product,SUM(balance) AS balance_lcy
            FROM ({RETAIL_BALANCES.replace(':start_date', ':exec_date')})
            GROUP BY product
        )
        ORDER BY balance_lcy DESC NULLS LAST, product
        """,
    ),
    "mkt-retail-status": DashboardMetric(
        "Active and Dormant Retail Accounts", "MARKETING_RETAIL_STATUS", DATE_ONLY, "bank",
        "Open retail CASA accounts split by active, dormant, frozen and inactive status.", f"""
        SELECT {CAS_STATUS} AS account_status, COUNT(DISTINCT a.cif_acc_num) AS account_count
        FROM tvmas_cas_details a
        WHERE a.exec_date=:exec_date AND a.record_stat='O'
          AND EXISTS (SELECT 1 FROM dtmas_cif_details_fcubs c WHERE c.cust_no=a.cif_no AND c.business_segment='Retail')
        GROUP BY {CAS_STATUS}
        ORDER BY account_status
        """,
    ),
    "mkt-deposit-growth": DashboardMetric(
        "Retail Deposit Growth Trend", "MARKETING_RETAIL_DEPOSIT_TREND", HISTORY, "bank",
        "Retail deposits at month-end or the current as-of date, with balance change between snapshots.", f"""
        SELECT exec_date, balance_lcy,
               balance_lcy - LAG(balance_lcy) OVER (ORDER BY exec_date) AS change_lcy
        FROM (
            SELECT exec_date,SUM(balance) AS balance_lcy
            FROM ({RETAIL_BALANCES})
            GROUP BY exec_date
        )
        ORDER BY exec_date
        """,
    ),
    "mkt-dormant-accounts": DashboardMetric(
        "Dormant Accounts", "MARKETING_DORMANT_ACCOUNTS", DATE_ONLY, "bank",
        "Open, non-frozen dormant deposit accounts by booking branch. Account currency and local-currency balances are distinct. Account numbers are masked.",
        f"""
        SELECT CASE WHEN LENGTH(a.cif_acc_num) > 4
                    THEN SUBSTR(a.cif_acc_num,LENGTH(a.cif_acc_num)-3,4) ELSE 'MASKED' END AS account_ref,
               a.acc_branch_code AS branch_code, b.branch_name,
               a.acc_ccy AS currency, a.acc_current_bal_acy AS balance_acy,
               a.acc_current_bal_lcy AS balance_lcy, 'Dormant' AS account_status
        FROM tvmas_cas_details a
        LEFT JOIN ({BRANCHES}) b ON b.branch_code=a.acc_branch_code
        WHERE a.exec_date=:exec_date AND a.record_stat='O' AND a.acc_dormant_stat='Y'
          AND NVL(a.acc_frozen_stat,'N')<>'Y' AND a.cif_acc_num IS NOT NULL
        ORDER BY a.acc_current_bal_lcy DESC NULLS LAST, a.acc_branch_code, a.cif_acc_num
        """, 250,
    ),
    "mkt-dormant-by-branch": DashboardMetric(
        "Dormant Accounts by Branch", "MARKETING_DORMANT_BY_BRANCH", DATE_ONLY, "bank",
        "Distinct open CASA accounts marked dormant, by account branch. Frozen accounts are excluded.",
        f"""
        SELECT a.acc_branch_code AS branch_code, b.branch_name, COUNT(DISTINCT a.cif_acc_num) AS account_count
        FROM tvmas_cas_details a
        LEFT JOIN ({BRANCHES}) b ON b.branch_code=a.acc_branch_code
        WHERE a.exec_date=:exec_date AND a.record_stat='O' AND a.acc_dormant_stat='Y'
          AND NVL(a.acc_frozen_stat,'N')<>'Y'
        GROUP BY a.acc_branch_code,b.branch_name
        ORDER BY account_count DESC,a.acc_branch_code
        """, 250,
    ),
    "crd-npl-branch": DashboardMetric(
        "NPL Ratio by Branch", "CREDIT_NPL_BY_BRANCH", DATE_ONLY, "bank",
        "Loans over 90 days overdue as a share of disbursed amounts by branch and currency.", f"""
        SELECT l.branch_code, b.branch_name, l.ccy_code AS currency, {NPL_COLUMNS}
        FROM tvmas_cl_details l LEFT JOIN ({BRANCHES}) b ON b.branch_code=l.branch_code
        WHERE l.exec_date=:exec_date
        GROUP BY l.branch_code,b.branch_name,l.ccy_code
        ORDER BY npl_pct DESC NULLS LAST,l.branch_code,l.ccy_code
        """, 250,
    ),
    "crd-arrears-branch": DashboardMetric(
        "Arrears Summary by Branch", "CREDIT_BRANCH_ARREARS", DATE_ONLY, "bank",
        "Principal, interest, penalty and other arrears by branch and loan currency.", f"""
        SELECT l.branch_code,b.branch_name,l.ccy_code AS currency, SUM(l.lon_pri_arr) AS principal_arrears,
               SUM(l.lon_int_arr) AS interest_arrears, SUM(l.lon_penalty_arr) AS penalty_arrears,
               SUM(l.lon_others_arr) AS other_arrears,
               SUM(NVL(l.lon_pri_arr,0)+NVL(l.lon_int_arr,0)+NVL(l.lon_penalty_arr,0)+NVL(l.lon_others_arr,0)) AS total_arrears
        FROM tvmas_cl_details l LEFT JOIN ({BRANCHES}) b ON b.branch_code=l.branch_code
        WHERE l.exec_date=:exec_date
        GROUP BY l.branch_code,b.branch_name,l.ccy_code
        ORDER BY total_arrears DESC NULLS LAST,l.branch_code,l.ccy_code
        """, 250,
    ),
    "crd-loans-branch": DashboardMetric(
        "Loans Financed by Branch", "CREDIT_BRANCH_FINANCED", ("year_start","exec_date"), "bank",
        "Loans booked during the reporting year through the selected snapshot date, grouped by branch and currency.", f"""
        SELECT l.branch_code,b.branch_name,l.ccy_code AS currency, COUNT(DISTINCT l.lon_acc_no) AS loans_financed,
               SUM(l.lon_financed_amt) AS financed_amount
        FROM tvmas_cl_details l LEFT JOIN ({BRANCHES}) b ON b.branch_code=l.branch_code
        WHERE l.exec_date=:exec_date AND l.booked_date>=:year_start AND l.booked_date<:exec_date+1
        GROUP BY l.branch_code,b.branch_name,l.ccy_code
        ORDER BY loans_financed DESC,l.branch_code,l.ccy_code
        """, 250,
    ),
    "agb-top-inflow": DashboardMetric(
        "Top 10 Deposit Inflow Branches", "AGENCY_TOP_INFLOW_BRANCHES", ("exec_date", "month_start"), "bank",
        "LCY credits on customer accounts, ranked by transaction branch. Defaults to month to date and covers branches rather than individual agents.",
        f"""
        SELECT t.txn_branch AS branch_code,b.branch_name,SUM(t.lcy_amount) AS credit_inflow_lcy,
               COUNT(DISTINCT t.trn_ref_no) AS transactions
        FROM ftmas_atn_balance_fcubs t LEFT JOIN ({BRANCHES}) b ON b.branch_code=t.txn_branch
        WHERE t.exec_date>=:month_start AND t.exec_date<:exec_date+1
          AND t.cust_gl='A' AND t.drcr_ind='C' AND t.txn_branch IS NOT NULL
        GROUP BY t.txn_branch,b.branch_name
        ORDER BY credit_inflow_lcy DESC NULLS LAST,t.txn_branch
        FETCH FIRST 250 ROWS ONLY
        """, 250,
    ),
    "agb-branch-deposits": DashboardMetric(
        "Branch Deposit Ranking", "AGENCY_BRANCH_DEPOSIT_RANK", DATE_ONLY, "bank",
        "Deposit balances by branch from CASA and term-deposit snapshots, ranked by local-currency balance.", f"""
        SELECT a.acc_branch_code AS branch_code,b.branch_name,SUM(a.lcy_bal) AS deposit_balance_lcy
        FROM tvmas_cas_count_det a LEFT JOIN ({BRANCHES}) b ON b.branch_code=a.acc_branch_code
        WHERE a.exec_date=:exec_date AND TRIM(a.ac_type) IN ('Demand Account','Savings Account','TD Account','Time Deposit')
        GROUP BY a.acc_branch_code,b.branch_name
        ORDER BY deposit_balance_lcy DESC NULLS LAST,a.acc_branch_code
        FETCH FIRST 250 ROWS ONLY
        """, 250,
    ),
    "agb-inflow-by-account-currency": DashboardMetric(
        "Deposit Inflow by Branch and Account Currency", "AGENCY_INFLOW_BY_ACCOUNT_CURRENCY",
        ("exec_date", "month_start"), "bank",
        "Credit inflows grouped by transaction branch and credited account currency, measured in MWK. Defaults to month to date.",
        f"""
        SELECT t.txn_branch AS branch_code, b.branch_name, t.ac_ccy AS currency,
               SUM(t.lcy_amount) AS credit_inflow_lcy, COUNT(DISTINCT t.trn_ref_no) AS transactions
        FROM ftmas_atn_balance_fcubs t LEFT JOIN ({BRANCHES}) b ON b.branch_code=t.txn_branch
        WHERE t.exec_date>=:month_start AND t.exec_date<:exec_date+1
          AND t.cust_gl='A' AND t.drcr_ind='C' AND t.txn_branch IS NOT NULL
        GROUP BY t.txn_branch,b.branch_name,t.ac_ccy
        ORDER BY credit_inflow_lcy DESC NULLS LAST,t.txn_branch,t.ac_ccy
        """, 250,
    ),
}
