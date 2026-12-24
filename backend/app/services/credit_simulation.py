"""Explicit hypothetical inputs only; never infer verified customer data."""
import re
from decimal import Decimal

from .credit_policy import assess_with_policy

NUMBER = r'(-?\d+(?:,\d{3})*(?:\.\d+)?)(?![\d.]|,\d)\s*(million|thousand|m\b|k\b)?(?![\w.]|,\d)'
PATTERNS = {
    'monthly_income': r'monthly income\s*(?:is|=|:)?\s*(?:MWK\s*)?' + NUMBER,
    'existing_obligations': r'existing monthly (?:repayments|obligations)\s*(?:are|is|=|:)?\s*(?:MWK\s*)?' + NUMBER,
    'loan_amount': r'(?:loan amount\s*(?:is|=|:)?\s*(?:MWK\s*)?' + NUMBER + r')',
    'annual_rate': r'(?:annual (?:interest )?rate\s*(?:is|=|:)?\s*|\bat\s+)(-?\d+(?:\.\d+)?)\s*%',
    'tenure_months': r'(?:tenure\s*(?:is|=|:)?\s*|\bfor\s+)(-?\d+(?:\.\d+)?)\s*months\b',
}

START = re.compile(r'\s*(?:simulate\b|assume\b|hypothetical\b)', re.I)
FOLLOWUP = re.compile(r'\s*(?:what if (?:we )?|)(?:increase|decrease|change|extend|reduce|set) (?:the )?(tenure|annual rate|loan amount) to (-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(months|%|MWK)?[?.]?\s*', re.I)

def is_simulation_prompt(prompt):
    return bool(START.match(prompt) or FOLLOWUP.fullmatch(prompt))

def extract_values(prompt):
    values = {}
    for key, pattern in PATTERNS.items():
        matches = list(re.finditer(pattern, prompt, re.I))
        if len(matches) != 1:
            continue
        m = matches[0]
        value = Decimal(m.group(1).replace(',', ''))
        suffix = (m.group(2) or '').lower() if len(m.groups()) > 1 else ''
        values[key] = value * {'million':1000000,'m':1000000,'thousand':1000,'k':1000}.get(suffix,1)
    return values

def simulation_assessment(prompt, history=None):
    if not is_simulation_prompt(prompt):
        return None
    if START.match(prompt):
        values = extract_values(prompt)
    else:
        values = {}
        # Only replay explicit hypothetical user inputs; never assistant or Oracle data.
        for turn in (history or [])[-20:]:
            if turn.get('role') != 'user':
                continue
            text = turn.get('content', '')
            if START.match(text):
                values = extract_values(text) if not foreign_currency(text) else {}
            elif FOLLOWUP.fullmatch(text) and values:
                values = apply_change(values, text)
            else:
                values = {}
        if values:
            values = apply_change(values, prompt)
    result = assess_with_policy(**{key: values.get(key) for key in PATTERNS})
    if foreign_currency(prompt):
        values = {}
        result = {**assess_with_policy(None, None, None, None, None), 'status': 'INVALID_INPUT', 'flags': ['UNSUPPORTED_CURRENCY']}
    result.update(source_mode='HYPOTHETICAL', inputs={key: float(value) for key, value in values.items() if abs(value) <= Decimal('1e15')}, evidence=[], flags=result.get('flags', []))
    return result


def simulation_reply(prompt, history=None):
    result = simulation_assessment(prompt, history)
    if result is None:
        return None
    return 'Hypothetical MWK simulation — user-entered inputs; configured FOIR policy.\n\nStatus: ' + result['status'] + '\n\nNo loan approval. Authorized human review required.'


def foreign_currency(text):
    codes = re.findall(r'\b([a-z]{3})\s+-?\d|\d\s+([a-z]{3})\b', text, re.I)
    if any((before or after).upper() not in {'MWK', 'FOR', 'ARE', 'THE', 'AND', 'PER', 'SET'} for before, after in codes):
        return True
    return bool(re.search(r'\b(?:USD|EUR|GBP|ZAR|INR|KES|NGN|AUD|CAD|JPY|CNY|CHF|ZMW|BWP|TZS|UGX)\b|[$€£₹]', text, re.I))

def apply_change(values, text):
    match = FOLLOWUP.fullmatch(text)
    field, number, unit = match.groups()
    key, expected = {'tenure': ('tenure_months', 'months'), 'annual rate': ('annual_rate', '%'), 'loan amount': ('loan_amount', 'mwk')}[field.lower()]
    if (unit or '').lower() != expected:
        return {}
    return {**values, key: Decimal(number.replace(',', ''))}
