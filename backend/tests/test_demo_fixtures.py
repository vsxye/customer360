from app.db.import_reporting import required_objects
from app.db.seed_demo import fixtures
from app.services.credit_policy import assess_with_policy


def test_demo_covers_required_tables_and_has_only_synthetic_identities():
    columns, rows, domain, branches = fixtures()
    assert set(columns) == {table.lower() for table in required_objects()[0]}
    assert all(rows[table] for table in columns)
    assert len(domain['customers']) == 5 and len(domain['accounts']) == 7
    assert all(row[0].startswith('DEMO-CIF-') for row in domain['customers'])
    assert {'Retail', 'HNI', 'CIB'} == {row[4] for row in domain['customers']}
    assert len(branches) == 3
    assert sum(row[1] == 'DEMO-CIF-001' for row in domain['accounts']) == 3


def test_demo_relationships_and_expected_financial_scenarios():
    _, _, domain, _ = fixtures()
    customers = {row[0] for row in domain['customers']}
    loans = {row[0] for row in domain['loans']}
    assert all(row[1] in customers for row in domain['accounts'] + domain['loans'])
    assert all(row[0] in loans for row in domain['payments'] + domain['schedules'])
    for cif, _, expected, income, obligations, principal, rate, months in domain['scenarios']:
        assert assess_with_policy(income, obligations, principal, rate, months)['status'] == expected
        bank, external = next((row[1], row[2]) for row in domain['obligations'] if row[0] == cif)
        assert bank + external == obligations
    assert 'DEMO-CIF-003' not in {row[0] for row in domain['income']}
    assert len(domain['schedules']) - len(domain['payments']) == 4
