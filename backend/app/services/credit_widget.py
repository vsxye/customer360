"""Live Oracle credit evidence and affordability assessment with full provenance."""
from decimal import Decimal
from math import isfinite

from .credit_policy import assess_with_policy, load_credit_policy
from .credit_simulation import simulation_assessment
from .customer_repository import fetch_credit_evidence

_UNIT_DIVISORS = {
    'M': Decimal('1'),
    'B': Decimal('1'),  # Verified in TVMAS_CL_DETAILS against rate/tenor/financed amount (monthly schedule).
    'Q': Decimal('3'),
    'H': Decimal('6'),
    'Y': Decimal('12'),
}


def _finite_number(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if isfinite(num) else None


def _extract_income(evidence: dict) -> tuple[float | None, str | None, list[str], float | None]:
    """Select the first valid positive MWK recorded income across live Oracle tables."""
    flags: list[str] = []
    living_costs: float | None = None

    for row in evidence.get('income') or []:
        ccy = str(row.get('ccy_pers_incexp') or 'MWK').strip().upper()
        costs = sum(
            v for v in (
                _finite_number(row.get('rent')),
                _finite_number(row.get('insurance')),
                _finite_number(row.get('other_expenses')),
            ) if v is not None and v > 0
        )
        if costs > 0 and ccy == 'MWK':
            living_costs = round(costs, 2)
        sal = _finite_number(row.get('salary'))
        oth = _finite_number(row.get('other_income'))
        total = (sal if sal and sal > 10 else 0.0) + (oth if oth and oth > 10 else 0.0)
        if total > 0:
            if ccy == 'MWK':
                return round(total, 2), 'STTM_CUST_PROFESSIONAL_FCUBS', flags, living_costs
            flags.append(f'INCOME_CURRENCY_MISMATCH_{ccy}')
        elif (sal is not None and 0 < sal <= 10) or (oth is not None and 0 < oth <= 10):
            flags.append('PLACEHOLDER_INCOME_IGNORED')

    for key, label in (
        ('profile_income', 'dtmas_cif_details_fcubs'),
        ('nbs_income', 'dtmas_cif_details_fcubs_nbs'),
    ):
        for row in evidence.get(key) or []:
            sal = _finite_number(row.get('salary'))
            oth = _finite_number(row.get('other_income'))
            total = (sal if sal and sal > 10 else 0.0) + (oth if oth and oth > 10 else 0.0)
            if total > 0:
                return round(total, 2), label, flags, living_costs
            if (sal is not None and 0 < sal <= 10) or (oth is not None and 0 < oth <= 10):
                if 'PLACEHOLDER_INCOME_IGNORED' not in flags:
                    flags.append('PLACEHOLDER_INCOME_IGNORED')

    app_incomes = []
    for row in evidence.get('application_income') or []:
        ccy = str(row.get('loan_currency') or '').strip().upper()
        inc = _finite_number(row.get('applicant_income'))
        if inc and inc > 10 and ccy == 'MWK':
            app_incomes.append(inc)
    if app_incomes:
        return round(max(app_incomes), 2), 'cltb_account_master_fcubs', flags, living_costs

    return None, None, flags, living_costs


def _monthly_emi_from_row(row: dict) -> tuple[Decimal | None, str | None]:
    raw_emi = _finite_number(row.get('emi_amt'))
    if raw_emi is None or raw_emi <= 0:
        return None, None
    unit = str(row.get('unit') or 'M').strip().upper()
    freq = _finite_number(row.get('frequency'))
    freq_dec = Decimal(str(freq)) if freq and freq > 0 else Decimal('1')
    emi = Decimal(str(raw_emi))
    if unit == 'W':
        return emi * Decimal('52') / (Decimal('12') * freq_dec), None
    divisor = _UNIT_DIVISORS.get(unit)
    if divisor is None:
        return None, 'UNSUPPORTED_EMI_FREQUENCY'
    return emi / (divisor * freq_dec), None


def _extract_obligations(evidence: dict) -> tuple[float | None, int, str | None, list[str]]:
    """Sum active MWK monthly loan instalments from TVMAS_CL_DETAILS."""
    loans = evidence.get('loans') or []
    flags: list[str] = []
    if not loans:
        return None, 0, None, flags

    total = Decimal('0')
    active_count = 0
    for row in loans:
        status = str(row.get('lon_status') or '').strip().upper()
        if status == 'L':
            continue
        active_count += 1
        ccy = str(row.get('ccy_code') or 'MWK').strip().upper()
        if ccy != 'MWK':
            if 'NON_MWK_LOAN_EXCLUDED' not in flags:
                flags.append('NON_MWK_LOAN_EXCLUDED')
            continue
        monthly, err = _monthly_emi_from_row(row)
        if err and err not in flags:
            flags.append(err)
        elif monthly is not None:
            total += monthly

    if active_count == 0:
        return 0.0, 0, 'TVMAS_CL_DETAILS (no active loans)', flags
    return round(float(total), 2), active_count, f'TVMAS_CL_DETAILS ({active_count} active MWK loan(s))', flags


def _compute_live_metrics(
    monthly_income: float | None,
    existing_obligations: float | None,
    limit: float,
    warning: float,
    has_overdue: bool,
) -> dict:
    """Compute real live FOIR, headroom, stress, and residual metrics when Oracle supplies values."""
    metrics: dict = {
        'monthly_income': monthly_income,
        'existing_obligations': existing_obligations,
        'proposed_emi': None,
        'current_foir': None,
        'projected_foir': None,
        'stress_foir_20_percent_income_drop': None,
        'maximum_additional_emi': None,
        'maximum_affordable_principal': None,
        'residual_income_before_living_costs': None,
    }
    flags: list[str] = []

    if monthly_income is not None and monthly_income > 0 and existing_obligations is not None and existing_obligations >= 0:
        income = Decimal(str(monthly_income))
        obligations = Decimal(str(existing_obligations))
        lim = Decimal(str(limit))
        warn = Decimal(str(warning))
        current_foir = obligations / income * Decimal('100')
        max_obligations = income * lim / Decimal('100')
        additional_emi = max(Decimal('0'), max_obligations - obligations)
        residual = income - obligations
        stress_foir = obligations / (income * Decimal('0.80')) * Decimal('100')

        metrics.update(
            current_foir=round(float(current_foir), 2),
            stress_foir_20_percent_income_drop=round(float(stress_foir), 2),
            maximum_additional_emi=round(float(additional_emi), 2),
            residual_income_before_living_costs=round(float(residual), 2),
        )
        if current_foir > lim:
            status = 'POLICY_BREACH'
            flags.append('FOIR_LIMIT_EXCEEDED')
        elif current_foir > warn:
            status = 'REVIEW_REQUIRED'
            flags.append('HIGH_DEBT_BURDEN')
        else:
            status = 'OBSERVED_WITHIN_LIMIT'
        if stress_foir > lim:
            flags.append('INCOME_STRESS_LIMIT_EXCEEDED')
            if status == 'OBSERVED_WITHIN_LIMIT':
                status = 'REVIEW_REQUIRED'
        if has_overdue:
            flags.append('OVERDUE_OR_ARREARS_OBSERVED')
            if status == 'OBSERVED_WITHIN_LIMIT':
                status = 'REVIEW_REQUIRED'
        metrics['status'] = status
        metrics['extra_flags'] = flags
        return metrics

    metrics['status'] = 'INSUFFICIENT_DATA'
    metrics['extra_flags'] = flags
    return metrics


def credit_widget_assessment(prompt, history, cust_no, as_of_date):
    result = simulation_assessment(prompt, history)
    if result is None:
        policy = load_credit_policy()
        limit = float(policy['affordability']['maximum_foir'])
        warning = float(policy['affordability']['warning_foir'])
        result = assess_with_policy(None, None, None, None, None)
        evidence = (
            fetch_credit_evidence(cust_no, as_of_date)
            if cust_no
            else {'income': [], 'loans': [], 'flags': ['LIVE_EVIDENCE_UNAVAILABLE']}
        )

        monthly_income, income_source, inc_flags, living_costs = _extract_income(evidence)
        existing_obligations, active_loan_count, obligation_source, loan_flags = _extract_obligations(evidence)
        overdue_days = [
            row['od_days']
            for row in evidence['loans']
            if type(row.get('od_days')) in (int, float) and isfinite(row['od_days'])
        ]
        has_overdue = any(days > 0 for days in overdue_days) or any(
            (_finite_number(row.get('total_arr')) or 0) > 0 for row in evidence['loans']
        )

        live = _compute_live_metrics(monthly_income, existing_obligations, limit, warning, has_overdue)
        missing = []
        if monthly_income is None:
            missing.append('monthly_income')
        if existing_obligations is None:
            missing.append('existing_obligations')
        missing.extend(['proposed_loan_amount', 'annual_rate', 'tenure_months'])
        if monthly_income is None or existing_obligations is None:
            missing = list(dict.fromkeys(
                missing + [key for key, required in policy['requirements'].items() if required and key != 'human_review']
            ))

        inputs: dict[str, float] = {}
        if monthly_income is not None:
            inputs['monthly_income'] = monthly_income
        if existing_obligations is not None:
            inputs['existing_obligations'] = existing_obligations

        result.update(
            status=live['status'],
            source_mode=(
                ('LOCAL_SNAPSHOT' if evidence.get('source') == 'postgres-snapshot' else 'LIVE_EVIDENCE')
                if cust_no
                else 'UNAVAILABLE'
            ),
            snapshot_at=evidence.get('snapshot_at'),
            policy_id=policy['policy_id'],
            policy_version=policy['policy_version'],
            policy_mode=policy['policy_mode'],
            currency=policy['currency'],
            foir_limit=limit,
            warning_foir=warning,
            monthly_income=live['monthly_income'],
            existing_obligations=live['existing_obligations'],
            proposed_emi=live['proposed_emi'],
            current_foir=live['current_foir'],
            projected_foir=live['projected_foir'],
            stress_foir_20_percent_income_drop=live['stress_foir_20_percent_income_drop'],
            maximum_additional_emi=live['maximum_additional_emi'],
            maximum_affordable_principal=live['maximum_affordable_principal'],
            residual_income_before_living_costs=live['residual_income_before_living_costs'],
            income_source=income_source,
            obligation_source=obligation_source,
            active_loan_count=active_loan_count,
            recorded_living_costs=living_costs,
            inputs=inputs,
            missing_fields=missing,
            flags=list(dict.fromkeys(
                evidence['flags'] + inc_flags + loan_flags + live['extra_flags']
                + ['EXTERNAL_LIABILITIES_REQUIRE_VERIFICATION']
            )),
            evidence=[
                {'source': 'CREDIT_RECORDED_INCOME', 'records': len(evidence.get('income', [])), 'as_of_date': None, 'verified': False,
                 'observations': [{key: row.get(key) for key in ('salary', 'other_income', 'ccy_pers_incexp', 'loan_payment', 'rent', 'insurance', 'other_expenses')} for row in evidence.get('income', [])]},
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
    currency = result['currency']
    status = result['status']

    if result['source_mode'] == 'HYPOTHETICAL':
        if status == 'INSUFFICIENT_DATA':
            paragraphs = ['The hypothetical scenario is incomplete. Supply one unambiguous value for each required input; no affordability conclusion is available.']
        elif status == 'INVALID_INPUT':
            paragraphs = ['The hypothetical scenario could not be calculated. Use unambiguous MWK amounts, positive income and principal, non-negative obligations and annual rate, and a whole-month tenure from 1 to 600. Currency conversion is not supported.']
        else:
            verdict = {
                'POLICY_BREACH': 'The proposed borrowing exceeds the configured affordability limit.',
                'REVIEW_REQUIRED': 'The scenario needs review because the debt burden or income stress exceeds a configured threshold.',
                'AFFORDABILITY_CHECK_PASSED': 'The scenario is within the configured affordability thresholds. This does not establish creditworthiness or loan eligibility.',
            }[status]
            paragraphs = ['Hypothetical scenario using entered inputs. ' + verdict]
            paragraphs.append(
                f"The proposed EMI is {currency} {result['proposed_emi']:,.2f}. "
                f"Monthly income is {currency} {result['monthly_income']:,.2f}, with existing repayments of {currency} {result['existing_obligations']:,.2f}. "
                f"FOIR rises from {result['current_foir']:,.2f}% to {result['projected_foir']:,.2f}% "
                f"against a {result['foir_limit']:g}% maximum ({result['warning_foir']:g}% warning). "
                f"With a 20% income reduction, FOIR would be {result['stress_foir_20_percent_income_drop']:,.2f}%."
            )
            paragraphs.append(
                f"Under this configured FOIR limit, additional monthly repayment capacity is {currency} {result['maximum_additional_emi']:,.2f}, "
                f"equivalent to a maximum principal of {currency} {result['maximum_affordable_principal']:,.2f} at the entered rate and tenure. "
                f"Residual income before living costs is {currency} {result['residual_income_before_living_costs']:,.2f}. "
                'These figures exclude fees and living expenses; they are not a lending recommendation.'
            )
        paragraphs.append('No loan approval. Authorized human review required.')
        return '\n\n'.join(paragraphs)

    if result['source_mode'] == 'UNAVAILABLE':
        return 'Live credit evidence is unavailable without customer context.\n\nNo loan approval. Authorized human review required.'

    paragraphs: list[str] = []
    inc = result.get('monthly_income')
    obl = result.get('existing_obligations')
    inc_src = result.get('income_source')
    obl_src = result.get('obligation_source')

    if inc is not None and obl is not None:
        lead = {
            'POLICY_BREACH': f"Live Oracle debt burden exceeds the configured {result['foir_limit']:g}% FOIR limit.",
            'REVIEW_REQUIRED': 'Live Oracle credit position is flagged for reviewer attention based on debt burden, income stress, or arrears.',
            'OBSERVED_WITHIN_LIMIT': f"Live Oracle debt burden is within the configured {result['warning_foir']:g}% warning / {result['foir_limit']:g}% maximum FOIR limits.",
        }.get(status, 'Live Oracle credit evidence retrieved.')
        paragraphs.append(lead)
        paragraphs.append(
            f"Recorded monthly income is {currency} {inc:,.2f} (from {inc_src}). "
            f"Active monthly loan obligations are {currency} {obl:,.2f} (from {obl_src}). "
            f"Current FOIR is {result['current_foir']:,.2f}%, and {result['stress_foir_20_percent_income_drop']:,.2f}% after a 20% income drop. "
            f"Maximum additional monthly EMI headroom under the {result['foir_limit']:g}% limit is {currency} {result['maximum_additional_emi']:,.2f}, "
            f"with {currency} {result['residual_income_before_living_costs']:,.2f} residual before living costs."
        )
        paragraphs.append(
            'Enter a proposed loan amount, interest rate, and tenure in the widget to calculate a new-loan EMI, projected FOIR, and maximum affordable principal. '
            'Verify income currency/frequency, living expenses, and external liabilities before any lending decision.'
        )
    else:
        paragraphs.append('Live Oracle evidence was retrieved, but one or more core affordability inputs are missing in Oracle for this customer.')
        details = []
        if inc is not None:
            details.append(f"Recorded monthly income: {currency} {inc:,.2f} (from {inc_src}).")
        else:
            details.append('No positive recorded salary or other income was found across Oracle income tables for this CIF.')
        if obl is not None:
            details.append(f"Active monthly loan obligations: {currency} {obl:,.2f} (from {obl_src}).")
        else:
            details.append('No active loan snapshot records were found for this date (this does not prove zero external debt).')
        paragraphs.append(' '.join(details))

    count = result.get('loan_snapshot_records', 0)
    if count:
        current_count = max(0, count - result['snapshot_overdue_records'] - result['snapshot_overdue_unknown_records'])
        paragraphs.append(
            f"As of {result['as_of_date']}, Oracle `TVMAS_CL_DETAILS` returned {count} loan record(s): "
            f"{current_count} with 0 days overdue, "
            f"{result['snapshot_overdue_records']} with positive days overdue and "
            f"{result['snapshot_overdue_unknown_records']} with unknown overdue days."
        )
    if result.get('loan_history_snapshot_records'):
        paragraphs.append(f"Also retrieved {result['loan_history_snapshot_records']} historical loan snapshot observation(s) YTD through {result['as_of_date']}.")
    if result.get('snapshot_at'):
        paragraphs.append('Source snapshot timestamp: ' + result['snapshot_at'])
    paragraphs.append('No loan approval. Authorized human review required.')
    return '\n\n'.join(paragraphs)
