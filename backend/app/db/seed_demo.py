"""Build isolated, repeatable synthetic fixtures without reading banking records or Oracle."""
import argparse
import calendar
import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import psycopg
from psycopg import sql

from app.config import settings
from app.db.import_reporting import pg_type, required_objects
from app.services.banking_metrics import reporting_params
from app.services.credit_assessment import calculate_emi
from app.services.credit_policy import assess_with_policy
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.reporting_store import catalog_fingerprint, postgres_sql

SCHEMA = 'demo_reporting'
AS_OF = date(2025, 12, 31)


def fixtures():
    metadata = json.loads((Path(__file__).parents[1] / 'data/oracle_schema_snapshot.json').read_text(encoding='utf-8'))['columns']
    objects, required = required_objects()
    columns = {table.lower(): {col['name'].lower(): pg_type({'data_type': col['type'], 'data_precision': None, 'data_scale': None})
                              for col in metadata[table] if col['name'] in required} for table in objects}
    rows = defaultdict(list)

    def add(table, **values):
        rows[table].append({key: value for key, value in values.items() if key in columns[table]})

    branches = [('D01', 'Demo Central'), ('D02', 'Demo Lakeside'), ('D03', 'Demo North')]
    for branch, name in branches:
        add('dtmas_brn_details_fcubs', branch_code=branch, branch_name=name)
    day = date(2023, 1, 1)
    while day <= AS_OF:
        add('dtmas_time_series', calendar_date=day, cal_month=day.month, cal_year=day.year)
        day += timedelta(days=1)
    snapshots = [date(2023, 12, 31), date(2024, 12, 31)] + [date(2025, month, calendar.monthrange(2025, month)[1]) for month in range(1, 13)]
    scenarios = [
        ('AFFORDABLE', 600000, 100000, 1000000, 0, 'AFFORDABILITY_CHECK_PASSED'),
        ('POLICY_BREACH', 600000, 270000, 5000000, 0, 'POLICY_BREACH'),
        ('MISSING_INCOME', None, 100000, 1000000, None, 'INSUFFICIENT_DATA'),
        ('HIGH_BURDEN', 600000, 200000, 3000000, 30, 'REVIEW_REQUIRED'),
        ('ARREARS_REVIEW', 600000, 100000, 1000000, 120, 'AFFORDABILITY_CHECK_PASSED'),
    ]
    domain = {'customers': [], 'accounts': [], 'loans': [], 'income': [], 'obligations': [], 'expenses': [], 'schedules': [], 'payments': [], 'scores': [], 'scenarios': []}
    for index, (scenario, income, obligations, principal, overdue, expected) in enumerate(scenarios, 1):
        cif, loan = f'DEMO-CIF-{index:03}', f'DEMO-LN-{index:03}'
        branch = branches[(index - 1) // 2][0]
        rm = 'DEMO-RM-01' if index % 2 else 'DEMO-RM-02'
        rm_name = 'Demo Manager One' if index % 2 else 'Demo Manager Two'
        segment = 'CIB' if index == 5 else 'HNI' if index in (2, 4) else 'Retail'
        emi = calculate_emi(principal, 12, 48).quantize(Decimal('0.01'))
        created = date(2020, 1, 1) if index <= 2 else date(2025, 1, 1)
        domain['customers'].append((cif, f'Synthetic Customer {index}', branch, rm, segment))
        domain['scenarios'].append((cif, scenario, expected, income, obligations, principal, 12, 48))
        profile = dict(cust_no=cif, cust_name=f'Synthetic Customer {index}', cust_type='I', business_segment=segment,
                       cif_branch=branch, rm_id=rm, relationship_mngr=rm_name, rm_name=rm_name,
                       cif_creation_date=created, checker_dt_stamp=created,
                       per_dt_of_birth=date(1985, index, 1), per_sex='F' if index % 2 else 'M', kyc_details='VERIFIED',
                       risk_profile='Demo Review' if overdue else 'Demo Low', risk_rating='Demo Review' if overdue else 'Demo Low',
                       credit_rating=None, salary=income, other_income=0, mod_no=1, record_stat='O')
        for table in ('dtmas_cif_details', 'dtmas_cif_details_fcubs', 'dtmas_cif_details_fcubs_nbs'):
            add(table, **profile)
        if income is not None:
            domain['income'].append((cif, income, 'MWK', 'MONTHLY', AS_OF, True))
            add('sttm_cust_professional_fcubs', customer_no=cif, salary=income, other_income=0,
                ccy_pers_incexp='MWK', loan_payment=obligations, rent=80000, insurance=10000, other_expenses=30000)
        domain['obligations'].append((cif, emi, Decimal(obligations) - emi, 'MWK'))
        domain['expenses'].append((cif, 80000, 10000, 30000, 'MWK'))
        if income is not None:
            domain['scores'].append((cif, 710 - index * 30, 'FICTIONAL-DEMO-PROVIDER', 300, 850, AS_OF))
        account_types = [('S', 'MWK')] + ([('U', 'USD'), ('Y', 'MWK')] if index == 1 else [])
        for number, (kind, currency) in enumerate(account_types, 1):
            account = f'DEMO-AC-{index:03}-{number:02}'
            status = 'Dormant' if index == 4 else 'Frozen' if index == 5 else 'Active'
            domain['accounts'].append((account, cif, branch, currency, kind, status))
            product = {'S': 'Synthetic Savings', 'U': 'Synthetic Current', 'Y': 'Synthetic Term Deposit'}[kind]
            add('tvmas_account_products', account_no=account, cust_no=cif, product=product, product_code=kind,
                product_category='DEPOSIT', module='CASA', currency=currency, branch_code=branch,
                open_date=created, account_status=status)
            for snapshot in snapshots:
                if snapshot < created:
                    continue
                balance = Decimal(1000 if currency == 'USD' else 300000 + index * 10000) + snapshot.month * 100
                local = balance * 1500 if currency == 'USD' else balance
                add('tvmas_cas_details', cif_acc_num=account, cif_no=cif, acc_branch_code=branch, acc_ccy=currency,
                    acc_type=kind, exec_date=snapshot, acc_current_bal_acy=balance, acc_current_bal_lcy=local,
                    acc_dormant_stat='Y' if status == 'Dormant' else 'N', acc_frozen_stat='Y' if status == 'Frozen' else 'N',
                    record_stat='O', accr_cr_int=100, credit_interest=200, accr_dr_int=20, debit_interest=30)
                add('tvmas_cas_count_det', cif_acc_num=account, cif_no=cif, acc_branch_code=branch, exec_date=snapshot,
                    ac_type={'S': 'Savings Account', 'U': 'Demand Account', 'Y': 'TD Account'}[kind], lcy_bal=local)
            for month in range(1, 13):
                stamp = date(2025, month, 15)
                for direction, amount in [('C', 150000), ('D', 50000)]:
                    add('ftmas_atn_balance_fcubs', related_customer=cif, related_account=account, ac_no=account,
                        exec_date=stamp, drcr_ind=direction, lcy_amount=amount, txn_branch=branch, ac_branch=branch,
                        ac_ccy=currency, cust_gl='A', module='CL', trn_ref_no=f'DEMO-TXN-{index}-{number}-{month}-{direction}')
                add('tvmas_transaction_channel', cust_no=cif, access_channel='DEMO_MOBILE', debit_ac_no=account,
                    transfer_amt=1000, transfer_ccy=currency, trn_ref_no=f'DEMO-CHANNEL-{index}-{number}-{month}', trn_dt=stamp)
        account = f'DEMO-AC-{index:03}-01'
        add('ftmas_ft_fund_transfer_fcubs', customer_no=cif, txn_ref_no=900000 + index, txn_branch=branch,
            transfer_ccy='USD', transfer_amt=100, network_code='XCROSS_TRANSFER', exec_date=AS_OF)
        domain['loans'].append((loan, cif, branch, principal, 'MWK', 12, 48, date(2025, 1, 1), 'A'))
        add('tvmas_account_products_loans', account_no=loan, cust_no=cif, product='Synthetic Personal Loan',
            product_category='PERSONAL_LOAN', currency='MWK', open_date=date(2025, 1, 1), account_status='A', branch_code=branch)
        add('cltb_account_master_fcubs', account_number=loan, customer_id=cif, currency='MWK', applicant_income=income,
            emi_amount=emi, emi_freq=1, emi_freq_unit='M', account_status='A', auth_stat='A', product_category=segment)
        for snapshot in snapshots:
            if snapshot < date(2025, 1, 1):
                continue
            add('tvmas_cl_details', lon_acc_no=loan, cif_id=cif, ccy_code='MWK', lon_status='A', branch_code=branch,
                exec_date=snapshot, booked_date=date(2025, 1, 1), product_cat=segment, lon_dis_amt=principal, lon_financed_amt=principal,
                total_outstanding=principal - 10000 * snapshot.month + 1000, principal_outstanding=principal - 10000 * snapshot.month,
                lon_pro_out=principal - 10000 * snapshot.month,
                interest_outstanding=1000, od_days=overdue, no_of_missed_schdl=4 if overdue == 120 else 0,
                total_arr=120000 if overdue == 120 else 0, principal_arr=100000 if overdue == 120 else 0,
                interest_arr=20000 if overdue == 120 else 0, lon_pri_arr=100000 if overdue == 120 else 0,
                lon_int_arr=20000 if overdue == 120 else 0, lon_penalty_arr=0, lon_others_arr=0,
                emi_amt=emi, frequency=1, unit='M')
        for month in range(1, 13):
            due = date(2025, month, 15)
            paid = not (index == 5 and month >= 9)
            domain['schedules'].append((loan, due, emi, 'PAID' if paid else 'OVERDUE'))
            if paid:
                domain['payments'].append((loan, due, due, emi))
                add('cltb_amount_paid_fcubs', account_number=loan, paid_date=due, amount_paid=emi, due_date=due, exec_date=due)
        add('dtmas_elcm_facility_fcubs', cif_id=cif, liab_no=f'DEMO-LIAB-{index}')
        add('ftmas_elcm_facility_fcubs', liab_no=f'DEMO-LIAB-{index}', limit_amt=2000000, limit_utilisation=500000, exec_date=AS_OF)
        for month in range(1, 13):
            add('ftmas_atn_revenue_details_fcubs', related_customer=cif, exec_date=date(2025, month, 15),
                drcr_ind='C', lcy_amount=500, ac_no='DEMO-GL-FEE')
    for code, category, direction in [('DEMO-GL-FEE', 'NON FUNDED INCOME', 'INCOME'), ('DEMO-GL-INT', 'INTEREST INCOME', 'INCOME'), ('DEMO-GL-COST', 'OPERATING COST', 'EXPENSE')]:
        add('siastm_rep_maint_detail', gl_code=code, caption_2=category, caption_3=direction, rep_id='PROFIT_AND_LOSS')
        for branch, _ in branches:
            for snapshot in snapshots:
                amount = 100000 if direction == 'INCOME' else 30000
                add('tvmas_gl_det', gl_code=code, exec_date=snapshot, branch_code=branch, currency_code='MWK', leaf='Y',
                    close_cr_lcy=amount if direction == 'INCOME' else 0, close_dr_lcy=amount if direction == 'EXPENSE' else 0,
                    cr_mov_lcy=amount if direction == 'INCOME' else 0, dr_mov_lcy=amount if direction == 'EXPENSE' else 0)
                add('vw_gl_bal', gl_code=code, branch_code=branch, exec_date=snapshot, balance=amount, category='FEES AND COMMISSIONS' if code == 'DEMO-GL-FEE' else category)
    add('nim_report', report_date=AS_OF, interest_income=120000, interest_expense=20000, average_earning_assets=2000000)
    add('tvmas_ld_deposit', counterparty='DEMO-CIF-001', exec_date=AS_OF, lcy_amount=100000)
    return columns, rows, domain, branches


def seed_demo(reset=False):
    columns, rows, domain, branches = fixtures()
    with psycopg.connect(settings.postgres_dsn) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(36020261224)')
        exists = conn.execute('SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname=%s)', (SCHEMA,)).fetchone()[0]
        if exists and not reset:
            raise RuntimeError('Demo already exists. Use --reset to replace only demo_reporting.')
        if exists:
            conn.execute('DROP SCHEMA demo_reporting CASCADE')
        conn.execute('CREATE SCHEMA demo_reporting')
        for table, definitions in columns.items():
            conn.execute(sql.SQL('CREATE TABLE demo_reporting.{} ({})').format(sql.Identifier(table), sql.SQL(',').join(
                sql.SQL('{} {}').format(sql.Identifier(name), sql.SQL(kind)) for name, kind in definitions.items())))
            for row in rows[table]:
                conn.execute(sql.SQL('INSERT INTO demo_reporting.{} ({}) VALUES ({})').format(
                    sql.Identifier(table), sql.SQL(',').join(map(sql.Identifier, row)), sql.SQL(',').join(sql.Placeholder() for _ in row)), tuple(row.values()))
        domain_sql = '''
        CREATE TABLE demo_reporting.demo_branches(branch_code text PRIMARY KEY,branch_name text NOT NULL);
        CREATE TABLE demo_reporting.demo_rms(rm_id text PRIMARY KEY,rm_name text NOT NULL);
        CREATE TABLE demo_reporting.demo_customers(cif text PRIMARY KEY,customer_name text NOT NULL,branch_code text REFERENCES demo_reporting.demo_branches,rm_id text REFERENCES demo_reporting.demo_rms,segment text);
        CREATE TABLE demo_reporting.demo_accounts(account_no text PRIMARY KEY,cif text REFERENCES demo_reporting.demo_customers,branch_code text REFERENCES demo_reporting.demo_branches,currency text,product_type text,status text);
        CREATE TABLE demo_reporting.demo_loans(loan_no text PRIMARY KEY,cif text REFERENCES demo_reporting.demo_customers,branch_code text REFERENCES demo_reporting.demo_branches,principal numeric,currency text,annual_rate numeric,tenure_months integer,booked_date date,status text);
        CREATE TABLE demo_reporting.demo_income(cif text PRIMARY KEY REFERENCES demo_reporting.demo_customers,amount numeric,currency text,frequency text,as_of_date date,synthetically_verified boolean);
        CREATE TABLE demo_reporting.demo_obligations(cif text PRIMARY KEY REFERENCES demo_reporting.demo_customers,bank_monthly numeric,external_monthly numeric,currency text);
        CREATE TABLE demo_reporting.demo_expenses(cif text PRIMARY KEY REFERENCES demo_reporting.demo_customers,rent numeric,insurance numeric,other_expenses numeric,currency text);
        CREATE TABLE demo_reporting.demo_schedules(loan_no text REFERENCES demo_reporting.demo_loans,due_date date,amount_due numeric,status text,PRIMARY KEY(loan_no,due_date));
        CREATE TABLE demo_reporting.demo_payments(loan_no text,due_date date,paid_date date,amount_paid numeric,FOREIGN KEY(loan_no,due_date) REFERENCES demo_reporting.demo_schedules);
        CREATE TABLE demo_reporting.demo_scores(cif text PRIMARY KEY REFERENCES demo_reporting.demo_customers,score integer,provider text,scale_min integer,scale_max integer,assessment_date date);
        CREATE TABLE demo_reporting.demo_scenarios(cif text PRIMARY KEY REFERENCES demo_reporting.demo_customers,scenario text,expected_affordability_status text,monthly_income numeric,monthly_obligations numeric,principal numeric,annual_rate numeric,tenure_months integer);
        CREATE TABLE demo_reporting.demo_policies(policy_id text PRIMARY KEY,mode text,warning_foir numeric,maximum_foir numeric,automatic_approval boolean CHECK(automatic_approval=false));
        '''
        conn.execute(domain_sql)
        datasets = {'branches': branches, 'rms': [('DEMO-RM-01', 'Demo Manager One'), ('DEMO-RM-02', 'Demo Manager Two')], **domain}
        for table, values in datasets.items():
            for row in values:
                conn.execute(sql.SQL('INSERT INTO demo_reporting.{} VALUES ({})').format(sql.Identifier('demo_' + table), sql.SQL(',').join(sql.Placeholder() for _ in row)), row)
        conn.execute("INSERT INTO demo_reporting.demo_policies VALUES ('DEMO-PERSONAL-LOAN-001','SYNTHETIC_DEMONSTRATION',40,60,false)")
        manifest = {name.upper(): {'rows': len(rows[name]), 'columns': list(definitions)} for name, definitions in columns.items()}
        conn.execute('CREATE TABLE demo_reporting.__snapshot(run_id text PRIMARY KEY,source_snapshot_at timestamptz,imported_at timestamptz,manifest jsonb,data_schema text,catalog_hash text,synthetic boolean NOT NULL CHECK(synthetic))')
        conn.execute('INSERT INTO demo_reporting.__snapshot VALUES (%s,%s,%s,%s,%s,%s,true)', ('SYNTHETIC-DEMO-V1', datetime(2025,12,31,tzinfo=UTC),datetime.now(UTC),json.dumps(manifest),SCHEMA,catalog_fingerprint()))
    print(f'SYNTHETIC DEMO ONLY: created {len(columns)} compatible reporting tables and 13 linked domain tables in demo_reporting.', flush=True)


def verify_demo():
    params = {**reporting_params(AS_OF, 'DEMO-CIF-001'), 'account_no': 'DEMO-AC-001-01', 'branch_code': 'D01'}
    empty = []
    with psycopg.connect(settings.postgres_dsn) as conn:
        conn.execute('SET TRANSACTION READ ONLY')
        for name, spec in APPROVED_QUERY_REGISTRY.items():
            result = conn.execute(postgres_sql(spec.sql, SCHEMA), {key: params[key] for key in spec.required_params}).fetchmany(spec.max_rows)
            if not result and 'cust_no' in spec.required_params:
                for index in range(2, 6):
                    alternative = {**params, 'cust_no': f'DEMO-CIF-{index:03}'}
                    result = conn.execute(postgres_sql(spec.sql, SCHEMA), {key: alternative[key] for key in spec.required_params}).fetchmany(spec.max_rows)
                    if result:
                        break
            print(f'{name}: {len(result)} synthetic rows', flush=True)
            if not result:
                empty.append(name)
        for row in conn.execute('SELECT monthly_income,monthly_obligations,principal,annual_rate,tenure_months,expected_affordability_status FROM demo_reporting.demo_scenarios'):
            assert assess_with_policy(*row[:5])['status'] == row[5]
    if empty:
        raise AssertionError('Demo report fixtures missing: ' + ', '.join(empty))
    print('All approved reports populated; all five affordability scenarios match expected statuses.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reset', action='store_true')
    parser.add_argument('--verify', action='store_true')
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    if not args.verify_only:
        seed_demo(args.reset)
    if args.verify or args.verify_only:
        verify_demo()
