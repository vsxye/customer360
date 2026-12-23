--
-- PostgreSQL database dump
--

\restrict iCUU7DfEdKbFVTB9byDhnArqb2XVMnIsTxj83wBxgfBOSmS9Xd2U2344pAwmlBv

-- Dumped from database version 16.16 (Debian 16.16-1.pgdg13+1)
-- Dumped by pg_dump version 16.16 (Debian 16.16-1.pgdg13+1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: demo_reporting; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA demo_reporting;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: __snapshot; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.__snapshot (
    run_id text NOT NULL,
    source_snapshot_at timestamp with time zone,
    imported_at timestamp with time zone,
    manifest jsonb,
    data_schema text,
    catalog_hash text,
    synthetic boolean NOT NULL,
    CONSTRAINT __snapshot_synthetic_check CHECK (synthetic)
);


--
-- Name: cltb_account_master_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.cltb_account_master_fcubs (
    account_number text,
    branch_code text,
    customer_id text,
    product_category text,
    currency text,
    account_status text,
    auth_stat text,
    checker_dt_stamp timestamp without time zone,
    frequency numeric,
    emi_amount numeric,
    emi_freq numeric,
    emi_freq_unit text,
    applicant_income numeric
);


--
-- Name: cltb_amount_paid_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.cltb_amount_paid_fcubs (
    account_number text,
    branch_code text,
    paid_date timestamp without time zone,
    amount_paid numeric,
    exec_date timestamp without time zone
);


--
-- Name: demo_accounts; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_accounts (
    account_no text NOT NULL,
    cif text,
    branch_code text,
    currency text,
    product_type text,
    status text
);


--
-- Name: demo_branches; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_branches (
    branch_code text NOT NULL,
    branch_name text NOT NULL
);


--
-- Name: demo_customers; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_customers (
    cif text NOT NULL,
    customer_name text NOT NULL,
    branch_code text,
    rm_id text,
    segment text
);


--
-- Name: demo_expenses; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_expenses (
    cif text NOT NULL,
    rent numeric,
    insurance numeric,
    other_expenses numeric,
    currency text
);


--
-- Name: demo_income; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_income (
    cif text NOT NULL,
    amount numeric,
    currency text,
    frequency text,
    as_of_date date,
    synthetically_verified boolean
);


--
-- Name: demo_loans; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_loans (
    loan_no text NOT NULL,
    cif text,
    branch_code text,
    principal numeric,
    currency text,
    annual_rate numeric,
    tenure_months integer,
    booked_date date,
    status text
);


--
-- Name: demo_obligations; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_obligations (
    cif text NOT NULL,
    bank_monthly numeric,
    external_monthly numeric,
    currency text
);


--
-- Name: demo_payments; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_payments (
    loan_no text,
    due_date date,
    paid_date date,
    amount_paid numeric
);


--
-- Name: demo_policies; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_policies (
    policy_id text NOT NULL,
    mode text,
    warning_foir numeric,
    maximum_foir numeric,
    automatic_approval boolean,
    CONSTRAINT demo_policies_automatic_approval_check CHECK ((automatic_approval = false))
);


--
-- Name: demo_rms; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_rms (
    rm_id text NOT NULL,
    rm_name text NOT NULL
);


--
-- Name: demo_scenarios; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_scenarios (
    cif text NOT NULL,
    scenario text,
    expected_affordability_status text,
    monthly_income numeric,
    monthly_obligations numeric,
    principal numeric,
    annual_rate numeric,
    tenure_months integer
);


--
-- Name: demo_schedules; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_schedules (
    loan_no text NOT NULL,
    due_date date NOT NULL,
    amount_due numeric,
    status text
);


--
-- Name: demo_scores; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.demo_scores (
    cif text NOT NULL,
    score integer,
    provider text,
    scale_min integer,
    scale_max integer,
    assessment_date date
);


--
-- Name: dtmas_brn_details_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.dtmas_brn_details_fcubs (
    branch_code text,
    branch_name text,
    record_stat text,
    mod_no numeric
);


--
-- Name: dtmas_cif_details; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.dtmas_cif_details (
    cust_no text,
    cust_type text,
    cust_name text,
    cif_branch text,
    record_stat text,
    credit_rating text,
    risk_profile text,
    kyc_details text,
    per_dt_of_birth timestamp without time zone,
    per_sex text,
    per_national_id text,
    per_passport_no text,
    per_e_mail text,
    per_mobile_number text,
    rm_id text,
    ppt_exp_date timestamp without time zone,
    mod_no numeric,
    hometelephone text,
    salary numeric,
    other_income numeric,
    checker_dt_stamp timestamp without time zone,
    business_segment text,
    relationship_mngr text
);


--
-- Name: dtmas_cif_details_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.dtmas_cif_details_fcubs (
    cust_no text,
    cust_type text,
    cust_name text,
    cif_branch text,
    record_stat text,
    credit_rating text,
    risk_profile text,
    kyc_details text,
    per_dt_of_birth timestamp without time zone,
    per_sex text,
    per_national_id text,
    per_passport_no text,
    per_e_mail text,
    per_mobile_number text,
    rm_id text,
    ppt_exp_date timestamp without time zone,
    mod_no numeric,
    hometelephone text,
    salary numeric,
    other_income numeric,
    checker_dt_stamp timestamp without time zone,
    business_segment text,
    relationship_mngr text,
    cif_creation_date timestamp without time zone
);


--
-- Name: dtmas_cif_details_fcubs_nbs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.dtmas_cif_details_fcubs_nbs (
    cust_no text,
    cust_type text,
    cust_name text,
    cif_branch text,
    record_stat text,
    credit_rating text,
    risk_profile text,
    kyc_details text,
    per_dt_of_birth timestamp without time zone,
    per_sex text,
    per_national_id text,
    per_passport_no text,
    per_e_mail text,
    per_mobile_number text,
    rm_id text,
    ppt_exp_date timestamp without time zone,
    mod_no numeric,
    hometelephone text,
    salary numeric,
    other_income numeric,
    checker_dt_stamp timestamp without time zone,
    rent numeric,
    insurance numeric,
    loan_payment numeric,
    other_expenses numeric,
    rm_name text,
    risk_rating text,
    relationship_mngr text,
    business_segment text
);


--
-- Name: dtmas_elcm_facility_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.dtmas_elcm_facility_fcubs (
    liab_no text,
    cif_id text
);


--
-- Name: dtmas_time_series; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.dtmas_time_series (
    calendar_date timestamp without time zone,
    cal_month numeric,
    cal_year numeric
);


--
-- Name: ftmas_atn_balance_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.ftmas_atn_balance_fcubs (
    exec_date timestamp without time zone,
    module text,
    txn_branch text,
    ac_no text,
    ac_ccy text,
    trn_ref_no text,
    related_customer text,
    drcr_ind text,
    category text,
    product text,
    lcy_amount numeric,
    cust_gl text
);


--
-- Name: ftmas_atn_revenue_details_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.ftmas_atn_revenue_details_fcubs (
    exec_date timestamp without time zone,
    trn_ref_no text,
    ac_no text,
    ac_ccy text,
    category text,
    drcr_ind text,
    lcy_amount numeric,
    trn_dt timestamp without time zone,
    related_customer text,
    auth_stat text,
    module text,
    cust_gl text
);


--
-- Name: ftmas_elcm_facility_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.ftmas_elcm_facility_fcubs (
    exec_date timestamp without time zone,
    liab_no text,
    limit_amt numeric,
    limit_utilisation numeric
);


--
-- Name: ftmas_ft_fund_transfer_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.ftmas_ft_fund_transfer_fcubs (
    exec_date timestamp without time zone,
    txn_ref_no numeric,
    txn_branch text,
    network_code text,
    customer_no text,
    transfer_ccy text,
    transfer_amt numeric
);


--
-- Name: nim_report; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.nim_report (
    report_date timestamp without time zone,
    branch_code text,
    interest_income numeric,
    interest_expense numeric,
    average_earning_assets numeric
);


--
-- Name: siastm_rep_maint_detail; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.siastm_rep_maint_detail (
    rep_id text,
    gl_code text,
    caption_2 text,
    caption_3 text,
    record_stat text
);


--
-- Name: sttm_cust_professional_fcubs; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.sttm_cust_professional_fcubs (
    customer_no text,
    salary numeric,
    other_income numeric,
    rent numeric,
    insurance numeric,
    loan_payment numeric,
    other_expenses numeric,
    ccy_pers_incexp text
);


--
-- Name: tvmas_account_products; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_account_products (
    account_no text,
    cust_no text,
    product text,
    module text,
    product_category text,
    branch_code text,
    currency text,
    open_date timestamp without time zone,
    account_status text
);


--
-- Name: tvmas_account_products_loans; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_account_products_loans (
    account_no text,
    cust_no text,
    product text,
    module text,
    product_category text,
    branch_code text,
    currency text,
    open_date timestamp without time zone,
    account_status text
);


--
-- Name: tvmas_cas_count_det; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_cas_count_det (
    ac_type text,
    cif_acc_num text,
    cif_no text,
    acc_branch_code text,
    lcy_bal numeric,
    exec_date timestamp without time zone
);


--
-- Name: tvmas_cas_details; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_cas_details (
    cif_acc_num text,
    acc_branch_code text,
    cif_no text,
    acc_ccy text,
    acc_type text,
    acc_frozen_stat text,
    mod_no text,
    record_stat text,
    acc_dormant_stat text,
    exec_date timestamp without time zone,
    acc_current_bal_acy numeric,
    acc_current_bal_lcy numeric,
    debit_interest numeric,
    credit_interest numeric,
    checker_dt_stamp timestamp without time zone,
    accr_cr_int numeric,
    accr_dr_int numeric,
    trn_dt timestamp without time zone
);


--
-- Name: tvmas_cl_details; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_cl_details (
    lon_acc_no text,
    ccy_code text,
    cif_id text,
    lon_status text,
    branch_code text,
    booked_date timestamp without time zone,
    unit text,
    frequency numeric,
    exec_date timestamp without time zone,
    emi_amt numeric,
    lon_dis_amt numeric,
    lon_pri_arr numeric,
    lon_int_arr numeric,
    lon_penalty_arr numeric,
    lon_others_arr numeric,
    lon_financed_amt numeric,
    lon_pro_out numeric,
    od_days numeric,
    no_of_missed_schdl numeric,
    total_outstanding numeric,
    total_arr numeric,
    principal_outstanding numeric,
    principal_arr numeric,
    interest_outstanding numeric,
    interest_arr numeric
);


--
-- Name: tvmas_gl_det; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_gl_det (
    exec_date timestamp without time zone,
    branch_code text,
    gl_code text,
    currency_code text,
    dr_mov_lcy numeric,
    cr_mov_lcy numeric,
    close_cr_lcy numeric,
    close_dr_lcy numeric,
    leaf text,
    category text
);


--
-- Name: tvmas_ld_deposit; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_ld_deposit (
    exec_date timestamp without time zone,
    lcy_amount numeric,
    currency text,
    product text,
    module text,
    counterparty text,
    checker_dt_stamp timestamp without time zone
);


--
-- Name: tvmas_transaction_channel; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.tvmas_transaction_channel (
    trn_ref_no text,
    cust_no text,
    debit_ac_no text,
    transfer_ccy text,
    transfer_amt numeric,
    trn_dt timestamp without time zone,
    access_channel text
);


--
-- Name: vw_gl_bal; Type: TABLE; Schema: demo_reporting; Owner: -
--

CREATE TABLE demo_reporting.vw_gl_bal (
    gl_code text,
    exec_date timestamp without time zone,
    branch_code text,
    close_cr_lcy numeric,
    close_dr_lcy numeric,
    cr_mov_lcy numeric,
    dr_mov_lcy numeric,
    balance numeric,
    category text
);


--
-- Data for Name: __snapshot; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.__snapshot (run_id, source_snapshot_at, imported_at, manifest, data_schema, catalog_hash, synthetic) FROM stdin;
SYNTHETIC-DEMO-V1	2025-12-31 00:00:00+00	2026-12-23 12:35:53.608762+00	{"VW_GL_BAL": {"rows": 126, "columns": ["gl_code", "exec_date", "branch_code", "close_cr_lcy", "close_dr_lcy", "cr_mov_lcy", "dr_mov_lcy", "balance", "category"]}, "NIM_REPORT": {"rows": 1, "columns": ["report_date", "branch_code", "interest_income", "interest_expense", "average_earning_assets"]}, "TVMAS_GL_DET": {"rows": 126, "columns": ["exec_date", "branch_code", "gl_code", "currency_code", "dr_mov_lcy", "cr_mov_lcy", "close_cr_lcy", "close_dr_lcy", "leaf", "category"]}, "TVMAS_CL_DETAILS": {"rows": 60, "columns": ["lon_acc_no", "ccy_code", "cif_id", "lon_status", "branch_code", "booked_date", "unit", "frequency", "exec_date", "emi_amt", "lon_dis_amt", "lon_pri_arr", "lon_int_arr", "lon_penalty_arr", "lon_others_arr", "lon_financed_amt", "lon_pro_out", "od_days", "no_of_missed_schdl", "total_outstanding", "total_arr", "principal_outstanding", "principal_arr", "interest_outstanding", "interest_arr"]}, "TVMAS_LD_DEPOSIT": {"rows": 1, "columns": ["exec_date", "lcy_amount", "currency", "product", "module", "counterparty", "checker_dt_stamp"]}, "DTMAS_CIF_DETAILS": {"rows": 5, "columns": ["cust_no", "cust_type", "cust_name", "cif_branch", "record_stat", "credit_rating", "risk_profile", "kyc_details", "per_dt_of_birth", "per_sex", "per_national_id", "per_passport_no", "per_e_mail", "per_mobile_number", "rm_id", "ppt_exp_date", "mod_no", "hometelephone", "salary", "other_income", "checker_dt_stamp", "business_segment", "relationship_mngr"]}, "DTMAS_TIME_SERIES": {"rows": 1096, "columns": ["calendar_date", "cal_month", "cal_year"]}, "TVMAS_CAS_DETAILS": {"rows": 92, "columns": ["cif_acc_num", "acc_branch_code", "cif_no", "acc_ccy", "acc_type", "acc_frozen_stat", "mod_no", "record_stat", "acc_dormant_stat", "exec_date", "acc_current_bal_acy", "acc_current_bal_lcy", "debit_interest", "credit_interest", "checker_dt_stamp", "accr_cr_int", "accr_dr_int", "trn_dt"]}, "TVMAS_CAS_COUNT_DET": {"rows": 92, "columns": ["ac_type", "cif_acc_num", "cif_no", "acc_branch_code", "lcy_bal", "exec_date"]}, "CLTB_AMOUNT_PAID_FCUBS": {"rows": 56, "columns": ["account_number", "branch_code", "paid_date", "amount_paid", "exec_date"]}, "TVMAS_ACCOUNT_PRODUCTS": {"rows": 7, "columns": ["account_no", "cust_no", "product", "module", "product_category", "branch_code", "currency", "open_date", "account_status"]}, "DTMAS_BRN_DETAILS_FCUBS": {"rows": 3, "columns": ["branch_code", "branch_name", "record_stat", "mod_no"]}, "DTMAS_CIF_DETAILS_FCUBS": {"rows": 5, "columns": ["cust_no", "cust_type", "cust_name", "cif_branch", "record_stat", "credit_rating", "risk_profile", "kyc_details", "per_dt_of_birth", "per_sex", "per_national_id", "per_passport_no", "per_e_mail", "per_mobile_number", "rm_id", "ppt_exp_date", "mod_no", "hometelephone", "salary", "other_income", "checker_dt_stamp", "business_segment", "relationship_mngr", "cif_creation_date"]}, "FTMAS_ATN_BALANCE_FCUBS": {"rows": 168, "columns": ["exec_date", "module", "txn_branch", "ac_no", "ac_ccy", "trn_ref_no", "related_customer", "drcr_ind", "category", "product", "lcy_amount", "cust_gl"]}, "SIASTM_REP_MAINT_DETAIL": {"rows": 3, "columns": ["rep_id", "gl_code", "caption_2", "caption_3", "record_stat"]}, "CLTB_ACCOUNT_MASTER_FCUBS": {"rows": 5, "columns": ["account_number", "branch_code", "customer_id", "product_category", "currency", "account_status", "auth_stat", "checker_dt_stamp", "frequency", "emi_amount", "emi_freq", "emi_freq_unit", "applicant_income"]}, "DTMAS_ELCM_FACILITY_FCUBS": {"rows": 5, "columns": ["liab_no", "cif_id"]}, "FTMAS_ELCM_FACILITY_FCUBS": {"rows": 5, "columns": ["exec_date", "liab_no", "limit_amt", "limit_utilisation"]}, "TVMAS_TRANSACTION_CHANNEL": {"rows": 84, "columns": ["trn_ref_no", "cust_no", "debit_ac_no", "transfer_ccy", "transfer_amt", "trn_dt", "access_channel"]}, "DTMAS_CIF_DETAILS_FCUBS_NBS": {"rows": 5, "columns": ["cust_no", "cust_type", "cust_name", "cif_branch", "record_stat", "credit_rating", "risk_profile", "kyc_details", "per_dt_of_birth", "per_sex", "per_national_id", "per_passport_no", "per_e_mail", "per_mobile_number", "rm_id", "ppt_exp_date", "mod_no", "hometelephone", "salary", "other_income", "checker_dt_stamp", "rent", "insurance", "loan_payment", "other_expenses", "rm_name", "risk_rating", "relationship_mngr", "business_segment"]}, "FTMAS_FT_FUND_TRANSFER_FCUBS": {"rows": 5, "columns": ["exec_date", "txn_ref_no", "txn_branch", "network_code", "customer_no", "transfer_ccy", "transfer_amt"]}, "STTM_CUST_PROFESSIONAL_FCUBS": {"rows": 4, "columns": ["customer_no", "salary", "other_income", "rent", "insurance", "loan_payment", "other_expenses", "ccy_pers_incexp"]}, "TVMAS_ACCOUNT_PRODUCTS_LOANS": {"rows": 5, "columns": ["account_no", "cust_no", "product", "module", "product_category", "branch_code", "currency", "open_date", "account_status"]}, "FTMAS_ATN_REVENUE_DETAILS_FCUBS": {"rows": 60, "columns": ["exec_date", "trn_ref_no", "ac_no", "ac_ccy", "category", "drcr_ind", "lcy_amount", "trn_dt", "related_customer", "auth_stat", "module", "cust_gl"]}}	demo_reporting	95934abe750680e0de402f44d31e73c11dd2503765e234bd30f7834bd6a77168	t
\.


--
-- Data for Name: cltb_account_master_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.cltb_account_master_fcubs (account_number, branch_code, customer_id, product_category, currency, account_status, auth_stat, checker_dt_stamp, frequency, emi_amount, emi_freq, emi_freq_unit, applicant_income) FROM stdin;
DEMO-LN-001	\N	DEMO-CIF-001	Retail	MWK	A	A	\N	\N	26333.84	1	M	600000
DEMO-LN-002	\N	DEMO-CIF-002	HNI	MWK	A	A	\N	\N	131669.18	1	M	600000
DEMO-LN-003	\N	DEMO-CIF-003	Retail	MWK	A	A	\N	\N	26333.84	1	M	\N
DEMO-LN-004	\N	DEMO-CIF-004	HNI	MWK	A	A	\N	\N	79001.51	1	M	600000
DEMO-LN-005	\N	DEMO-CIF-005	CIB	MWK	A	A	\N	\N	26333.84	1	M	600000
\.


--
-- Data for Name: cltb_amount_paid_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.cltb_amount_paid_fcubs (account_number, branch_code, paid_date, amount_paid, exec_date) FROM stdin;
DEMO-LN-001	\N	2025-01-15 00:00:00	26333.84	2025-01-15 00:00:00
DEMO-LN-001	\N	2025-02-15 00:00:00	26333.84	2025-02-15 00:00:00
DEMO-LN-001	\N	2025-03-15 00:00:00	26333.84	2025-03-15 00:00:00
DEMO-LN-001	\N	2025-04-15 00:00:00	26333.84	2025-04-15 00:00:00
DEMO-LN-001	\N	2025-05-15 00:00:00	26333.84	2025-05-15 00:00:00
DEMO-LN-001	\N	2025-06-15 00:00:00	26333.84	2025-06-15 00:00:00
DEMO-LN-001	\N	2025-07-15 00:00:00	26333.84	2025-07-15 00:00:00
DEMO-LN-001	\N	2025-08-15 00:00:00	26333.84	2025-08-15 00:00:00
DEMO-LN-001	\N	2025-09-15 00:00:00	26333.84	2025-09-15 00:00:00
DEMO-LN-001	\N	2025-10-15 00:00:00	26333.84	2025-10-15 00:00:00
DEMO-LN-001	\N	2025-11-15 00:00:00	26333.84	2025-11-15 00:00:00
DEMO-LN-001	\N	2025-12-15 00:00:00	26333.84	2025-12-15 00:00:00
DEMO-LN-002	\N	2025-01-15 00:00:00	131669.18	2025-01-15 00:00:00
DEMO-LN-002	\N	2025-02-15 00:00:00	131669.18	2025-02-15 00:00:00
DEMO-LN-002	\N	2025-03-15 00:00:00	131669.18	2025-03-15 00:00:00
DEMO-LN-002	\N	2025-04-15 00:00:00	131669.18	2025-04-15 00:00:00
DEMO-LN-002	\N	2025-05-15 00:00:00	131669.18	2025-05-15 00:00:00
DEMO-LN-002	\N	2025-06-15 00:00:00	131669.18	2025-06-15 00:00:00
DEMO-LN-002	\N	2025-07-15 00:00:00	131669.18	2025-07-15 00:00:00
DEMO-LN-002	\N	2025-08-15 00:00:00	131669.18	2025-08-15 00:00:00
DEMO-LN-002	\N	2025-09-15 00:00:00	131669.18	2025-09-15 00:00:00
DEMO-LN-002	\N	2025-10-15 00:00:00	131669.18	2025-10-15 00:00:00
DEMO-LN-002	\N	2025-11-15 00:00:00	131669.18	2025-11-15 00:00:00
DEMO-LN-002	\N	2025-12-15 00:00:00	131669.18	2025-12-15 00:00:00
DEMO-LN-003	\N	2025-01-15 00:00:00	26333.84	2025-01-15 00:00:00
DEMO-LN-003	\N	2025-02-15 00:00:00	26333.84	2025-02-15 00:00:00
DEMO-LN-003	\N	2025-03-15 00:00:00	26333.84	2025-03-15 00:00:00
DEMO-LN-003	\N	2025-04-15 00:00:00	26333.84	2025-04-15 00:00:00
DEMO-LN-003	\N	2025-05-15 00:00:00	26333.84	2025-05-15 00:00:00
DEMO-LN-003	\N	2025-06-15 00:00:00	26333.84	2025-06-15 00:00:00
DEMO-LN-003	\N	2025-07-15 00:00:00	26333.84	2025-07-15 00:00:00
DEMO-LN-003	\N	2025-08-15 00:00:00	26333.84	2025-08-15 00:00:00
DEMO-LN-003	\N	2025-09-15 00:00:00	26333.84	2025-09-15 00:00:00
DEMO-LN-003	\N	2025-10-15 00:00:00	26333.84	2025-10-15 00:00:00
DEMO-LN-003	\N	2025-11-15 00:00:00	26333.84	2025-11-15 00:00:00
DEMO-LN-003	\N	2025-12-15 00:00:00	26333.84	2025-12-15 00:00:00
DEMO-LN-004	\N	2025-01-15 00:00:00	79001.51	2025-01-15 00:00:00
DEMO-LN-004	\N	2025-02-15 00:00:00	79001.51	2025-02-15 00:00:00
DEMO-LN-004	\N	2025-03-15 00:00:00	79001.51	2025-03-15 00:00:00
DEMO-LN-004	\N	2025-04-15 00:00:00	79001.51	2025-04-15 00:00:00
DEMO-LN-004	\N	2025-05-15 00:00:00	79001.51	2025-05-15 00:00:00
DEMO-LN-004	\N	2025-06-15 00:00:00	79001.51	2025-06-15 00:00:00
DEMO-LN-004	\N	2025-07-15 00:00:00	79001.51	2025-07-15 00:00:00
DEMO-LN-004	\N	2025-08-15 00:00:00	79001.51	2025-08-15 00:00:00
DEMO-LN-004	\N	2025-09-15 00:00:00	79001.51	2025-09-15 00:00:00
DEMO-LN-004	\N	2025-10-15 00:00:00	79001.51	2025-10-15 00:00:00
DEMO-LN-004	\N	2025-11-15 00:00:00	79001.51	2025-11-15 00:00:00
DEMO-LN-004	\N	2025-12-15 00:00:00	79001.51	2025-12-15 00:00:00
DEMO-LN-005	\N	2025-01-15 00:00:00	26333.84	2025-01-15 00:00:00
DEMO-LN-005	\N	2025-02-15 00:00:00	26333.84	2025-02-15 00:00:00
DEMO-LN-005	\N	2025-03-15 00:00:00	26333.84	2025-03-15 00:00:00
DEMO-LN-005	\N	2025-04-15 00:00:00	26333.84	2025-04-15 00:00:00
DEMO-LN-005	\N	2025-05-15 00:00:00	26333.84	2025-05-15 00:00:00
DEMO-LN-005	\N	2025-06-15 00:00:00	26333.84	2025-06-15 00:00:00
DEMO-LN-005	\N	2025-07-15 00:00:00	26333.84	2025-07-15 00:00:00
DEMO-LN-005	\N	2025-08-15 00:00:00	26333.84	2025-08-15 00:00:00
\.


--
-- Data for Name: demo_accounts; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_accounts (account_no, cif, branch_code, currency, product_type, status) FROM stdin;
DEMO-AC-001-01	DEMO-CIF-001	D01	MWK	S	Active
DEMO-AC-001-02	DEMO-CIF-001	D01	USD	U	Active
DEMO-AC-001-03	DEMO-CIF-001	D01	MWK	Y	Active
DEMO-AC-002-01	DEMO-CIF-002	D01	MWK	S	Active
DEMO-AC-003-01	DEMO-CIF-003	D02	MWK	S	Active
DEMO-AC-004-01	DEMO-CIF-004	D02	MWK	S	Dormant
DEMO-AC-005-01	DEMO-CIF-005	D03	MWK	S	Frozen
\.


--
-- Data for Name: demo_branches; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_branches (branch_code, branch_name) FROM stdin;
D01	Demo Central
D02	Demo Lakeside
D03	Demo North
\.


--
-- Data for Name: demo_customers; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_customers (cif, customer_name, branch_code, rm_id, segment) FROM stdin;
DEMO-CIF-001	Synthetic Customer 1	D01	DEMO-RM-01	Retail
DEMO-CIF-002	Synthetic Customer 2	D01	DEMO-RM-02	HNI
DEMO-CIF-003	Synthetic Customer 3	D02	DEMO-RM-01	Retail
DEMO-CIF-004	Synthetic Customer 4	D02	DEMO-RM-02	HNI
DEMO-CIF-005	Synthetic Customer 5	D03	DEMO-RM-01	CIB
\.


--
-- Data for Name: demo_expenses; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_expenses (cif, rent, insurance, other_expenses, currency) FROM stdin;
DEMO-CIF-001	80000	10000	30000	MWK
DEMO-CIF-002	80000	10000	30000	MWK
DEMO-CIF-003	80000	10000	30000	MWK
DEMO-CIF-004	80000	10000	30000	MWK
DEMO-CIF-005	80000	10000	30000	MWK
\.


--
-- Data for Name: demo_income; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_income (cif, amount, currency, frequency, as_of_date, synthetically_verified) FROM stdin;
DEMO-CIF-001	600000	MWK	MONTHLY	2025-12-31	t
DEMO-CIF-002	600000	MWK	MONTHLY	2025-12-31	t
DEMO-CIF-004	600000	MWK	MONTHLY	2025-12-31	t
DEMO-CIF-005	600000	MWK	MONTHLY	2025-12-31	t
\.


--
-- Data for Name: demo_loans; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_loans (loan_no, cif, branch_code, principal, currency, annual_rate, tenure_months, booked_date, status) FROM stdin;
DEMO-LN-001	DEMO-CIF-001	D01	1000000	MWK	12	48	2025-01-01	A
DEMO-LN-002	DEMO-CIF-002	D01	5000000	MWK	12	48	2025-01-01	A
DEMO-LN-003	DEMO-CIF-003	D02	1000000	MWK	12	48	2025-01-01	A
DEMO-LN-004	DEMO-CIF-004	D02	3000000	MWK	12	48	2025-01-01	A
DEMO-LN-005	DEMO-CIF-005	D03	1000000	MWK	12	48	2025-01-01	A
\.


--
-- Data for Name: demo_obligations; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_obligations (cif, bank_monthly, external_monthly, currency) FROM stdin;
DEMO-CIF-001	26333.84	73666.16	MWK
DEMO-CIF-002	131669.18	138330.82	MWK
DEMO-CIF-003	26333.84	73666.16	MWK
DEMO-CIF-004	79001.51	120998.49	MWK
DEMO-CIF-005	26333.84	73666.16	MWK
\.


--
-- Data for Name: demo_payments; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_payments (loan_no, due_date, paid_date, amount_paid) FROM stdin;
DEMO-LN-001	2025-01-15	2025-01-15	26333.84
DEMO-LN-001	2025-02-15	2025-02-15	26333.84
DEMO-LN-001	2025-03-15	2025-03-15	26333.84
DEMO-LN-001	2025-04-15	2025-04-15	26333.84
DEMO-LN-001	2025-05-15	2025-05-15	26333.84
DEMO-LN-001	2025-06-15	2025-06-15	26333.84
DEMO-LN-001	2025-07-15	2025-07-15	26333.84
DEMO-LN-001	2025-08-15	2025-08-15	26333.84
DEMO-LN-001	2025-09-15	2025-09-15	26333.84
DEMO-LN-001	2025-10-15	2025-10-15	26333.84
DEMO-LN-001	2025-11-15	2025-11-15	26333.84
DEMO-LN-001	2025-12-15	2025-12-15	26333.84
DEMO-LN-002	2025-01-15	2025-01-15	131669.18
DEMO-LN-002	2025-02-15	2025-02-15	131669.18
DEMO-LN-002	2025-03-15	2025-03-15	131669.18
DEMO-LN-002	2025-04-15	2025-04-15	131669.18
DEMO-LN-002	2025-05-15	2025-05-15	131669.18
DEMO-LN-002	2025-06-15	2025-06-15	131669.18
DEMO-LN-002	2025-07-15	2025-07-15	131669.18
DEMO-LN-002	2025-08-15	2025-08-15	131669.18
DEMO-LN-002	2025-09-15	2025-09-15	131669.18
DEMO-LN-002	2025-10-15	2025-10-15	131669.18
DEMO-LN-002	2025-11-15	2025-11-15	131669.18
DEMO-LN-002	2025-12-15	2025-12-15	131669.18
DEMO-LN-003	2025-01-15	2025-01-15	26333.84
DEMO-LN-003	2025-02-15	2025-02-15	26333.84
DEMO-LN-003	2025-03-15	2025-03-15	26333.84
DEMO-LN-003	2025-04-15	2025-04-15	26333.84
DEMO-LN-003	2025-05-15	2025-05-15	26333.84
DEMO-LN-003	2025-06-15	2025-06-15	26333.84
DEMO-LN-003	2025-07-15	2025-07-15	26333.84
DEMO-LN-003	2025-08-15	2025-08-15	26333.84
DEMO-LN-003	2025-09-15	2025-09-15	26333.84
DEMO-LN-003	2025-10-15	2025-10-15	26333.84
DEMO-LN-003	2025-11-15	2025-11-15	26333.84
DEMO-LN-003	2025-12-15	2025-12-15	26333.84
DEMO-LN-004	2025-01-15	2025-01-15	79001.51
DEMO-LN-004	2025-02-15	2025-02-15	79001.51
DEMO-LN-004	2025-03-15	2025-03-15	79001.51
DEMO-LN-004	2025-04-15	2025-04-15	79001.51
DEMO-LN-004	2025-05-15	2025-05-15	79001.51
DEMO-LN-004	2025-06-15	2025-06-15	79001.51
DEMO-LN-004	2025-07-15	2025-07-15	79001.51
DEMO-LN-004	2025-08-15	2025-08-15	79001.51
DEMO-LN-004	2025-09-15	2025-09-15	79001.51
DEMO-LN-004	2025-10-15	2025-10-15	79001.51
DEMO-LN-004	2025-11-15	2025-11-15	79001.51
DEMO-LN-004	2025-12-15	2025-12-15	79001.51
DEMO-LN-005	2025-01-15	2025-01-15	26333.84
DEMO-LN-005	2025-02-15	2025-02-15	26333.84
DEMO-LN-005	2025-03-15	2025-03-15	26333.84
DEMO-LN-005	2025-04-15	2025-04-15	26333.84
DEMO-LN-005	2025-05-15	2025-05-15	26333.84
DEMO-LN-005	2025-06-15	2025-06-15	26333.84
DEMO-LN-005	2025-07-15	2025-07-15	26333.84
DEMO-LN-005	2025-08-15	2025-08-15	26333.84
\.


--
-- Data for Name: demo_policies; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_policies (policy_id, mode, warning_foir, maximum_foir, automatic_approval) FROM stdin;
DEMO-PERSONAL-LOAN-001	SYNTHETIC_DEMONSTRATION	40	60	f
\.


--
-- Data for Name: demo_rms; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_rms (rm_id, rm_name) FROM stdin;
DEMO-RM-01	Demo Manager One
DEMO-RM-02	Demo Manager Two
\.


--
-- Data for Name: demo_scenarios; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_scenarios (cif, scenario, expected_affordability_status, monthly_income, monthly_obligations, principal, annual_rate, tenure_months) FROM stdin;
DEMO-CIF-001	AFFORDABLE	AFFORDABILITY_CHECK_PASSED	600000	100000	1000000	12	48
DEMO-CIF-002	POLICY_BREACH	POLICY_BREACH	600000	270000	5000000	12	48
DEMO-CIF-003	MISSING_INCOME	INSUFFICIENT_DATA	\N	100000	1000000	12	48
DEMO-CIF-004	HIGH_BURDEN	REVIEW_REQUIRED	600000	200000	3000000	12	48
DEMO-CIF-005	ARREARS_REVIEW	AFFORDABILITY_CHECK_PASSED	600000	100000	1000000	12	48
\.


--
-- Data for Name: demo_schedules; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_schedules (loan_no, due_date, amount_due, status) FROM stdin;
DEMO-LN-001	2025-01-15	26333.84	PAID
DEMO-LN-001	2025-02-15	26333.84	PAID
DEMO-LN-001	2025-03-15	26333.84	PAID
DEMO-LN-001	2025-04-15	26333.84	PAID
DEMO-LN-001	2025-05-15	26333.84	PAID
DEMO-LN-001	2025-06-15	26333.84	PAID
DEMO-LN-001	2025-07-15	26333.84	PAID
DEMO-LN-001	2025-08-15	26333.84	PAID
DEMO-LN-001	2025-09-15	26333.84	PAID
DEMO-LN-001	2025-10-15	26333.84	PAID
DEMO-LN-001	2025-11-15	26333.84	PAID
DEMO-LN-001	2025-12-15	26333.84	PAID
DEMO-LN-002	2025-01-15	131669.18	PAID
DEMO-LN-002	2025-02-15	131669.18	PAID
DEMO-LN-002	2025-03-15	131669.18	PAID
DEMO-LN-002	2025-04-15	131669.18	PAID
DEMO-LN-002	2025-05-15	131669.18	PAID
DEMO-LN-002	2025-06-15	131669.18	PAID
DEMO-LN-002	2025-07-15	131669.18	PAID
DEMO-LN-002	2025-08-15	131669.18	PAID
DEMO-LN-002	2025-09-15	131669.18	PAID
DEMO-LN-002	2025-10-15	131669.18	PAID
DEMO-LN-002	2025-11-15	131669.18	PAID
DEMO-LN-002	2025-12-15	131669.18	PAID
DEMO-LN-003	2025-01-15	26333.84	PAID
DEMO-LN-003	2025-02-15	26333.84	PAID
DEMO-LN-003	2025-03-15	26333.84	PAID
DEMO-LN-003	2025-04-15	26333.84	PAID
DEMO-LN-003	2025-05-15	26333.84	PAID
DEMO-LN-003	2025-06-15	26333.84	PAID
DEMO-LN-003	2025-07-15	26333.84	PAID
DEMO-LN-003	2025-08-15	26333.84	PAID
DEMO-LN-003	2025-09-15	26333.84	PAID
DEMO-LN-003	2025-10-15	26333.84	PAID
DEMO-LN-003	2025-11-15	26333.84	PAID
DEMO-LN-003	2025-12-15	26333.84	PAID
DEMO-LN-004	2025-01-15	79001.51	PAID
DEMO-LN-004	2025-02-15	79001.51	PAID
DEMO-LN-004	2025-03-15	79001.51	PAID
DEMO-LN-004	2025-04-15	79001.51	PAID
DEMO-LN-004	2025-05-15	79001.51	PAID
DEMO-LN-004	2025-06-15	79001.51	PAID
DEMO-LN-004	2025-07-15	79001.51	PAID
DEMO-LN-004	2025-08-15	79001.51	PAID
DEMO-LN-004	2025-09-15	79001.51	PAID
DEMO-LN-004	2025-10-15	79001.51	PAID
DEMO-LN-004	2025-11-15	79001.51	PAID
DEMO-LN-004	2025-12-15	79001.51	PAID
DEMO-LN-005	2025-01-15	26333.84	PAID
DEMO-LN-005	2025-02-15	26333.84	PAID
DEMO-LN-005	2025-03-15	26333.84	PAID
DEMO-LN-005	2025-04-15	26333.84	PAID
DEMO-LN-005	2025-05-15	26333.84	PAID
DEMO-LN-005	2025-06-15	26333.84	PAID
DEMO-LN-005	2025-07-15	26333.84	PAID
DEMO-LN-005	2025-08-15	26333.84	PAID
DEMO-LN-005	2025-09-15	26333.84	OVERDUE
DEMO-LN-005	2025-10-15	26333.84	OVERDUE
DEMO-LN-005	2025-11-15	26333.84	OVERDUE
DEMO-LN-005	2025-12-15	26333.84	OVERDUE
\.


--
-- Data for Name: demo_scores; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.demo_scores (cif, score, provider, scale_min, scale_max, assessment_date) FROM stdin;
DEMO-CIF-001	680	FICTIONAL-DEMO-PROVIDER	300	850	2025-12-31
DEMO-CIF-002	650	FICTIONAL-DEMO-PROVIDER	300	850	2025-12-31
DEMO-CIF-004	590	FICTIONAL-DEMO-PROVIDER	300	850	2025-12-31
DEMO-CIF-005	560	FICTIONAL-DEMO-PROVIDER	300	850	2025-12-31
\.


--
-- Data for Name: dtmas_brn_details_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.dtmas_brn_details_fcubs (branch_code, branch_name, record_stat, mod_no) FROM stdin;
D01	Demo Central	\N	\N
D02	Demo Lakeside	\N	\N
D03	Demo North	\N	\N
\.


--
-- Data for Name: dtmas_cif_details; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.dtmas_cif_details (cust_no, cust_type, cust_name, cif_branch, record_stat, credit_rating, risk_profile, kyc_details, per_dt_of_birth, per_sex, per_national_id, per_passport_no, per_e_mail, per_mobile_number, rm_id, ppt_exp_date, mod_no, hometelephone, salary, other_income, checker_dt_stamp, business_segment, relationship_mngr) FROM stdin;
DEMO-CIF-001	I	Synthetic Customer 1	D01	O	\N	Demo Low	VERIFIED	1985-01-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	600000	0	2020-01-01 00:00:00	Retail	Demo Manager One
DEMO-CIF-002	I	Synthetic Customer 2	D01	O	\N	Demo Low	VERIFIED	1985-02-01 00:00:00	M	\N	\N	\N	\N	DEMO-RM-02	\N	1	\N	600000	0	2020-01-01 00:00:00	HNI	Demo Manager Two
DEMO-CIF-003	I	Synthetic Customer 3	D02	O	\N	Demo Low	VERIFIED	1985-03-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	\N	0	2025-01-01 00:00:00	Retail	Demo Manager One
DEMO-CIF-004	I	Synthetic Customer 4	D02	O	\N	Demo Review	VERIFIED	1985-04-01 00:00:00	M	\N	\N	\N	\N	DEMO-RM-02	\N	1	\N	600000	0	2025-01-01 00:00:00	HNI	Demo Manager Two
DEMO-CIF-005	I	Synthetic Customer 5	D03	O	\N	Demo Review	VERIFIED	1985-05-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	600000	0	2025-01-01 00:00:00	CIB	Demo Manager One
\.


--
-- Data for Name: dtmas_cif_details_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.dtmas_cif_details_fcubs (cust_no, cust_type, cust_name, cif_branch, record_stat, credit_rating, risk_profile, kyc_details, per_dt_of_birth, per_sex, per_national_id, per_passport_no, per_e_mail, per_mobile_number, rm_id, ppt_exp_date, mod_no, hometelephone, salary, other_income, checker_dt_stamp, business_segment, relationship_mngr, cif_creation_date) FROM stdin;
DEMO-CIF-001	I	Synthetic Customer 1	D01	O	\N	Demo Low	VERIFIED	1985-01-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	600000	0	2020-01-01 00:00:00	Retail	Demo Manager One	2020-01-01 00:00:00
DEMO-CIF-002	I	Synthetic Customer 2	D01	O	\N	Demo Low	VERIFIED	1985-02-01 00:00:00	M	\N	\N	\N	\N	DEMO-RM-02	\N	1	\N	600000	0	2020-01-01 00:00:00	HNI	Demo Manager Two	2020-01-01 00:00:00
DEMO-CIF-003	I	Synthetic Customer 3	D02	O	\N	Demo Low	VERIFIED	1985-03-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	\N	0	2025-01-01 00:00:00	Retail	Demo Manager One	2025-01-01 00:00:00
DEMO-CIF-004	I	Synthetic Customer 4	D02	O	\N	Demo Review	VERIFIED	1985-04-01 00:00:00	M	\N	\N	\N	\N	DEMO-RM-02	\N	1	\N	600000	0	2025-01-01 00:00:00	HNI	Demo Manager Two	2025-01-01 00:00:00
DEMO-CIF-005	I	Synthetic Customer 5	D03	O	\N	Demo Review	VERIFIED	1985-05-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	600000	0	2025-01-01 00:00:00	CIB	Demo Manager One	2025-01-01 00:00:00
\.


--
-- Data for Name: dtmas_cif_details_fcubs_nbs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.dtmas_cif_details_fcubs_nbs (cust_no, cust_type, cust_name, cif_branch, record_stat, credit_rating, risk_profile, kyc_details, per_dt_of_birth, per_sex, per_national_id, per_passport_no, per_e_mail, per_mobile_number, rm_id, ppt_exp_date, mod_no, hometelephone, salary, other_income, checker_dt_stamp, rent, insurance, loan_payment, other_expenses, rm_name, risk_rating, relationship_mngr, business_segment) FROM stdin;
DEMO-CIF-001	I	Synthetic Customer 1	D01	O	\N	Demo Low	VERIFIED	1985-01-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	600000	0	2020-01-01 00:00:00	\N	\N	\N	\N	Demo Manager One	Demo Low	Demo Manager One	Retail
DEMO-CIF-002	I	Synthetic Customer 2	D01	O	\N	Demo Low	VERIFIED	1985-02-01 00:00:00	M	\N	\N	\N	\N	DEMO-RM-02	\N	1	\N	600000	0	2020-01-01 00:00:00	\N	\N	\N	\N	Demo Manager Two	Demo Low	Demo Manager Two	HNI
DEMO-CIF-003	I	Synthetic Customer 3	D02	O	\N	Demo Low	VERIFIED	1985-03-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	\N	0	2025-01-01 00:00:00	\N	\N	\N	\N	Demo Manager One	Demo Low	Demo Manager One	Retail
DEMO-CIF-004	I	Synthetic Customer 4	D02	O	\N	Demo Review	VERIFIED	1985-04-01 00:00:00	M	\N	\N	\N	\N	DEMO-RM-02	\N	1	\N	600000	0	2025-01-01 00:00:00	\N	\N	\N	\N	Demo Manager Two	Demo Review	Demo Manager Two	HNI
DEMO-CIF-005	I	Synthetic Customer 5	D03	O	\N	Demo Review	VERIFIED	1985-05-01 00:00:00	F	\N	\N	\N	\N	DEMO-RM-01	\N	1	\N	600000	0	2025-01-01 00:00:00	\N	\N	\N	\N	Demo Manager One	Demo Review	Demo Manager One	CIB
\.


--
-- Data for Name: dtmas_elcm_facility_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.dtmas_elcm_facility_fcubs (liab_no, cif_id) FROM stdin;
DEMO-LIAB-1	DEMO-CIF-001
DEMO-LIAB-2	DEMO-CIF-002
DEMO-LIAB-3	DEMO-CIF-003
DEMO-LIAB-4	DEMO-CIF-004
DEMO-LIAB-5	DEMO-CIF-005
\.


--
-- Data for Name: dtmas_time_series; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.dtmas_time_series (calendar_date, cal_month, cal_year) FROM stdin;
2023-01-01 00:00:00	1	2023
2023-01-02 00:00:00	1	2023
2023-01-03 00:00:00	1	2023
2023-01-04 00:00:00	1	2023
2023-01-05 00:00:00	1	2023
2023-01-06 00:00:00	1	2023
2023-01-07 00:00:00	1	2023
2023-01-08 00:00:00	1	2023
2023-01-09 00:00:00	1	2023
2023-01-10 00:00:00	1	2023
2023-01-11 00:00:00	1	2023
2023-01-12 00:00:00	1	2023
2023-01-13 00:00:00	1	2023
2023-01-14 00:00:00	1	2023
2023-01-15 00:00:00	1	2023
2023-01-16 00:00:00	1	2023
2023-01-17 00:00:00	1	2023
2023-01-18 00:00:00	1	2023
2023-01-19 00:00:00	1	2023
2023-01-20 00:00:00	1	2023
2023-01-21 00:00:00	1	2023
2023-01-22 00:00:00	1	2023
2023-01-23 00:00:00	1	2023
2023-01-24 00:00:00	1	2023
2023-01-25 00:00:00	1	2023
2023-01-26 00:00:00	1	2023
2023-01-27 00:00:00	1	2023
2023-01-28 00:00:00	1	2023
2023-01-29 00:00:00	1	2023
2023-01-30 00:00:00	1	2023
2023-01-31 00:00:00	1	2023
2023-02-01 00:00:00	2	2023
2023-02-02 00:00:00	2	2023
2023-02-03 00:00:00	2	2023
2023-02-04 00:00:00	2	2023
2023-02-05 00:00:00	2	2023
2023-02-06 00:00:00	2	2023
2023-02-07 00:00:00	2	2023
2023-02-08 00:00:00	2	2023
2023-02-09 00:00:00	2	2023
2023-02-10 00:00:00	2	2023
2023-02-11 00:00:00	2	2023
2023-02-12 00:00:00	2	2023
2023-02-13 00:00:00	2	2023
2023-02-14 00:00:00	2	2023
2023-02-15 00:00:00	2	2023
2023-02-16 00:00:00	2	2023
2023-02-17 00:00:00	2	2023
2023-02-18 00:00:00	2	2023
2023-02-19 00:00:00	2	2023
2023-02-20 00:00:00	2	2023
2023-02-21 00:00:00	2	2023
2023-02-22 00:00:00	2	2023
2023-02-23 00:00:00	2	2023
2023-02-24 00:00:00	2	2023
2023-02-25 00:00:00	2	2023
2023-02-26 00:00:00	2	2023
2023-02-27 00:00:00	2	2023
2023-02-28 00:00:00	2	2023
2023-03-01 00:00:00	3	2023
2023-03-02 00:00:00	3	2023
2023-03-03 00:00:00	3	2023
2023-03-04 00:00:00	3	2023
2023-03-05 00:00:00	3	2023
2023-03-06 00:00:00	3	2023
2023-03-07 00:00:00	3	2023
2023-03-08 00:00:00	3	2023
2023-03-09 00:00:00	3	2023
2023-03-10 00:00:00	3	2023
2023-03-11 00:00:00	3	2023
2023-03-12 00:00:00	3	2023
2023-03-13 00:00:00	3	2023
2023-03-14 00:00:00	3	2023
2023-03-15 00:00:00	3	2023
2023-03-16 00:00:00	3	2023
2023-03-17 00:00:00	3	2023
2023-03-18 00:00:00	3	2023
2023-03-19 00:00:00	3	2023
2023-03-20 00:00:00	3	2023
2023-03-21 00:00:00	3	2023
2023-03-22 00:00:00	3	2023
2023-03-23 00:00:00	3	2023
2023-03-24 00:00:00	3	2023
2023-03-25 00:00:00	3	2023
2023-03-26 00:00:00	3	2023
2023-03-27 00:00:00	3	2023
2023-03-28 00:00:00	3	2023
2023-03-29 00:00:00	3	2023
2023-03-30 00:00:00	3	2023
2023-03-31 00:00:00	3	2023
2023-04-01 00:00:00	4	2023
2023-04-02 00:00:00	4	2023
2023-04-03 00:00:00	4	2023
2023-04-04 00:00:00	4	2023
2023-04-05 00:00:00	4	2023
2023-04-06 00:00:00	4	2023
2023-04-07 00:00:00	4	2023
2023-04-08 00:00:00	4	2023
2023-04-09 00:00:00	4	2023
2023-04-10 00:00:00	4	2023
2023-04-11 00:00:00	4	2023
2023-04-12 00:00:00	4	2023
2023-04-13 00:00:00	4	2023
2023-04-14 00:00:00	4	2023
2023-04-15 00:00:00	4	2023
2023-04-16 00:00:00	4	2023
2023-04-17 00:00:00	4	2023
2023-04-18 00:00:00	4	2023
2023-04-19 00:00:00	4	2023
2023-04-20 00:00:00	4	2023
2023-04-21 00:00:00	4	2023
2023-04-22 00:00:00	4	2023
2023-04-23 00:00:00	4	2023
2023-04-24 00:00:00	4	2023
2023-04-25 00:00:00	4	2023
2023-04-26 00:00:00	4	2023
2023-04-27 00:00:00	4	2023
2023-04-28 00:00:00	4	2023
2023-04-29 00:00:00	4	2023
2023-04-30 00:00:00	4	2023
2023-05-01 00:00:00	5	2023
2023-05-02 00:00:00	5	2023
2023-05-03 00:00:00	5	2023
2023-05-04 00:00:00	5	2023
2023-05-05 00:00:00	5	2023
2023-05-06 00:00:00	5	2023
2023-05-07 00:00:00	5	2023
2023-05-08 00:00:00	5	2023
2023-05-09 00:00:00	5	2023
2023-05-10 00:00:00	5	2023
2023-05-11 00:00:00	5	2023
2023-05-12 00:00:00	5	2023
2023-05-13 00:00:00	5	2023
2023-05-14 00:00:00	5	2023
2023-05-15 00:00:00	5	2023
2023-05-16 00:00:00	5	2023
2023-05-17 00:00:00	5	2023
2023-05-18 00:00:00	5	2023
2023-05-19 00:00:00	5	2023
2023-05-20 00:00:00	5	2023
2023-05-21 00:00:00	5	2023
2023-05-22 00:00:00	5	2023
2023-05-23 00:00:00	5	2023
2023-05-24 00:00:00	5	2023
2023-05-25 00:00:00	5	2023
2023-05-26 00:00:00	5	2023
2023-05-27 00:00:00	5	2023
2023-05-28 00:00:00	5	2023
2023-05-29 00:00:00	5	2023
2023-05-30 00:00:00	5	2023
2023-05-31 00:00:00	5	2023
2023-06-01 00:00:00	6	2023
2023-06-02 00:00:00	6	2023
2023-06-03 00:00:00	6	2023
2023-06-04 00:00:00	6	2023
2023-06-05 00:00:00	6	2023
2023-06-06 00:00:00	6	2023
2023-06-07 00:00:00	6	2023
2023-06-08 00:00:00	6	2023
2023-06-09 00:00:00	6	2023
2023-06-10 00:00:00	6	2023
2023-06-11 00:00:00	6	2023
2023-06-12 00:00:00	6	2023
2023-06-13 00:00:00	6	2023
2023-06-14 00:00:00	6	2023
2023-06-15 00:00:00	6	2023
2023-06-16 00:00:00	6	2023
2023-06-17 00:00:00	6	2023
2023-06-18 00:00:00	6	2023
2023-06-19 00:00:00	6	2023
2023-06-20 00:00:00	6	2023
2023-06-21 00:00:00	6	2023
2023-06-22 00:00:00	6	2023
2023-06-23 00:00:00	6	2023
2023-06-24 00:00:00	6	2023
2023-06-25 00:00:00	6	2023
2023-06-26 00:00:00	6	2023
2023-06-27 00:00:00	6	2023
2023-06-28 00:00:00	6	2023
2023-06-29 00:00:00	6	2023
2023-06-30 00:00:00	6	2023
2023-07-01 00:00:00	7	2023
2023-07-02 00:00:00	7	2023
2023-07-03 00:00:00	7	2023
2023-07-04 00:00:00	7	2023
2023-07-05 00:00:00	7	2023
2023-07-06 00:00:00	7	2023
2023-07-07 00:00:00	7	2023
2023-07-08 00:00:00	7	2023
2023-07-09 00:00:00	7	2023
2023-07-10 00:00:00	7	2023
2023-07-11 00:00:00	7	2023
2023-07-12 00:00:00	7	2023
2023-07-13 00:00:00	7	2023
2023-07-14 00:00:00	7	2023
2023-07-15 00:00:00	7	2023
2023-07-16 00:00:00	7	2023
2023-07-17 00:00:00	7	2023
2023-07-18 00:00:00	7	2023
2023-07-19 00:00:00	7	2023
2023-07-20 00:00:00	7	2023
2023-07-21 00:00:00	7	2023
2023-07-22 00:00:00	7	2023
2023-07-23 00:00:00	7	2023
2023-07-24 00:00:00	7	2023
2023-07-25 00:00:00	7	2023
2023-07-26 00:00:00	7	2023
2023-07-27 00:00:00	7	2023
2023-07-28 00:00:00	7	2023
2023-07-29 00:00:00	7	2023
2023-07-30 00:00:00	7	2023
2023-07-31 00:00:00	7	2023
2023-08-01 00:00:00	8	2023
2023-08-02 00:00:00	8	2023
2023-08-03 00:00:00	8	2023
2023-08-04 00:00:00	8	2023
2023-08-05 00:00:00	8	2023
2023-08-06 00:00:00	8	2023
2023-08-07 00:00:00	8	2023
2023-08-08 00:00:00	8	2023
2023-08-09 00:00:00	8	2023
2023-08-10 00:00:00	8	2023
2023-08-11 00:00:00	8	2023
2023-08-12 00:00:00	8	2023
2023-08-13 00:00:00	8	2023
2023-08-14 00:00:00	8	2023
2023-08-15 00:00:00	8	2023
2023-08-16 00:00:00	8	2023
2023-08-17 00:00:00	8	2023
2023-08-18 00:00:00	8	2023
2023-08-19 00:00:00	8	2023
2023-08-20 00:00:00	8	2023
2023-08-21 00:00:00	8	2023
2023-08-22 00:00:00	8	2023
2023-08-23 00:00:00	8	2023
2023-08-24 00:00:00	8	2023
2023-08-25 00:00:00	8	2023
2023-08-26 00:00:00	8	2023
2023-08-27 00:00:00	8	2023
2023-08-28 00:00:00	8	2023
2023-08-29 00:00:00	8	2023
2023-08-30 00:00:00	8	2023
2023-08-31 00:00:00	8	2023
2023-09-01 00:00:00	9	2023
2023-09-02 00:00:00	9	2023
2023-09-03 00:00:00	9	2023
2023-09-04 00:00:00	9	2023
2023-09-05 00:00:00	9	2023
2023-09-06 00:00:00	9	2023
2023-09-07 00:00:00	9	2023
2023-09-08 00:00:00	9	2023
2023-09-09 00:00:00	9	2023
2023-09-10 00:00:00	9	2023
2023-09-11 00:00:00	9	2023
2023-09-12 00:00:00	9	2023
2023-09-13 00:00:00	9	2023
2023-09-14 00:00:00	9	2023
2023-09-15 00:00:00	9	2023
2023-09-16 00:00:00	9	2023
2023-09-17 00:00:00	9	2023
2023-09-18 00:00:00	9	2023
2023-09-19 00:00:00	9	2023
2023-09-20 00:00:00	9	2023
2023-09-21 00:00:00	9	2023
2023-09-22 00:00:00	9	2023
2023-09-23 00:00:00	9	2023
2023-09-24 00:00:00	9	2023
2023-09-25 00:00:00	9	2023
2023-09-26 00:00:00	9	2023
2023-09-27 00:00:00	9	2023
2023-09-28 00:00:00	9	2023
2023-09-29 00:00:00	9	2023
2023-09-30 00:00:00	9	2023
2023-10-01 00:00:00	10	2023
2023-10-02 00:00:00	10	2023
2023-10-03 00:00:00	10	2023
2023-10-04 00:00:00	10	2023
2023-10-05 00:00:00	10	2023
2023-10-06 00:00:00	10	2023
2023-10-07 00:00:00	10	2023
2023-10-08 00:00:00	10	2023
2023-10-09 00:00:00	10	2023
2023-10-10 00:00:00	10	2023
2023-10-11 00:00:00	10	2023
2023-10-12 00:00:00	10	2023
2023-10-13 00:00:00	10	2023
2023-10-14 00:00:00	10	2023
2023-10-15 00:00:00	10	2023
2023-10-16 00:00:00	10	2023
2023-10-17 00:00:00	10	2023
2023-10-18 00:00:00	10	2023
2023-10-19 00:00:00	10	2023
2023-10-20 00:00:00	10	2023
2023-10-21 00:00:00	10	2023
2023-10-22 00:00:00	10	2023
2023-10-23 00:00:00	10	2023
2023-10-24 00:00:00	10	2023
2023-10-25 00:00:00	10	2023
2023-10-26 00:00:00	10	2023
2023-10-27 00:00:00	10	2023
2023-10-28 00:00:00	10	2023
2023-10-29 00:00:00	10	2023
2023-10-30 00:00:00	10	2023
2023-10-31 00:00:00	10	2023
2023-11-01 00:00:00	11	2023
2023-11-02 00:00:00	11	2023
2023-11-03 00:00:00	11	2023
2023-11-04 00:00:00	11	2023
2023-11-05 00:00:00	11	2023
2023-11-06 00:00:00	11	2023
2023-11-07 00:00:00	11	2023
2023-11-08 00:00:00	11	2023
2023-11-09 00:00:00	11	2023
2023-11-10 00:00:00	11	2023
2023-11-11 00:00:00	11	2023
2023-11-12 00:00:00	11	2023
2023-11-13 00:00:00	11	2023
2023-11-14 00:00:00	11	2023
2023-11-15 00:00:00	11	2023
2023-11-16 00:00:00	11	2023
2023-11-17 00:00:00	11	2023
2023-11-18 00:00:00	11	2023
2023-11-19 00:00:00	11	2023
2023-11-20 00:00:00	11	2023
2023-11-21 00:00:00	11	2023
2023-11-22 00:00:00	11	2023
2023-11-23 00:00:00	11	2023
2023-11-24 00:00:00	11	2023
2023-11-25 00:00:00	11	2023
2023-11-26 00:00:00	11	2023
2023-11-27 00:00:00	11	2023
2023-11-28 00:00:00	11	2023
2023-11-29 00:00:00	11	2023
2023-11-30 00:00:00	11	2023
2023-12-01 00:00:00	12	2023
2023-12-02 00:00:00	12	2023
2023-12-03 00:00:00	12	2023
2023-12-04 00:00:00	12	2023
2023-12-05 00:00:00	12	2023
2023-12-06 00:00:00	12	2023
2023-12-07 00:00:00	12	2023
2023-12-08 00:00:00	12	2023
2023-12-09 00:00:00	12	2023
2023-12-10 00:00:00	12	2023
2023-12-11 00:00:00	12	2023
2023-12-12 00:00:00	12	2023
2023-12-13 00:00:00	12	2023
2023-12-14 00:00:00	12	2023
2023-12-15 00:00:00	12	2023
2023-12-16 00:00:00	12	2023
2023-12-17 00:00:00	12	2023
2023-12-18 00:00:00	12	2023
2023-12-19 00:00:00	12	2023
2023-12-20 00:00:00	12	2023
2023-12-21 00:00:00	12	2023
2023-12-22 00:00:00	12	2023
2023-12-23 00:00:00	12	2023
2023-12-24 00:00:00	12	2023
2023-12-25 00:00:00	12	2023
2023-12-26 00:00:00	12	2023
2023-12-27 00:00:00	12	2023
2023-12-28 00:00:00	12	2023
2023-12-29 00:00:00	12	2023
2023-12-30 00:00:00	12	2023
2023-12-31 00:00:00	12	2023
2024-01-01 00:00:00	1	2024
2024-01-02 00:00:00	1	2024
2024-01-03 00:00:00	1	2024
2024-01-04 00:00:00	1	2024
2024-01-05 00:00:00	1	2024
2024-01-06 00:00:00	1	2024
2024-01-07 00:00:00	1	2024
2024-01-08 00:00:00	1	2024
2024-01-09 00:00:00	1	2024
2024-01-10 00:00:00	1	2024
2024-01-11 00:00:00	1	2024
2024-01-12 00:00:00	1	2024
2024-01-13 00:00:00	1	2024
2024-01-14 00:00:00	1	2024
2024-01-15 00:00:00	1	2024
2024-01-16 00:00:00	1	2024
2024-01-17 00:00:00	1	2024
2024-01-18 00:00:00	1	2024
2024-01-19 00:00:00	1	2024
2024-01-20 00:00:00	1	2024
2024-01-21 00:00:00	1	2024
2024-01-22 00:00:00	1	2024
2024-01-23 00:00:00	1	2024
2024-01-24 00:00:00	1	2024
2024-01-25 00:00:00	1	2024
2024-01-26 00:00:00	1	2024
2024-01-27 00:00:00	1	2024
2024-01-28 00:00:00	1	2024
2024-01-29 00:00:00	1	2024
2024-01-30 00:00:00	1	2024
2024-01-31 00:00:00	1	2024
2024-02-01 00:00:00	2	2024
2024-02-02 00:00:00	2	2024
2024-02-03 00:00:00	2	2024
2024-02-04 00:00:00	2	2024
2024-02-05 00:00:00	2	2024
2024-02-06 00:00:00	2	2024
2024-02-07 00:00:00	2	2024
2024-02-08 00:00:00	2	2024
2024-02-09 00:00:00	2	2024
2024-02-10 00:00:00	2	2024
2024-02-11 00:00:00	2	2024
2024-02-12 00:00:00	2	2024
2024-02-13 00:00:00	2	2024
2024-02-14 00:00:00	2	2024
2024-02-15 00:00:00	2	2024
2024-02-16 00:00:00	2	2024
2024-02-17 00:00:00	2	2024
2024-02-18 00:00:00	2	2024
2024-02-19 00:00:00	2	2024
2024-02-20 00:00:00	2	2024
2024-02-21 00:00:00	2	2024
2024-02-22 00:00:00	2	2024
2024-02-23 00:00:00	2	2024
2024-02-24 00:00:00	2	2024
2024-02-25 00:00:00	2	2024
2024-02-26 00:00:00	2	2024
2024-02-27 00:00:00	2	2024
2024-02-28 00:00:00	2	2024
2024-02-29 00:00:00	2	2024
2024-03-01 00:00:00	3	2024
2024-03-02 00:00:00	3	2024
2024-03-03 00:00:00	3	2024
2024-03-04 00:00:00	3	2024
2024-03-05 00:00:00	3	2024
2024-03-06 00:00:00	3	2024
2024-03-07 00:00:00	3	2024
2024-03-08 00:00:00	3	2024
2024-03-09 00:00:00	3	2024
2024-03-10 00:00:00	3	2024
2024-03-11 00:00:00	3	2024
2024-03-12 00:00:00	3	2024
2024-03-13 00:00:00	3	2024
2024-03-14 00:00:00	3	2024
2024-03-15 00:00:00	3	2024
2024-03-16 00:00:00	3	2024
2024-03-17 00:00:00	3	2024
2024-03-18 00:00:00	3	2024
2024-03-19 00:00:00	3	2024
2024-03-20 00:00:00	3	2024
2024-03-21 00:00:00	3	2024
2024-03-22 00:00:00	3	2024
2024-03-23 00:00:00	3	2024
2024-03-24 00:00:00	3	2024
2024-03-25 00:00:00	3	2024
2024-03-26 00:00:00	3	2024
2024-03-27 00:00:00	3	2024
2024-03-28 00:00:00	3	2024
2024-03-29 00:00:00	3	2024
2024-03-30 00:00:00	3	2024
2024-03-31 00:00:00	3	2024
2024-04-01 00:00:00	4	2024
2024-04-02 00:00:00	4	2024
2024-04-03 00:00:00	4	2024
2024-04-04 00:00:00	4	2024
2024-04-05 00:00:00	4	2024
2024-04-06 00:00:00	4	2024
2024-04-07 00:00:00	4	2024
2024-04-08 00:00:00	4	2024
2024-04-09 00:00:00	4	2024
2024-04-10 00:00:00	4	2024
2024-04-11 00:00:00	4	2024
2024-04-12 00:00:00	4	2024
2024-04-13 00:00:00	4	2024
2024-04-14 00:00:00	4	2024
2024-04-15 00:00:00	4	2024
2024-04-16 00:00:00	4	2024
2024-04-17 00:00:00	4	2024
2024-04-18 00:00:00	4	2024
2024-04-19 00:00:00	4	2024
2024-04-20 00:00:00	4	2024
2024-04-21 00:00:00	4	2024
2024-04-22 00:00:00	4	2024
2024-04-23 00:00:00	4	2024
2024-04-24 00:00:00	4	2024
2024-04-25 00:00:00	4	2024
2024-04-26 00:00:00	4	2024
2024-04-27 00:00:00	4	2024
2024-04-28 00:00:00	4	2024
2024-04-29 00:00:00	4	2024
2024-04-30 00:00:00	4	2024
2024-05-01 00:00:00	5	2024
2024-05-02 00:00:00	5	2024
2024-05-03 00:00:00	5	2024
2024-05-04 00:00:00	5	2024
2024-05-05 00:00:00	5	2024
2024-05-06 00:00:00	5	2024
2024-05-07 00:00:00	5	2024
2024-05-08 00:00:00	5	2024
2024-05-09 00:00:00	5	2024
2024-05-10 00:00:00	5	2024
2024-05-11 00:00:00	5	2024
2024-05-12 00:00:00	5	2024
2024-05-13 00:00:00	5	2024
2024-05-14 00:00:00	5	2024
2024-05-15 00:00:00	5	2024
2024-05-16 00:00:00	5	2024
2024-05-17 00:00:00	5	2024
2024-05-18 00:00:00	5	2024
2024-05-19 00:00:00	5	2024
2024-05-20 00:00:00	5	2024
2024-05-21 00:00:00	5	2024
2024-05-22 00:00:00	5	2024
2024-05-23 00:00:00	5	2024
2024-05-24 00:00:00	5	2024
2024-05-25 00:00:00	5	2024
2024-05-26 00:00:00	5	2024
2024-05-27 00:00:00	5	2024
2024-05-28 00:00:00	5	2024
2024-05-29 00:00:00	5	2024
2024-05-30 00:00:00	5	2024
2024-05-31 00:00:00	5	2024
2024-06-01 00:00:00	6	2024
2024-06-02 00:00:00	6	2024
2024-06-03 00:00:00	6	2024
2024-06-04 00:00:00	6	2024
2024-06-05 00:00:00	6	2024
2024-06-06 00:00:00	6	2024
2024-06-07 00:00:00	6	2024
2024-06-08 00:00:00	6	2024
2024-06-09 00:00:00	6	2024
2024-06-10 00:00:00	6	2024
2024-06-11 00:00:00	6	2024
2024-06-12 00:00:00	6	2024
2024-06-13 00:00:00	6	2024
2024-06-14 00:00:00	6	2024
2024-06-15 00:00:00	6	2024
2024-06-16 00:00:00	6	2024
2024-06-17 00:00:00	6	2024
2024-06-18 00:00:00	6	2024
2024-06-19 00:00:00	6	2024
2024-06-20 00:00:00	6	2024
2024-06-21 00:00:00	6	2024
2024-06-22 00:00:00	6	2024
2024-06-23 00:00:00	6	2024
2024-06-24 00:00:00	6	2024
2024-06-25 00:00:00	6	2024
2024-06-26 00:00:00	6	2024
2024-06-27 00:00:00	6	2024
2024-06-28 00:00:00	6	2024
2024-06-29 00:00:00	6	2024
2024-06-30 00:00:00	6	2024
2024-07-01 00:00:00	7	2024
2024-07-02 00:00:00	7	2024
2024-07-03 00:00:00	7	2024
2024-07-04 00:00:00	7	2024
2024-07-05 00:00:00	7	2024
2024-07-06 00:00:00	7	2024
2024-07-07 00:00:00	7	2024
2024-07-08 00:00:00	7	2024
2024-07-09 00:00:00	7	2024
2024-07-10 00:00:00	7	2024
2024-07-11 00:00:00	7	2024
2024-07-12 00:00:00	7	2024
2024-07-13 00:00:00	7	2024
2024-07-14 00:00:00	7	2024
2024-07-15 00:00:00	7	2024
2024-07-16 00:00:00	7	2024
2024-07-17 00:00:00	7	2024
2024-07-18 00:00:00	7	2024
2024-07-19 00:00:00	7	2024
2024-07-20 00:00:00	7	2024
2024-07-21 00:00:00	7	2024
2024-07-22 00:00:00	7	2024
2024-07-23 00:00:00	7	2024
2024-07-24 00:00:00	7	2024
2024-07-25 00:00:00	7	2024
2024-07-26 00:00:00	7	2024
2024-07-27 00:00:00	7	2024
2024-07-28 00:00:00	7	2024
2024-07-29 00:00:00	7	2024
2024-07-30 00:00:00	7	2024
2024-07-31 00:00:00	7	2024
2024-08-01 00:00:00	8	2024
2024-08-02 00:00:00	8	2024
2024-08-03 00:00:00	8	2024
2024-08-04 00:00:00	8	2024
2024-08-05 00:00:00	8	2024
2024-08-06 00:00:00	8	2024
2024-08-07 00:00:00	8	2024
2024-08-08 00:00:00	8	2024
2024-08-09 00:00:00	8	2024
2024-08-10 00:00:00	8	2024
2024-08-11 00:00:00	8	2024
2024-08-12 00:00:00	8	2024
2024-08-13 00:00:00	8	2024
2024-08-14 00:00:00	8	2024
2024-08-15 00:00:00	8	2024
2024-08-16 00:00:00	8	2024
2024-08-17 00:00:00	8	2024
2024-08-18 00:00:00	8	2024
2024-08-19 00:00:00	8	2024
2024-08-20 00:00:00	8	2024
2024-08-21 00:00:00	8	2024
2024-08-22 00:00:00	8	2024
2024-08-23 00:00:00	8	2024
2024-08-24 00:00:00	8	2024
2024-08-25 00:00:00	8	2024
2024-08-26 00:00:00	8	2024
2024-08-27 00:00:00	8	2024
2024-08-28 00:00:00	8	2024
2024-08-29 00:00:00	8	2024
2024-08-30 00:00:00	8	2024
2024-08-31 00:00:00	8	2024
2024-09-01 00:00:00	9	2024
2024-09-02 00:00:00	9	2024
2024-09-03 00:00:00	9	2024
2024-09-04 00:00:00	9	2024
2024-09-05 00:00:00	9	2024
2024-09-06 00:00:00	9	2024
2024-09-07 00:00:00	9	2024
2024-09-08 00:00:00	9	2024
2024-09-09 00:00:00	9	2024
2024-09-10 00:00:00	9	2024
2024-09-11 00:00:00	9	2024
2024-09-12 00:00:00	9	2024
2024-09-13 00:00:00	9	2024
2024-09-14 00:00:00	9	2024
2024-09-15 00:00:00	9	2024
2024-09-16 00:00:00	9	2024
2024-09-17 00:00:00	9	2024
2024-09-18 00:00:00	9	2024
2024-09-19 00:00:00	9	2024
2024-09-20 00:00:00	9	2024
2024-09-21 00:00:00	9	2024
2024-09-22 00:00:00	9	2024
2024-09-23 00:00:00	9	2024
2024-09-24 00:00:00	9	2024
2024-09-25 00:00:00	9	2024
2024-09-26 00:00:00	9	2024
2024-09-27 00:00:00	9	2024
2024-09-28 00:00:00	9	2024
2024-09-29 00:00:00	9	2024
2024-09-30 00:00:00	9	2024
2024-10-01 00:00:00	10	2024
2024-10-02 00:00:00	10	2024
2024-10-03 00:00:00	10	2024
2024-10-04 00:00:00	10	2024
2024-10-05 00:00:00	10	2024
2024-10-06 00:00:00	10	2024
2024-10-07 00:00:00	10	2024
2024-10-08 00:00:00	10	2024
2024-10-09 00:00:00	10	2024
2024-10-10 00:00:00	10	2024
2024-10-11 00:00:00	10	2024
2024-10-12 00:00:00	10	2024
2024-10-13 00:00:00	10	2024
2024-10-14 00:00:00	10	2024
2024-10-15 00:00:00	10	2024
2024-10-16 00:00:00	10	2024
2024-10-17 00:00:00	10	2024
2024-10-18 00:00:00	10	2024
2024-10-19 00:00:00	10	2024
2024-10-20 00:00:00	10	2024
2024-10-21 00:00:00	10	2024
2024-10-22 00:00:00	10	2024
2024-10-23 00:00:00	10	2024
2024-10-24 00:00:00	10	2024
2024-10-25 00:00:00	10	2024
2024-10-26 00:00:00	10	2024
2024-10-27 00:00:00	10	2024
2024-10-28 00:00:00	10	2024
2024-10-29 00:00:00	10	2024
2024-10-30 00:00:00	10	2024
2024-10-31 00:00:00	10	2024
2024-11-01 00:00:00	11	2024
2024-11-02 00:00:00	11	2024
2024-11-03 00:00:00	11	2024
2024-11-04 00:00:00	11	2024
2024-11-05 00:00:00	11	2024
2024-11-06 00:00:00	11	2024
2024-11-07 00:00:00	11	2024
2024-11-08 00:00:00	11	2024
2024-11-09 00:00:00	11	2024
2024-11-10 00:00:00	11	2024
2024-11-11 00:00:00	11	2024
2024-11-12 00:00:00	11	2024
2024-11-13 00:00:00	11	2024
2024-11-14 00:00:00	11	2024
2024-11-15 00:00:00	11	2024
2024-11-16 00:00:00	11	2024
2024-11-17 00:00:00	11	2024
2024-11-18 00:00:00	11	2024
2024-11-19 00:00:00	11	2024
2024-11-20 00:00:00	11	2024
2024-11-21 00:00:00	11	2024
2024-11-22 00:00:00	11	2024
2024-11-23 00:00:00	11	2024
2024-11-24 00:00:00	11	2024
2024-11-25 00:00:00	11	2024
2024-11-26 00:00:00	11	2024
2024-11-27 00:00:00	11	2024
2024-11-28 00:00:00	11	2024
2024-11-29 00:00:00	11	2024
2024-11-30 00:00:00	11	2024
2024-12-01 00:00:00	12	2024
2024-12-02 00:00:00	12	2024
2024-12-03 00:00:00	12	2024
2024-12-04 00:00:00	12	2024
2024-12-05 00:00:00	12	2024
2024-12-06 00:00:00	12	2024
2024-12-07 00:00:00	12	2024
2024-12-08 00:00:00	12	2024
2024-12-09 00:00:00	12	2024
2024-12-10 00:00:00	12	2024
2024-12-11 00:00:00	12	2024
2024-12-12 00:00:00	12	2024
2024-12-13 00:00:00	12	2024
2024-12-14 00:00:00	12	2024
2024-12-15 00:00:00	12	2024
2024-12-16 00:00:00	12	2024
2024-12-17 00:00:00	12	2024
2024-12-18 00:00:00	12	2024
2024-12-19 00:00:00	12	2024
2024-12-20 00:00:00	12	2024
2024-12-21 00:00:00	12	2024
2024-12-22 00:00:00	12	2024
2024-12-23 00:00:00	12	2024
2024-12-24 00:00:00	12	2024
2024-12-25 00:00:00	12	2024
2024-12-26 00:00:00	12	2024
2024-12-27 00:00:00	12	2024
2024-12-28 00:00:00	12	2024
2024-12-29 00:00:00	12	2024
2024-12-30 00:00:00	12	2024
2024-12-31 00:00:00	12	2024
2025-01-01 00:00:00	1	2025
2025-01-02 00:00:00	1	2025
2025-01-03 00:00:00	1	2025
2025-01-04 00:00:00	1	2025
2025-01-05 00:00:00	1	2025
2025-01-06 00:00:00	1	2025
2025-01-07 00:00:00	1	2025
2025-01-08 00:00:00	1	2025
2025-01-09 00:00:00	1	2025
2025-01-10 00:00:00	1	2025
2025-01-11 00:00:00	1	2025
2025-01-12 00:00:00	1	2025
2025-01-13 00:00:00	1	2025
2025-01-14 00:00:00	1	2025
2025-01-15 00:00:00	1	2025
2025-01-16 00:00:00	1	2025
2025-01-17 00:00:00	1	2025
2025-01-18 00:00:00	1	2025
2025-01-19 00:00:00	1	2025
2025-01-20 00:00:00	1	2025
2025-01-21 00:00:00	1	2025
2025-01-22 00:00:00	1	2025
2025-01-23 00:00:00	1	2025
2025-01-24 00:00:00	1	2025
2025-01-25 00:00:00	1	2025
2025-01-26 00:00:00	1	2025
2025-01-27 00:00:00	1	2025
2025-01-28 00:00:00	1	2025
2025-01-29 00:00:00	1	2025
2025-01-30 00:00:00	1	2025
2025-01-31 00:00:00	1	2025
2025-02-01 00:00:00	2	2025
2025-02-02 00:00:00	2	2025
2025-02-03 00:00:00	2	2025
2025-02-04 00:00:00	2	2025
2025-02-05 00:00:00	2	2025
2025-02-06 00:00:00	2	2025
2025-02-07 00:00:00	2	2025
2025-02-08 00:00:00	2	2025
2025-02-09 00:00:00	2	2025
2025-02-10 00:00:00	2	2025
2025-02-11 00:00:00	2	2025
2025-02-12 00:00:00	2	2025
2025-02-13 00:00:00	2	2025
2025-02-14 00:00:00	2	2025
2025-02-15 00:00:00	2	2025
2025-02-16 00:00:00	2	2025
2025-02-17 00:00:00	2	2025
2025-02-18 00:00:00	2	2025
2025-02-19 00:00:00	2	2025
2025-02-20 00:00:00	2	2025
2025-02-21 00:00:00	2	2025
2025-02-22 00:00:00	2	2025
2025-02-23 00:00:00	2	2025
2025-02-24 00:00:00	2	2025
2025-02-25 00:00:00	2	2025
2025-02-26 00:00:00	2	2025
2025-02-27 00:00:00	2	2025
2025-02-28 00:00:00	2	2025
2025-03-01 00:00:00	3	2025
2025-03-02 00:00:00	3	2025
2025-03-03 00:00:00	3	2025
2025-03-04 00:00:00	3	2025
2025-03-05 00:00:00	3	2025
2025-03-06 00:00:00	3	2025
2025-03-07 00:00:00	3	2025
2025-03-08 00:00:00	3	2025
2025-03-09 00:00:00	3	2025
2025-03-10 00:00:00	3	2025
2025-03-11 00:00:00	3	2025
2025-03-12 00:00:00	3	2025
2025-03-13 00:00:00	3	2025
2025-03-14 00:00:00	3	2025
2025-03-15 00:00:00	3	2025
2025-03-16 00:00:00	3	2025
2025-03-17 00:00:00	3	2025
2025-03-18 00:00:00	3	2025
2025-03-19 00:00:00	3	2025
2025-03-20 00:00:00	3	2025
2025-03-21 00:00:00	3	2025
2025-03-22 00:00:00	3	2025
2025-03-23 00:00:00	3	2025
2025-03-24 00:00:00	3	2025
2025-03-25 00:00:00	3	2025
2025-03-26 00:00:00	3	2025
2025-03-27 00:00:00	3	2025
2025-03-28 00:00:00	3	2025
2025-03-29 00:00:00	3	2025
2025-03-30 00:00:00	3	2025
2025-03-31 00:00:00	3	2025
2025-04-01 00:00:00	4	2025
2025-04-02 00:00:00	4	2025
2025-04-03 00:00:00	4	2025
2025-04-04 00:00:00	4	2025
2025-04-05 00:00:00	4	2025
2025-04-06 00:00:00	4	2025
2025-04-07 00:00:00	4	2025
2025-04-08 00:00:00	4	2025
2025-04-09 00:00:00	4	2025
2025-04-10 00:00:00	4	2025
2025-04-11 00:00:00	4	2025
2025-04-12 00:00:00	4	2025
2025-04-13 00:00:00	4	2025
2025-04-14 00:00:00	4	2025
2025-04-15 00:00:00	4	2025
2025-04-16 00:00:00	4	2025
2025-04-17 00:00:00	4	2025
2025-04-18 00:00:00	4	2025
2025-04-19 00:00:00	4	2025
2025-04-20 00:00:00	4	2025
2025-04-21 00:00:00	4	2025
2025-04-22 00:00:00	4	2025
2025-04-23 00:00:00	4	2025
2025-04-24 00:00:00	4	2025
2025-04-25 00:00:00	4	2025
2025-04-26 00:00:00	4	2025
2025-04-27 00:00:00	4	2025
2025-04-28 00:00:00	4	2025
2025-04-29 00:00:00	4	2025
2025-04-30 00:00:00	4	2025
2025-05-01 00:00:00	5	2025
2025-05-02 00:00:00	5	2025
2025-05-03 00:00:00	5	2025
2025-05-04 00:00:00	5	2025
2025-05-05 00:00:00	5	2025
2025-05-06 00:00:00	5	2025
2025-05-07 00:00:00	5	2025
2025-05-08 00:00:00	5	2025
2025-05-09 00:00:00	5	2025
2025-05-10 00:00:00	5	2025
2025-05-11 00:00:00	5	2025
2025-05-12 00:00:00	5	2025
2025-05-13 00:00:00	5	2025
2025-05-14 00:00:00	5	2025
2025-05-15 00:00:00	5	2025
2025-05-16 00:00:00	5	2025
2025-05-17 00:00:00	5	2025
2025-05-18 00:00:00	5	2025
2025-05-19 00:00:00	5	2025
2025-05-20 00:00:00	5	2025
2025-05-21 00:00:00	5	2025
2025-05-22 00:00:00	5	2025
2025-05-23 00:00:00	5	2025
2025-05-24 00:00:00	5	2025
2025-05-25 00:00:00	5	2025
2025-05-26 00:00:00	5	2025
2025-05-27 00:00:00	5	2025
2025-05-28 00:00:00	5	2025
2025-05-29 00:00:00	5	2025
2025-05-30 00:00:00	5	2025
2025-05-31 00:00:00	5	2025
2025-06-01 00:00:00	6	2025
2025-06-02 00:00:00	6	2025
2025-06-03 00:00:00	6	2025
2025-06-04 00:00:00	6	2025
2025-06-05 00:00:00	6	2025
2025-06-06 00:00:00	6	2025
2025-06-07 00:00:00	6	2025
2025-06-08 00:00:00	6	2025
2025-06-09 00:00:00	6	2025
2025-06-10 00:00:00	6	2025
2025-06-11 00:00:00	6	2025
2025-06-12 00:00:00	6	2025
2025-06-13 00:00:00	6	2025
2025-06-14 00:00:00	6	2025
2025-06-15 00:00:00	6	2025
2025-06-16 00:00:00	6	2025
2025-06-17 00:00:00	6	2025
2025-06-18 00:00:00	6	2025
2025-06-19 00:00:00	6	2025
2025-06-20 00:00:00	6	2025
2025-06-21 00:00:00	6	2025
2025-06-22 00:00:00	6	2025
2025-06-23 00:00:00	6	2025
2025-06-24 00:00:00	6	2025
2025-06-25 00:00:00	6	2025
2025-06-26 00:00:00	6	2025
2025-06-27 00:00:00	6	2025
2025-06-28 00:00:00	6	2025
2025-06-29 00:00:00	6	2025
2025-06-30 00:00:00	6	2025
2025-07-01 00:00:00	7	2025
2025-07-02 00:00:00	7	2025
2025-07-03 00:00:00	7	2025
2025-07-04 00:00:00	7	2025
2025-07-05 00:00:00	7	2025
2025-07-06 00:00:00	7	2025
2025-07-07 00:00:00	7	2025
2025-07-08 00:00:00	7	2025
2025-07-09 00:00:00	7	2025
2025-07-10 00:00:00	7	2025
2025-07-11 00:00:00	7	2025
2025-07-12 00:00:00	7	2025
2025-07-13 00:00:00	7	2025
2025-07-14 00:00:00	7	2025
2025-07-15 00:00:00	7	2025
2025-07-16 00:00:00	7	2025
2025-07-17 00:00:00	7	2025
2025-07-18 00:00:00	7	2025
2025-07-19 00:00:00	7	2025
2025-07-20 00:00:00	7	2025
2025-07-21 00:00:00	7	2025
2025-07-22 00:00:00	7	2025
2025-07-23 00:00:00	7	2025
2025-07-24 00:00:00	7	2025
2025-07-25 00:00:00	7	2025
2025-07-26 00:00:00	7	2025
2025-07-27 00:00:00	7	2025
2025-07-28 00:00:00	7	2025
2025-07-29 00:00:00	7	2025
2025-07-30 00:00:00	7	2025
2025-07-31 00:00:00	7	2025
2025-08-01 00:00:00	8	2025
2025-08-02 00:00:00	8	2025
2025-08-03 00:00:00	8	2025
2025-08-04 00:00:00	8	2025
2025-08-05 00:00:00	8	2025
2025-08-06 00:00:00	8	2025
2025-08-07 00:00:00	8	2025
2025-08-08 00:00:00	8	2025
2025-08-09 00:00:00	8	2025
2025-08-10 00:00:00	8	2025
2025-08-11 00:00:00	8	2025
2025-08-12 00:00:00	8	2025
2025-08-13 00:00:00	8	2025
2025-08-14 00:00:00	8	2025
2025-08-15 00:00:00	8	2025
2025-08-16 00:00:00	8	2025
2025-08-17 00:00:00	8	2025
2025-08-18 00:00:00	8	2025
2025-08-19 00:00:00	8	2025
2025-08-20 00:00:00	8	2025
2025-08-21 00:00:00	8	2025
2025-08-22 00:00:00	8	2025
2025-08-23 00:00:00	8	2025
2025-08-24 00:00:00	8	2025
2025-08-25 00:00:00	8	2025
2025-08-26 00:00:00	8	2025
2025-08-27 00:00:00	8	2025
2025-08-28 00:00:00	8	2025
2025-08-29 00:00:00	8	2025
2025-08-30 00:00:00	8	2025
2025-08-31 00:00:00	8	2025
2025-09-01 00:00:00	9	2025
2025-09-02 00:00:00	9	2025
2025-09-03 00:00:00	9	2025
2025-09-04 00:00:00	9	2025
2025-09-05 00:00:00	9	2025
2025-09-06 00:00:00	9	2025
2025-09-07 00:00:00	9	2025
2025-09-08 00:00:00	9	2025
2025-09-09 00:00:00	9	2025
2025-09-10 00:00:00	9	2025
2025-09-11 00:00:00	9	2025
2025-09-12 00:00:00	9	2025
2025-09-13 00:00:00	9	2025
2025-09-14 00:00:00	9	2025
2025-09-15 00:00:00	9	2025
2025-09-16 00:00:00	9	2025
2025-09-17 00:00:00	9	2025
2025-09-18 00:00:00	9	2025
2025-09-19 00:00:00	9	2025
2025-09-20 00:00:00	9	2025
2025-09-21 00:00:00	9	2025
2025-09-22 00:00:00	9	2025
2025-09-23 00:00:00	9	2025
2025-09-24 00:00:00	9	2025
2025-09-25 00:00:00	9	2025
2025-09-26 00:00:00	9	2025
2025-09-27 00:00:00	9	2025
2025-09-28 00:00:00	9	2025
2025-09-29 00:00:00	9	2025
2025-09-30 00:00:00	9	2025
2025-10-01 00:00:00	10	2025
2025-10-02 00:00:00	10	2025
2025-10-03 00:00:00	10	2025
2025-10-04 00:00:00	10	2025
2025-10-05 00:00:00	10	2025
2025-10-06 00:00:00	10	2025
2025-10-07 00:00:00	10	2025
2025-10-08 00:00:00	10	2025
2025-10-09 00:00:00	10	2025
2025-10-10 00:00:00	10	2025
2025-10-11 00:00:00	10	2025
2025-10-12 00:00:00	10	2025
2025-10-13 00:00:00	10	2025
2025-10-14 00:00:00	10	2025
2025-10-15 00:00:00	10	2025
2025-10-16 00:00:00	10	2025
2025-10-17 00:00:00	10	2025
2025-10-18 00:00:00	10	2025
2025-10-19 00:00:00	10	2025
2025-10-20 00:00:00	10	2025
2025-10-21 00:00:00	10	2025
2025-10-22 00:00:00	10	2025
2025-10-23 00:00:00	10	2025
2025-10-24 00:00:00	10	2025
2025-10-25 00:00:00	10	2025
2025-10-26 00:00:00	10	2025
2025-10-27 00:00:00	10	2025
2025-10-28 00:00:00	10	2025
2025-10-29 00:00:00	10	2025
2025-10-30 00:00:00	10	2025
2025-10-31 00:00:00	10	2025
2025-11-01 00:00:00	11	2025
2025-11-02 00:00:00	11	2025
2025-11-03 00:00:00	11	2025
2025-11-04 00:00:00	11	2025
2025-11-05 00:00:00	11	2025
2025-11-06 00:00:00	11	2025
2025-11-07 00:00:00	11	2025
2025-11-08 00:00:00	11	2025
2025-11-09 00:00:00	11	2025
2025-11-10 00:00:00	11	2025
2025-11-11 00:00:00	11	2025
2025-11-12 00:00:00	11	2025
2025-11-13 00:00:00	11	2025
2025-11-14 00:00:00	11	2025
2025-11-15 00:00:00	11	2025
2025-11-16 00:00:00	11	2025
2025-11-17 00:00:00	11	2025
2025-11-18 00:00:00	11	2025
2025-11-19 00:00:00	11	2025
2025-11-20 00:00:00	11	2025
2025-11-21 00:00:00	11	2025
2025-11-22 00:00:00	11	2025
2025-11-23 00:00:00	11	2025
2025-11-24 00:00:00	11	2025
2025-11-25 00:00:00	11	2025
2025-11-26 00:00:00	11	2025
2025-11-27 00:00:00	11	2025
2025-11-28 00:00:00	11	2025
2025-11-29 00:00:00	11	2025
2025-11-30 00:00:00	11	2025
2025-12-01 00:00:00	12	2025
2025-12-02 00:00:00	12	2025
2025-12-03 00:00:00	12	2025
2025-12-04 00:00:00	12	2025
2025-12-05 00:00:00	12	2025
2025-12-06 00:00:00	12	2025
2025-12-07 00:00:00	12	2025
2025-12-08 00:00:00	12	2025
2025-12-09 00:00:00	12	2025
2025-12-10 00:00:00	12	2025
2025-12-11 00:00:00	12	2025
2025-12-12 00:00:00	12	2025
2025-12-13 00:00:00	12	2025
2025-12-14 00:00:00	12	2025
2025-12-15 00:00:00	12	2025
2025-12-16 00:00:00	12	2025
2025-12-17 00:00:00	12	2025
2025-12-18 00:00:00	12	2025
2025-12-19 00:00:00	12	2025
2025-12-20 00:00:00	12	2025
2025-12-21 00:00:00	12	2025
2025-12-22 00:00:00	12	2025
2025-12-23 00:00:00	12	2025
2025-12-24 00:00:00	12	2025
2025-12-25 00:00:00	12	2025
2025-12-26 00:00:00	12	2025
2025-12-27 00:00:00	12	2025
2025-12-28 00:00:00	12	2025
2025-12-29 00:00:00	12	2025
2025-12-30 00:00:00	12	2025
2025-12-31 00:00:00	12	2025
\.


--
-- Data for Name: ftmas_atn_balance_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.ftmas_atn_balance_fcubs (exec_date, module, txn_branch, ac_no, ac_ccy, trn_ref_no, related_customer, drcr_ind, category, product, lcy_amount, cust_gl) FROM stdin;
2025-01-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-1-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-1-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-2-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-2-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-3-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-3-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-4-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-4-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-5-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-5-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-6-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-6-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-7-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-7-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-8-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-8-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-9-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-9-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-10-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-10-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-11-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-11-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-12-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-001-01	MWK	DEMO-TXN-1-1-12-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-1-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-1-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-2-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-2-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-3-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-3-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-4-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-4-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-5-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-5-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-6-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-6-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-7-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-7-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-8-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-8-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-9-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-9-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-10-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-10-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-11-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-11-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-12-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-001-02	USD	DEMO-TXN-1-2-12-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-1-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-1-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-2-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-2-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-3-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-3-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-4-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-4-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-5-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-5-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-6-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-6-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-7-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-7-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-8-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-8-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-9-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-9-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-10-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-10-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-11-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-11-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-12-C	DEMO-CIF-001	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-001-03	MWK	DEMO-TXN-1-3-12-D	DEMO-CIF-001	D	\N	\N	50000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-1-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-1-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-2-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-2-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-3-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-3-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-4-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-4-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-5-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-5-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-6-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-6-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-7-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-7-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-8-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-8-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-9-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-9-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-10-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-10-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-11-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-11-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-12-C	DEMO-CIF-002	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D01	DEMO-AC-002-01	MWK	DEMO-TXN-2-1-12-D	DEMO-CIF-002	D	\N	\N	50000	A
2025-01-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-1-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-1-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-2-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-2-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-3-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-3-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-4-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-4-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-5-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-5-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-6-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-6-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-7-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-7-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-8-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-8-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-9-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-9-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-10-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-10-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-11-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-11-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-12-C	DEMO-CIF-003	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D02	DEMO-AC-003-01	MWK	DEMO-TXN-3-1-12-D	DEMO-CIF-003	D	\N	\N	50000	A
2025-01-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-1-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-1-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-2-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-2-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-3-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-3-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-4-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-4-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-5-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-5-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-6-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-6-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-7-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-7-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-8-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-8-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-9-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-9-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-10-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-10-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-11-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-11-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-12-C	DEMO-CIF-004	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D02	DEMO-AC-004-01	MWK	DEMO-TXN-4-1-12-D	DEMO-CIF-004	D	\N	\N	50000	A
2025-01-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-1-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-01-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-1-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-02-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-2-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-02-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-2-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-03-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-3-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-03-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-3-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-04-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-4-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-04-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-4-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-05-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-5-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-05-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-5-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-06-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-6-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-06-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-6-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-07-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-7-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-07-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-7-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-08-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-8-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-08-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-8-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-09-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-9-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-09-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-9-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-10-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-10-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-10-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-10-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-11-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-11-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-11-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-11-D	DEMO-CIF-005	D	\N	\N	50000	A
2025-12-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-12-C	DEMO-CIF-005	C	\N	\N	150000	A
2025-12-15 00:00:00	CL	D03	DEMO-AC-005-01	MWK	DEMO-TXN-5-1-12-D	DEMO-CIF-005	D	\N	\N	50000	A
\.


--
-- Data for Name: ftmas_atn_revenue_details_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.ftmas_atn_revenue_details_fcubs (exec_date, trn_ref_no, ac_no, ac_ccy, category, drcr_ind, lcy_amount, trn_dt, related_customer, auth_stat, module, cust_gl) FROM stdin;
2025-01-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-02-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-03-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-04-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-05-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-06-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-07-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-08-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-09-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-10-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-11-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-12-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-001	\N	\N	\N
2025-01-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-02-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-03-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-04-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-05-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-06-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-07-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-08-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-09-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-10-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-11-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-12-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-002	\N	\N	\N
2025-01-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-02-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-03-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-04-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-05-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-06-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-07-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-08-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-09-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-10-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-11-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-12-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-003	\N	\N	\N
2025-01-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-02-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-03-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-04-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-05-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-06-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-07-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-08-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-09-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-10-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-11-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-12-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-004	\N	\N	\N
2025-01-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-02-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-03-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-04-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-05-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-06-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-07-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-08-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-09-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-10-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-11-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
2025-12-15 00:00:00	\N	DEMO-GL-FEE	\N	\N	C	500	\N	DEMO-CIF-005	\N	\N	\N
\.


--
-- Data for Name: ftmas_elcm_facility_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.ftmas_elcm_facility_fcubs (exec_date, liab_no, limit_amt, limit_utilisation) FROM stdin;
2025-12-31 00:00:00	DEMO-LIAB-1	2000000	500000
2025-12-31 00:00:00	DEMO-LIAB-2	2000000	500000
2025-12-31 00:00:00	DEMO-LIAB-3	2000000	500000
2025-12-31 00:00:00	DEMO-LIAB-4	2000000	500000
2025-12-31 00:00:00	DEMO-LIAB-5	2000000	500000
\.


--
-- Data for Name: ftmas_ft_fund_transfer_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.ftmas_ft_fund_transfer_fcubs (exec_date, txn_ref_no, txn_branch, network_code, customer_no, transfer_ccy, transfer_amt) FROM stdin;
2025-12-31 00:00:00	900001	D01	XCROSS_TRANSFER	DEMO-CIF-001	USD	100
2025-12-31 00:00:00	900002	D01	XCROSS_TRANSFER	DEMO-CIF-002	USD	100
2025-12-31 00:00:00	900003	D02	XCROSS_TRANSFER	DEMO-CIF-003	USD	100
2025-12-31 00:00:00	900004	D02	XCROSS_TRANSFER	DEMO-CIF-004	USD	100
2025-12-31 00:00:00	900005	D03	XCROSS_TRANSFER	DEMO-CIF-005	USD	100
\.


--
-- Data for Name: nim_report; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.nim_report (report_date, branch_code, interest_income, interest_expense, average_earning_assets) FROM stdin;
2025-12-31 00:00:00	\N	120000	20000	2000000
\.


--
-- Data for Name: siastm_rep_maint_detail; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.siastm_rep_maint_detail (rep_id, gl_code, caption_2, caption_3, record_stat) FROM stdin;
PROFIT_AND_LOSS	DEMO-GL-FEE	NON FUNDED INCOME	INCOME	\N
PROFIT_AND_LOSS	DEMO-GL-INT	INTEREST INCOME	INCOME	\N
PROFIT_AND_LOSS	DEMO-GL-COST	OPERATING COST	EXPENSE	\N
\.


--
-- Data for Name: sttm_cust_professional_fcubs; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.sttm_cust_professional_fcubs (customer_no, salary, other_income, rent, insurance, loan_payment, other_expenses, ccy_pers_incexp) FROM stdin;
DEMO-CIF-001	600000	0	80000	10000	100000	30000	MWK
DEMO-CIF-002	600000	0	80000	10000	270000	30000	MWK
DEMO-CIF-004	600000	0	80000	10000	200000	30000	MWK
DEMO-CIF-005	600000	0	80000	10000	100000	30000	MWK
\.


--
-- Data for Name: tvmas_account_products; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_account_products (account_no, cust_no, product, module, product_category, branch_code, currency, open_date, account_status) FROM stdin;
DEMO-AC-001-01	DEMO-CIF-001	Synthetic Savings	CASA	DEPOSIT	D01	MWK	2020-01-01 00:00:00	Active
DEMO-AC-001-02	DEMO-CIF-001	Synthetic Current	CASA	DEPOSIT	D01	USD	2020-01-01 00:00:00	Active
DEMO-AC-001-03	DEMO-CIF-001	Synthetic Term Deposit	CASA	DEPOSIT	D01	MWK	2020-01-01 00:00:00	Active
DEMO-AC-002-01	DEMO-CIF-002	Synthetic Savings	CASA	DEPOSIT	D01	MWK	2020-01-01 00:00:00	Active
DEMO-AC-003-01	DEMO-CIF-003	Synthetic Savings	CASA	DEPOSIT	D02	MWK	2025-01-01 00:00:00	Active
DEMO-AC-004-01	DEMO-CIF-004	Synthetic Savings	CASA	DEPOSIT	D02	MWK	2025-01-01 00:00:00	Dormant
DEMO-AC-005-01	DEMO-CIF-005	Synthetic Savings	CASA	DEPOSIT	D03	MWK	2025-01-01 00:00:00	Frozen
\.


--
-- Data for Name: tvmas_account_products_loans; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_account_products_loans (account_no, cust_no, product, module, product_category, branch_code, currency, open_date, account_status) FROM stdin;
DEMO-LN-001	DEMO-CIF-001	Synthetic Personal Loan	\N	PERSONAL_LOAN	D01	MWK	2025-01-01 00:00:00	A
DEMO-LN-002	DEMO-CIF-002	Synthetic Personal Loan	\N	PERSONAL_LOAN	D01	MWK	2025-01-01 00:00:00	A
DEMO-LN-003	DEMO-CIF-003	Synthetic Personal Loan	\N	PERSONAL_LOAN	D02	MWK	2025-01-01 00:00:00	A
DEMO-LN-004	DEMO-CIF-004	Synthetic Personal Loan	\N	PERSONAL_LOAN	D02	MWK	2025-01-01 00:00:00	A
DEMO-LN-005	DEMO-CIF-005	Synthetic Personal Loan	\N	PERSONAL_LOAN	D03	MWK	2025-01-01 00:00:00	A
\.


--
-- Data for Name: tvmas_cas_count_det; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_cas_count_det (ac_type, cif_acc_num, cif_no, acc_branch_code, lcy_bal, exec_date) FROM stdin;
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	311200	2023-12-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	311200	2024-12-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310100	2025-01-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310200	2025-02-28 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310300	2025-03-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310400	2025-04-30 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310500	2025-05-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310600	2025-06-30 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310700	2025-07-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310800	2025-08-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	310900	2025-09-30 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	311000	2025-10-31 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	311100	2025-11-30 00:00:00
Savings Account	DEMO-AC-001-01	DEMO-CIF-001	D01	311200	2025-12-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	3300000	2023-12-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	3300000	2024-12-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	1650000	2025-01-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	1800000	2025-02-28 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	1950000	2025-03-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	2100000	2025-04-30 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	2250000	2025-05-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	2400000	2025-06-30 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	2550000	2025-07-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	2700000	2025-08-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	2850000	2025-09-30 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	3000000	2025-10-31 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	3150000	2025-11-30 00:00:00
Demand Account	DEMO-AC-001-02	DEMO-CIF-001	D01	3300000	2025-12-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	311200	2023-12-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	311200	2024-12-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310100	2025-01-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310200	2025-02-28 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310300	2025-03-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310400	2025-04-30 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310500	2025-05-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310600	2025-06-30 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310700	2025-07-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310800	2025-08-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	310900	2025-09-30 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	311000	2025-10-31 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	311100	2025-11-30 00:00:00
TD Account	DEMO-AC-001-03	DEMO-CIF-001	D01	311200	2025-12-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	321200	2023-12-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	321200	2024-12-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320100	2025-01-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320200	2025-02-28 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320300	2025-03-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320400	2025-04-30 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320500	2025-05-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320600	2025-06-30 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320700	2025-07-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320800	2025-08-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	320900	2025-09-30 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	321000	2025-10-31 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	321100	2025-11-30 00:00:00
Savings Account	DEMO-AC-002-01	DEMO-CIF-002	D01	321200	2025-12-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330100	2025-01-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330200	2025-02-28 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330300	2025-03-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330400	2025-04-30 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330500	2025-05-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330600	2025-06-30 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330700	2025-07-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330800	2025-08-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	330900	2025-09-30 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	331000	2025-10-31 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	331100	2025-11-30 00:00:00
Savings Account	DEMO-AC-003-01	DEMO-CIF-003	D02	331200	2025-12-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340100	2025-01-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340200	2025-02-28 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340300	2025-03-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340400	2025-04-30 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340500	2025-05-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340600	2025-06-30 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340700	2025-07-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340800	2025-08-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	340900	2025-09-30 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	341000	2025-10-31 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	341100	2025-11-30 00:00:00
Savings Account	DEMO-AC-004-01	DEMO-CIF-004	D02	341200	2025-12-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350100	2025-01-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350200	2025-02-28 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350300	2025-03-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350400	2025-04-30 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350500	2025-05-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350600	2025-06-30 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350700	2025-07-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350800	2025-08-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	350900	2025-09-30 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	351000	2025-10-31 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	351100	2025-11-30 00:00:00
Savings Account	DEMO-AC-005-01	DEMO-CIF-005	D03	351200	2025-12-31 00:00:00
\.


--
-- Data for Name: tvmas_cas_details; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_cas_details (cif_acc_num, acc_branch_code, cif_no, acc_ccy, acc_type, acc_frozen_stat, mod_no, record_stat, acc_dormant_stat, exec_date, acc_current_bal_acy, acc_current_bal_lcy, debit_interest, credit_interest, checker_dt_stamp, accr_cr_int, accr_dr_int, trn_dt) FROM stdin;
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2023-12-31 00:00:00	311200	311200	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2024-12-31 00:00:00	311200	311200	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-01-31 00:00:00	310100	310100	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-02-28 00:00:00	310200	310200	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-03-31 00:00:00	310300	310300	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-04-30 00:00:00	310400	310400	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-05-31 00:00:00	310500	310500	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-06-30 00:00:00	310600	310600	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-07-31 00:00:00	310700	310700	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-08-31 00:00:00	310800	310800	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-09-30 00:00:00	310900	310900	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-10-31 00:00:00	311000	311000	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-11-30 00:00:00	311100	311100	30	200	\N	100	20	\N
DEMO-AC-001-01	D01	DEMO-CIF-001	MWK	S	N	\N	O	N	2025-12-31 00:00:00	311200	311200	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2023-12-31 00:00:00	2200	3300000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2024-12-31 00:00:00	2200	3300000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-01-31 00:00:00	1100	1650000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-02-28 00:00:00	1200	1800000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-03-31 00:00:00	1300	1950000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-04-30 00:00:00	1400	2100000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-05-31 00:00:00	1500	2250000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-06-30 00:00:00	1600	2400000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-07-31 00:00:00	1700	2550000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-08-31 00:00:00	1800	2700000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-09-30 00:00:00	1900	2850000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-10-31 00:00:00	2000	3000000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-11-30 00:00:00	2100	3150000	30	200	\N	100	20	\N
DEMO-AC-001-02	D01	DEMO-CIF-001	USD	U	N	\N	O	N	2025-12-31 00:00:00	2200	3300000	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2023-12-31 00:00:00	311200	311200	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2024-12-31 00:00:00	311200	311200	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-01-31 00:00:00	310100	310100	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-02-28 00:00:00	310200	310200	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-03-31 00:00:00	310300	310300	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-04-30 00:00:00	310400	310400	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-05-31 00:00:00	310500	310500	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-06-30 00:00:00	310600	310600	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-07-31 00:00:00	310700	310700	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-08-31 00:00:00	310800	310800	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-09-30 00:00:00	310900	310900	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-10-31 00:00:00	311000	311000	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-11-30 00:00:00	311100	311100	30	200	\N	100	20	\N
DEMO-AC-001-03	D01	DEMO-CIF-001	MWK	Y	N	\N	O	N	2025-12-31 00:00:00	311200	311200	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2023-12-31 00:00:00	321200	321200	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2024-12-31 00:00:00	321200	321200	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-01-31 00:00:00	320100	320100	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-02-28 00:00:00	320200	320200	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-03-31 00:00:00	320300	320300	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-04-30 00:00:00	320400	320400	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-05-31 00:00:00	320500	320500	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-06-30 00:00:00	320600	320600	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-07-31 00:00:00	320700	320700	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-08-31 00:00:00	320800	320800	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-09-30 00:00:00	320900	320900	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-10-31 00:00:00	321000	321000	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-11-30 00:00:00	321100	321100	30	200	\N	100	20	\N
DEMO-AC-002-01	D01	DEMO-CIF-002	MWK	S	N	\N	O	N	2025-12-31 00:00:00	321200	321200	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-01-31 00:00:00	330100	330100	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-02-28 00:00:00	330200	330200	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-03-31 00:00:00	330300	330300	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-04-30 00:00:00	330400	330400	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-05-31 00:00:00	330500	330500	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-06-30 00:00:00	330600	330600	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-07-31 00:00:00	330700	330700	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-08-31 00:00:00	330800	330800	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-09-30 00:00:00	330900	330900	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-10-31 00:00:00	331000	331000	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-11-30 00:00:00	331100	331100	30	200	\N	100	20	\N
DEMO-AC-003-01	D02	DEMO-CIF-003	MWK	S	N	\N	O	N	2025-12-31 00:00:00	331200	331200	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-01-31 00:00:00	340100	340100	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-02-28 00:00:00	340200	340200	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-03-31 00:00:00	340300	340300	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-04-30 00:00:00	340400	340400	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-05-31 00:00:00	340500	340500	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-06-30 00:00:00	340600	340600	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-07-31 00:00:00	340700	340700	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-08-31 00:00:00	340800	340800	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-09-30 00:00:00	340900	340900	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-10-31 00:00:00	341000	341000	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-11-30 00:00:00	341100	341100	30	200	\N	100	20	\N
DEMO-AC-004-01	D02	DEMO-CIF-004	MWK	S	N	\N	O	Y	2025-12-31 00:00:00	341200	341200	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-01-31 00:00:00	350100	350100	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-02-28 00:00:00	350200	350200	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-03-31 00:00:00	350300	350300	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-04-30 00:00:00	350400	350400	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-05-31 00:00:00	350500	350500	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-06-30 00:00:00	350600	350600	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-07-31 00:00:00	350700	350700	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-08-31 00:00:00	350800	350800	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-09-30 00:00:00	350900	350900	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-10-31 00:00:00	351000	351000	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-11-30 00:00:00	351100	351100	30	200	\N	100	20	\N
DEMO-AC-005-01	D03	DEMO-CIF-005	MWK	S	Y	\N	O	N	2025-12-31 00:00:00	351200	351200	30	200	\N	100	20	\N
\.


--
-- Data for Name: tvmas_cl_details; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_cl_details (lon_acc_no, ccy_code, cif_id, lon_status, branch_code, booked_date, unit, frequency, exec_date, emi_amt, lon_dis_amt, lon_pri_arr, lon_int_arr, lon_penalty_arr, lon_others_arr, lon_financed_amt, lon_pro_out, od_days, no_of_missed_schdl, total_outstanding, total_arr, principal_outstanding, principal_arr, interest_outstanding, interest_arr) FROM stdin;
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-01-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	990000	0	0	991000	0	990000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-02-28 00:00:00	26333.84	1000000	0	0	0	0	1000000	980000	0	0	981000	0	980000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-03-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	970000	0	0	971000	0	970000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-04-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	960000	0	0	961000	0	960000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-05-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	950000	0	0	951000	0	950000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-06-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	940000	0	0	941000	0	940000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-07-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	930000	0	0	931000	0	930000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-08-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	920000	0	0	921000	0	920000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-09-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	910000	0	0	911000	0	910000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-10-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	900000	0	0	901000	0	900000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-11-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	890000	0	0	891000	0	890000	0	1000	0
DEMO-LN-001	MWK	DEMO-CIF-001	A	D01	2025-01-01 00:00:00	M	1	2025-12-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	880000	0	0	881000	0	880000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-01-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4990000	0	0	4991000	0	4990000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-02-28 00:00:00	131669.18	5000000	0	0	0	0	5000000	4980000	0	0	4981000	0	4980000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-03-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4970000	0	0	4971000	0	4970000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-04-30 00:00:00	131669.18	5000000	0	0	0	0	5000000	4960000	0	0	4961000	0	4960000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-05-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4950000	0	0	4951000	0	4950000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-06-30 00:00:00	131669.18	5000000	0	0	0	0	5000000	4940000	0	0	4941000	0	4940000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-07-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4930000	0	0	4931000	0	4930000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-08-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4920000	0	0	4921000	0	4920000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-09-30 00:00:00	131669.18	5000000	0	0	0	0	5000000	4910000	0	0	4911000	0	4910000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-10-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4900000	0	0	4901000	0	4900000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-11-30 00:00:00	131669.18	5000000	0	0	0	0	5000000	4890000	0	0	4891000	0	4890000	0	1000	0
DEMO-LN-002	MWK	DEMO-CIF-002	A	D01	2025-01-01 00:00:00	M	1	2025-12-31 00:00:00	131669.18	5000000	0	0	0	0	5000000	4880000	0	0	4881000	0	4880000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-01-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	990000	\N	0	991000	0	990000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-02-28 00:00:00	26333.84	1000000	0	0	0	0	1000000	980000	\N	0	981000	0	980000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-03-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	970000	\N	0	971000	0	970000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-04-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	960000	\N	0	961000	0	960000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-05-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	950000	\N	0	951000	0	950000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-06-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	940000	\N	0	941000	0	940000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-07-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	930000	\N	0	931000	0	930000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-08-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	920000	\N	0	921000	0	920000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-09-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	910000	\N	0	911000	0	910000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-10-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	900000	\N	0	901000	0	900000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-11-30 00:00:00	26333.84	1000000	0	0	0	0	1000000	890000	\N	0	891000	0	890000	0	1000	0
DEMO-LN-003	MWK	DEMO-CIF-003	A	D02	2025-01-01 00:00:00	M	1	2025-12-31 00:00:00	26333.84	1000000	0	0	0	0	1000000	880000	\N	0	881000	0	880000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-01-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2990000	30	0	2991000	0	2990000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-02-28 00:00:00	79001.51	3000000	0	0	0	0	3000000	2980000	30	0	2981000	0	2980000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-03-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2970000	30	0	2971000	0	2970000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-04-30 00:00:00	79001.51	3000000	0	0	0	0	3000000	2960000	30	0	2961000	0	2960000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-05-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2950000	30	0	2951000	0	2950000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-06-30 00:00:00	79001.51	3000000	0	0	0	0	3000000	2940000	30	0	2941000	0	2940000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-07-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2930000	30	0	2931000	0	2930000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-08-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2920000	30	0	2921000	0	2920000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-09-30 00:00:00	79001.51	3000000	0	0	0	0	3000000	2910000	30	0	2911000	0	2910000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-10-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2900000	30	0	2901000	0	2900000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-11-30 00:00:00	79001.51	3000000	0	0	0	0	3000000	2890000	30	0	2891000	0	2890000	0	1000	0
DEMO-LN-004	MWK	DEMO-CIF-004	A	D02	2025-01-01 00:00:00	M	1	2025-12-31 00:00:00	79001.51	3000000	0	0	0	0	3000000	2880000	30	0	2881000	0	2880000	0	1000	0
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-01-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	990000	120	4	991000	120000	990000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-02-28 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	980000	120	4	981000	120000	980000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-03-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	970000	120	4	971000	120000	970000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-04-30 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	960000	120	4	961000	120000	960000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-05-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	950000	120	4	951000	120000	950000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-06-30 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	940000	120	4	941000	120000	940000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-07-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	930000	120	4	931000	120000	930000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-08-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	920000	120	4	921000	120000	920000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-09-30 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	910000	120	4	911000	120000	910000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-10-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	900000	120	4	901000	120000	900000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-11-30 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	890000	120	4	891000	120000	890000	100000	1000	20000
DEMO-LN-005	MWK	DEMO-CIF-005	A	D03	2025-01-01 00:00:00	M	1	2025-12-31 00:00:00	26333.84	1000000	100000	20000	0	0	1000000	880000	120	4	881000	120000	880000	100000	1000	20000
\.


--
-- Data for Name: tvmas_gl_det; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_gl_det (exec_date, branch_code, gl_code, currency_code, dr_mov_lcy, cr_mov_lcy, close_cr_lcy, close_dr_lcy, leaf, category) FROM stdin;
2023-12-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2024-12-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-01-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-02-28 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-03-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-04-30 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-05-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-06-30 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-07-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-08-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-09-30 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-10-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-11-30 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-12-31 00:00:00	D01	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2023-12-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2024-12-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-01-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-02-28 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-03-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-04-30 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-05-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-06-30 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-07-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-08-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-09-30 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-10-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-11-30 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-12-31 00:00:00	D02	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2023-12-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2024-12-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-01-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-02-28 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-03-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-04-30 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-05-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-06-30 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-07-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-08-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-09-30 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-10-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-11-30 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2025-12-31 00:00:00	D03	DEMO-GL-FEE	MWK	0	100000	100000	0	Y	\N
2023-12-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2024-12-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-01-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-02-28 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-03-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-04-30 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-05-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-06-30 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-07-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-08-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-09-30 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-10-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-11-30 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-12-31 00:00:00	D01	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2023-12-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2024-12-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-01-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-02-28 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-03-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-04-30 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-05-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-06-30 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-07-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-08-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-09-30 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-10-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-11-30 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-12-31 00:00:00	D02	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2023-12-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2024-12-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-01-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-02-28 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-03-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-04-30 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-05-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-06-30 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-07-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-08-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-09-30 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-10-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-11-30 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2025-12-31 00:00:00	D03	DEMO-GL-INT	MWK	0	100000	100000	0	Y	\N
2023-12-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2024-12-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-01-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-02-28 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-03-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-04-30 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-05-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-06-30 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-07-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-08-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-09-30 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-10-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-11-30 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-12-31 00:00:00	D01	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2023-12-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2024-12-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-01-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-02-28 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-03-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-04-30 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-05-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-06-30 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-07-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-08-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-09-30 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-10-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-11-30 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-12-31 00:00:00	D02	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2023-12-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2024-12-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-01-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-02-28 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-03-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-04-30 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-05-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-06-30 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-07-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-08-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-09-30 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-10-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-11-30 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
2025-12-31 00:00:00	D03	DEMO-GL-COST	MWK	30000	0	0	30000	Y	\N
\.


--
-- Data for Name: tvmas_ld_deposit; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_ld_deposit (exec_date, lcy_amount, currency, product, module, counterparty, checker_dt_stamp) FROM stdin;
2025-12-31 00:00:00	100000	\N	\N	\N	DEMO-CIF-001	\N
\.


--
-- Data for Name: tvmas_transaction_channel; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.tvmas_transaction_channel (trn_ref_no, cust_no, debit_ac_no, transfer_ccy, transfer_amt, trn_dt, access_channel) FROM stdin;
DEMO-CHANNEL-1-1-1	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-2	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-3	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-4	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-5	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-6	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-7	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-8	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-9	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-10	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-11	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-1-12	DEMO-CIF-001	DEMO-AC-001-01	MWK	1000	2025-12-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-1	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-2	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-3	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-4	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-5	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-6	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-7	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-8	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-9	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-10	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-11	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-2-12	DEMO-CIF-001	DEMO-AC-001-02	USD	1000	2025-12-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-1	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-2	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-3	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-4	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-5	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-6	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-7	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-8	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-9	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-10	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-11	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-1-3-12	DEMO-CIF-001	DEMO-AC-001-03	MWK	1000	2025-12-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-1	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-2	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-3	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-4	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-5	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-6	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-7	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-8	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-9	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-10	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-11	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-2-1-12	DEMO-CIF-002	DEMO-AC-002-01	MWK	1000	2025-12-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-1	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-2	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-3	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-4	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-5	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-6	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-7	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-8	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-9	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-10	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-11	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-3-1-12	DEMO-CIF-003	DEMO-AC-003-01	MWK	1000	2025-12-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-1	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-2	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-3	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-4	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-5	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-6	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-7	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-8	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-9	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-10	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-11	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-4-1-12	DEMO-CIF-004	DEMO-AC-004-01	MWK	1000	2025-12-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-1	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-01-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-2	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-02-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-3	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-03-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-4	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-04-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-5	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-05-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-6	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-06-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-7	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-07-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-8	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-08-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-9	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-09-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-10	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-10-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-11	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-11-15 00:00:00	DEMO_MOBILE
DEMO-CHANNEL-5-1-12	DEMO-CIF-005	DEMO-AC-005-01	MWK	1000	2025-12-15 00:00:00	DEMO_MOBILE
\.


--
-- Data for Name: vw_gl_bal; Type: TABLE DATA; Schema: demo_reporting; Owner: -
--

COPY demo_reporting.vw_gl_bal (gl_code, exec_date, branch_code, close_cr_lcy, close_dr_lcy, cr_mov_lcy, dr_mov_lcy, balance, category) FROM stdin;
DEMO-GL-FEE	2023-12-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2024-12-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-01-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-02-28 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-03-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-04-30 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-05-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-06-30 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-07-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-08-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-09-30 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-10-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-11-30 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-12-31 00:00:00	D01	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2023-12-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2024-12-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-01-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-02-28 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-03-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-04-30 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-05-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-06-30 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-07-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-08-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-09-30 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-10-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-11-30 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-12-31 00:00:00	D02	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2023-12-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2024-12-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-01-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-02-28 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-03-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-04-30 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-05-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-06-30 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-07-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-08-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-09-30 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-10-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-11-30 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-FEE	2025-12-31 00:00:00	D03	\N	\N	\N	\N	100000	FEES AND COMMISSIONS
DEMO-GL-INT	2023-12-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2024-12-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-01-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-02-28 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-03-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-04-30 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-05-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-06-30 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-07-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-08-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-09-30 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-10-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-11-30 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-12-31 00:00:00	D01	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2023-12-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2024-12-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-01-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-02-28 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-03-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-04-30 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-05-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-06-30 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-07-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-08-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-09-30 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-10-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-11-30 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-12-31 00:00:00	D02	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2023-12-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2024-12-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-01-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-02-28 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-03-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-04-30 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-05-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-06-30 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-07-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-08-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-09-30 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-10-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-11-30 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-INT	2025-12-31 00:00:00	D03	\N	\N	\N	\N	100000	INTEREST INCOME
DEMO-GL-COST	2023-12-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2024-12-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-01-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-02-28 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-03-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-04-30 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-05-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-06-30 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-07-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-08-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-09-30 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-10-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-11-30 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-12-31 00:00:00	D01	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2023-12-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2024-12-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-01-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-02-28 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-03-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-04-30 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-05-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-06-30 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-07-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-08-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-09-30 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-10-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-11-30 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-12-31 00:00:00	D02	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2023-12-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2024-12-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-01-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-02-28 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-03-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-04-30 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-05-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-06-30 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-07-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-08-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-09-30 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-10-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-11-30 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
DEMO-GL-COST	2025-12-31 00:00:00	D03	\N	\N	\N	\N	30000	OPERATING COST
\.


--
-- Name: __snapshot __snapshot_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.__snapshot
    ADD CONSTRAINT __snapshot_pkey PRIMARY KEY (run_id);


--
-- Name: demo_accounts demo_accounts_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_accounts
    ADD CONSTRAINT demo_accounts_pkey PRIMARY KEY (account_no);


--
-- Name: demo_branches demo_branches_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_branches
    ADD CONSTRAINT demo_branches_pkey PRIMARY KEY (branch_code);


--
-- Name: demo_customers demo_customers_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_customers
    ADD CONSTRAINT demo_customers_pkey PRIMARY KEY (cif);


--
-- Name: demo_expenses demo_expenses_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_expenses
    ADD CONSTRAINT demo_expenses_pkey PRIMARY KEY (cif);


--
-- Name: demo_income demo_income_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_income
    ADD CONSTRAINT demo_income_pkey PRIMARY KEY (cif);


--
-- Name: demo_loans demo_loans_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_loans
    ADD CONSTRAINT demo_loans_pkey PRIMARY KEY (loan_no);


--
-- Name: demo_obligations demo_obligations_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_obligations
    ADD CONSTRAINT demo_obligations_pkey PRIMARY KEY (cif);


--
-- Name: demo_policies demo_policies_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_policies
    ADD CONSTRAINT demo_policies_pkey PRIMARY KEY (policy_id);


--
-- Name: demo_rms demo_rms_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_rms
    ADD CONSTRAINT demo_rms_pkey PRIMARY KEY (rm_id);


--
-- Name: demo_scenarios demo_scenarios_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_scenarios
    ADD CONSTRAINT demo_scenarios_pkey PRIMARY KEY (cif);


--
-- Name: demo_schedules demo_schedules_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_schedules
    ADD CONSTRAINT demo_schedules_pkey PRIMARY KEY (loan_no, due_date);


--
-- Name: demo_scores demo_scores_pkey; Type: CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_scores
    ADD CONSTRAINT demo_scores_pkey PRIMARY KEY (cif);


--
-- Name: demo_accounts demo_accounts_branch_code_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_accounts
    ADD CONSTRAINT demo_accounts_branch_code_fkey FOREIGN KEY (branch_code) REFERENCES demo_reporting.demo_branches(branch_code);


--
-- Name: demo_accounts demo_accounts_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_accounts
    ADD CONSTRAINT demo_accounts_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- Name: demo_customers demo_customers_branch_code_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_customers
    ADD CONSTRAINT demo_customers_branch_code_fkey FOREIGN KEY (branch_code) REFERENCES demo_reporting.demo_branches(branch_code);


--
-- Name: demo_customers demo_customers_rm_id_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_customers
    ADD CONSTRAINT demo_customers_rm_id_fkey FOREIGN KEY (rm_id) REFERENCES demo_reporting.demo_rms(rm_id);


--
-- Name: demo_expenses demo_expenses_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_expenses
    ADD CONSTRAINT demo_expenses_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- Name: demo_income demo_income_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_income
    ADD CONSTRAINT demo_income_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- Name: demo_loans demo_loans_branch_code_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_loans
    ADD CONSTRAINT demo_loans_branch_code_fkey FOREIGN KEY (branch_code) REFERENCES demo_reporting.demo_branches(branch_code);


--
-- Name: demo_loans demo_loans_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_loans
    ADD CONSTRAINT demo_loans_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- Name: demo_obligations demo_obligations_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_obligations
    ADD CONSTRAINT demo_obligations_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- Name: demo_payments demo_payments_loan_no_due_date_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_payments
    ADD CONSTRAINT demo_payments_loan_no_due_date_fkey FOREIGN KEY (loan_no, due_date) REFERENCES demo_reporting.demo_schedules(loan_no, due_date);


--
-- Name: demo_scenarios demo_scenarios_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_scenarios
    ADD CONSTRAINT demo_scenarios_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- Name: demo_schedules demo_schedules_loan_no_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_schedules
    ADD CONSTRAINT demo_schedules_loan_no_fkey FOREIGN KEY (loan_no) REFERENCES demo_reporting.demo_loans(loan_no);


--
-- Name: demo_scores demo_scores_cif_fkey; Type: FK CONSTRAINT; Schema: demo_reporting; Owner: -
--

ALTER TABLE ONLY demo_reporting.demo_scores
    ADD CONSTRAINT demo_scores_cif_fkey FOREIGN KEY (cif) REFERENCES demo_reporting.demo_customers(cif);


--
-- PostgreSQL database dump complete
--

\unrestrict iCUU7DfEdKbFVTB9byDhnArqb2XVMnIsTxj83wBxgfBOSmS9Xd2U2344pAwmlBv

