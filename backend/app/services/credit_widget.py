"""Structured decision support; unverified snapshots never become underwriting inputs."""
from math import isfinite

from .credit_policy import assess_with_policy, load_credit_policy
from .credit_simulation import simulation_assessment
from .customer_repository import fetch_credit_evidence


def credit_widget_assessment(prompt, history, cust_no, as_of_date):
    result = simulation_assessment(prompt, history)
    if result is None:
        policy = load_credit_policy()
        result = assess_with_policy(None, None, None, None, None)
        evidence = fetch_credit_evidence(cust_no, as_of_date) if cust_no else {'income': [], 'loans': [], 'flags': ['LIVE_EVIDENCE_UNAVAILABLE']}
        overdue_days = [row['od_days'] for row in evidence['loans'] if type(row.get('od_days')) in (int, float) and isfinite(row['od_days'])]
        result.update(
            source_mode=('LOCAL_SNAPSHOT' if evidence.get('source') == 'postgres-snapshot' else 'LIVE_EVIDENCE') if cust_no else 'UNAVAILABLE',
            snapshot_at=evidence.get('snapshot_at'),
            inputs={},
            missing_fields=list(dict.fromkeys(result['missing_fields'] + [key for key, required in policy['requirements'].items() if required and key != 'human_review'])),
            flags=evidence['flags'] + ['INCOME_FREQUENCY_FRESHNESS_UNVERIFIED', 'OBLIGATIONS_COMPLETENESS_UNVERIFIED', 'SNAPSHOT_IS_NOT_REPAYMENT_HISTORY'],
            evidence=[
                {'source': 'CREDIT_RECORDED_INCOME', 'records': len(evidence['income']), 'as_of_date': None, 'verified': False,
                 'observations': [{key: row.get(key) for key in ('salary', 'other_income', 'ccy_pers_incexp', 'loan_payment', 'rent', 'insurance', 'other_expenses')} for row in evidence['income']]},
                {'source': 'CREDIT_LOAN_EVIDENCE', 'records': len(evidence['loans']), 'as_of_date': as_of_date, 'verified': False,
                 'observations': [{key: row.get(key) for key in ('lon_status', 'ccy_code', 'emi_amt', 'frequency', 'unit', 'total_outstanding', 'od_days', 'total_arr', 'no_of_missed_schdl')} for row in evidence['loans']]},
                {'source': 'CUSTOMER_CREDIT_HISTORY', 'records': len(evidence.get('history', [])), 'as_of_date': as_of_date, 'verified': False},
                {'source': 'CREDIT_PROFILE_INCOME', 'records': len(evidence.get('profile_income', [])), 'as_of_date': None, 'verified': False,
                 'observations': [{key: row.get(key) for key in ('salary', 'other_income')} for row in evidence.get('profile_income', [])]},
                {'source': 'CREDIT_NBS_PROFILE_INCOME', 'records': len(evidence.get('nbs_income', [])), 'as_of_date': None, 'verified': False,
                 'observations': [{key: row.get(key) for key in ('salary', 'other_income')} for row in evidence.get('nbs_income', [])]},
                {'source': 'CREDIT_APPLICATION_INCOME', 'records': len(evidence.get('application_income', [])), 'as_of_date': None, 'verified': False,
                 'observations': [{key: row.get(key) for key in ('applicant_income', 'loan_currency', 'emi_amount', 'emi_freq', 'emi_freq_unit', 'account_status', 'auth_stat')} for row in evidence.get('application_income', [])]},
            ],
            loan_snapshot_records=len(evidence['loans']),
            snapshot_overdue_records=sum(days > 0 for days in overdue_days),
            snapshot_overdue_unknown_records=len(evidence['loans']) - len(overdue_days),
            loan_history_snapshot_records=len(evidence.get('history', [])),
        )
    result['as_of_date'] = as_of_date
    result['explanation'] = credit_assessment_summary(result)
    return result


def credit_assessment_summary(result):
    if result['status'] == 'INSUFFICIENT_DATA':
        paragraphs = ['There is not enough verified information to determine whether this customer can afford another loan or repay it reliably. The assessment is incomplete; no lending decision has been made.']
        if result['source_mode'] in {'LIVE_EVIDENCE', 'LOCAL_SNAPSHOT'}:
            if result.get('snapshot_at'):
                paragraphs.append('Evidence is from the local PostgreSQL copy of Oracle, imported from source snapshot ' + result['snapshot_at'] + '. It is not a live Oracle lookup.')
            count = result['loan_snapshot_records']
            if count:
                paragraphs.append(
                    f"As of {result['as_of_date']}, the available loan snapshot contains {count} records: "
                    f"{result['snapshot_overdue_records']} with positive days overdue and "
                    f"{result['snapshot_overdue_unknown_records']} with unknown overdue days. "
                    'This snapshot does not establish a complete repayment history. Outstanding principal and past payments alone do not show monthly repayment capacity.'
                )
            else:
                paragraphs.append('No usable loan snapshot records were available. This does not establish that the customer has no debt.')
            if result['loan_history_snapshot_records']:
                paragraphs.append(f"The bank also returned {result['loan_history_snapshot_records']} historical loan snapshot observations from the start of the reporting year through {result['as_of_date']}. These can contain repeated observations of the same loan; they are available for review but do not by themselves verify every scheduled payment or external borrowing.")
            if result['flags']:
                paragraphs.append('Evidence issues: ' + ', '.join(flag.replace('_', ' ').lower() for flag in result['flags']) + '.')
            if any(item['records'] for item in result['evidence'] if item['source'] in {'CREDIT_RECORDED_INCOME', 'CREDIT_PROFILE_INCOME', 'CREDIT_NBS_PROFILE_INCOME', 'CREDIT_APPLICATION_INCOME'}):
                paragraphs.append('Recorded salary, other income and expense fields are shown under Evidence provenance in the widget. Their frequency, effective date and verification are not established, so they are excluded from verified monthly affordability inputs.')
        elif result['source_mode'] == 'HYPOTHETICAL':
            paragraphs[0] = 'The hypothetical scenario is incomplete. Supply one unambiguous value for each required input; no affordability conclusion is available.'
        else:
            paragraphs.append('Live credit evidence is unavailable in this workspace.')
        paragraphs.append('To assess affordability, obtain verified monthly income, all monthly repayments including external debts, repayment history, and the proposed loan amount, annual interest rate and tenure. Living expenses and the bank-approved product policy also need review.')
    elif result['status'] == 'INVALID_INPUT':
        paragraphs = ['The hypothetical scenario could not be calculated. Use unambiguous MWK amounts, positive income and principal, non-negative obligations and annual rate, and a whole-month tenure from 1 to 600. Currency conversion is not supported.']
    else:
        currency = result['currency']
        verdict = {
            'POLICY_BREACH': 'The proposed borrowing exceeds the demonstration affordability limit.',
            'REVIEW_REQUIRED': 'The scenario needs review because the debt burden or income stress exceeds a demonstration threshold.',
            'AFFORDABILITY_CHECK_PASSED': 'The scenario is within the demonstration affordability thresholds. This does not establish creditworthiness or loan eligibility.',
        }[result['status']]
        paragraphs = ['Hypothetical scenario using unverified inputs. ' + verdict]
        paragraphs.append(
            f"The proposed EMI is {currency} {result['proposed_emi']:,.2f}. "
            f"Monthly income is {currency} {result['monthly_income']:,.2f}, with existing repayments of {currency} {result['existing_obligations']:,.2f}. "
            f"FOIR rises from {result['current_foir']:,.2f}% to {result['projected_foir']:,.2f}% "
            f"against a {result['foir_limit']:g}% maximum ({result['warning_foir']:g}% warning). "
            f"With a 20% income reduction, FOIR would be {result['stress_foir_20_percent_income_drop']:,.2f}%."
        )
        paragraphs.append(
            f"Under this demonstration FOIR limit, additional monthly repayment capacity is {currency} {result['maximum_additional_emi']:,.2f}, "
            f"equivalent to a maximum principal of {currency} {result['maximum_affordable_principal']:,.2f} at the entered rate and tenure. "
            f"Residual income before living costs is {currency} {result['residual_income_before_living_costs']:,.2f}. "
            'These figures exclude fees and living expenses; they are not a lending recommendation.'
        )
    paragraphs.append('The Credit & Repayment Capacity widget shows the evidence gaps and supports a separate hypothetical simulation. No loan approval. Authorized human review required.')
    return '\n\n'.join(paragraphs)
