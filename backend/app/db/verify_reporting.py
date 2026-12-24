"""Compare each approved report on Oracle and its PostgreSQL snapshot, without exporting customer rows."""
import argparse
import json
from datetime import date, datetime
from decimal import Decimal

from app.services.banking_metrics import reporting_params
from app.services.oracle_service import _serialize_value, get_thin_pool
from app.services.query_registry import APPROVED_QUERY_REGISTRY
from app.services.reporting_store import execute_snapshot_query


def canonical(rows):
    def value(item):
        if isinstance(item, (datetime, date)):
            return item.isoformat().removesuffix('T00:00:00')
        if isinstance(item, (Decimal, float, int)) and not isinstance(item, bool):
            return 'NUMBER:' + format(Decimal(str(item)).quantize(Decimal('0.000001')).normalize(), 'f')
        return item
    return sorted(json.dumps({key: value(item) for key, item in row.items()}, sort_keys=True) for row in rows)


def verify(customer, account, as_of, rm_id, branch_code):
    params = {**reporting_params(as_of, customer), 'account_no': account, 'branch_code': branch_code, 'rm_id': rm_id}
    failures = []
    with get_thin_pool().acquire() as source:
        source.call_timeout = 120000
        source.cursor().execute('SET TRANSACTION READ ONLY')
        for name, spec in APPROVED_QUERY_REGISTRY.items():
            bound = {key: params[key] for key in spec.required_params}
            try:
                with source.cursor() as cursor:
                    cursor.execute(spec.sql, bound)
                    columns = [col.name.lower() for col in cursor.description]
                    oracle_rows = [{key: _serialize_value(item) for key, item in zip(columns, row, strict=True)} for row in cursor.fetchmany(spec.max_rows)]
                local_rows = execute_snapshot_query(spec.sql, bound, 120000, spec.max_rows)
                local_rows = [{key: _serialize_value(item) for key, item in row.items()} for row in local_rows]
                if canonical(oracle_rows) != canonical(local_rows):
                    failures.append(name)
                    print(f'{name}: DIFFERENT; Oracle rows={len(oracle_rows)}, local rows={len(local_rows)}', flush=True)
                else:
                    print(f'{name}: equivalent; rows={len(local_rows)}', flush=True)
            except Exception as exc:
                failures.append(name)
                print(f'{name}: ERROR {type(exc).__name__}: {str(exc).splitlines()[0]}', flush=True)
        source.rollback()
    print(f'{len(APPROVED_QUERY_REGISTRY) - len(failures)}/{len(APPROVED_QUERY_REGISTRY)} approved reports equivalent', flush=True)
    return failures


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--customer', required=True)
    parser.add_argument('--account', required=True)
    parser.add_argument('--as-of-date', type=date.fromisoformat, required=True)
    parser.add_argument('--rm-id', required=True)
    parser.add_argument('--branch-code', required=True)
    args = parser.parse_args()
    raise SystemExit(bool(verify(args.customer, args.account, args.as_of_date, args.rm_id, args.branch_code)))
