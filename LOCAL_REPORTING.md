# Staff access and local PostgreSQL reporting

**Release 2026.12.24.2 · Operations guide**

Choose the instructions that match the installed project. Each project has its own database, settings and staff records. Importing data does not grant anyone access.

| Installation | Entry point | Staff administration |
| --- | --- | --- |
| Windows or macOS workstation | [Workstation launcher](START-HERE.md) | One-shot `maintenance` service |
| Isolated Linux server | [Verified transfer kit](AIRGAP.md) | `python3 airgap.py staff` from the installation directory |
| Existing Windows installation using `docker-compose.yml` | Windows option **6** | `app.db.staff` in the existing backend container |

## Grants and identity

An authorised operator provisions each staff account. Give each employee only the approved customer scope and reporting desks. The staff password is separate from the source reader password. The private prompt accepts a non-blank printable password of 12 to 256 characters.

| Grant | Permitted scope |
| --- | --- |
| `analyst` with `--prompt-cif` | Customer 360 for specific customer identifiers. Repeat the flag once per permitted customer. |
| `customer_360_all` | All customer files. Use only with explicit authorisation. This grant and a list of individual customers are mutually exclusive. |
| `rm_reporting`, `ceo_reporting`, `cfo_reporting` | The corresponding relationship management, CEO or CFO desk. |
| `business_reporting`, `marketing_reporting`, `credit_reporting`, `agency_reporting` | Head of business, marketing, credit or agency banking respectively. |
| `bank_reporting` | All reporting desks. Customer files require a separate grant. |
| `private_profile` | Additional permission to request private fields for an authorised customer with a recorded purpose. |
| `admin` | Administrative checks, including model health and schema inspection. Reporting and customer access are granted separately. |

Repeat `--role` to combine permissions. **`set-access` replaces the full list of roles and customer grants.** Include every grant the employee should retain. Password resets, access changes and account disabling revoke existing sessions. Never put customer identifiers or passwords on the command line.

## Administer the workstation

The first run of option **7** prompts for staff creation when the staff table is empty. For later administration, start the existing workspace and run the relevant command from the original extracted folder. Use a trusted local Docker context and the matching `.laptop.local`. Replace the example usernames before running a command.

```sh
docker compose --project-name customer360-laptop --env-file .laptop.local -f compose.laptop.yml run --rm --no-deps --pull never maintenance /app/.venv/bin/python -m app.db.staff create credit_reader --role credit_reporting
```

For a customer-specific grant, enter the authorised customer identifier at the hidden prompt.

```sh
docker compose --project-name customer360-laptop --env-file .laptop.local -f compose.laptop.yml run --rm --no-deps --pull never maintenance /app/.venv/bin/python -m app.db.staff create customer_reader --role analyst --prompt-cif
```

The same command prefix through `app.db.staff` accepts `reset-password USERNAME`, `disable USERNAME`, `enable USERNAME` or `set-access USERNAME --role ROLE`. Check a permitted and a denied request after any grant change.

The workstation and isolated server use `workspace_user` for the web API. This restricted PostgreSQL role reads approved reporting data, supports sign-in, sessions, throttles and conversation history, and appends audit records. Separate maintenance tasks manage staff, imports, migrations and database grants. Docker administration is privileged access.

## Existing Windows and legacy Compose installations

Use this path only for an installation already tied to `docker-compose.yml`. Preserve the original Compose project name, volume mappings and private environment files. Back up the existing PostgreSQL database, application secrets and any retained identity storage before upgrading. Avoid volume removal commands. The current application uses PostgreSQL staff accounts. Check access separately when migrating from an earlier identity service.

Run one command from PowerShell in the existing project directory.

| Task | Command |
| --- | --- |
| Start with the existing configuration | `.\setup_and_run.bat -Source Legacy` |
| Explicitly refresh a configured Oracle snapshot | `.\setup_and_run.bat -Source Legacy -RefreshData` |
| Create a customer-scoped staff account after startup | `docker compose exec backend .venv/bin/python -m app.db.staff create customer_reader --role analyst --prompt-cif` |

The legacy launcher can write the Oracle DSN, user and password into `backend/.env`. Those settings can reach the backend container. Protect the root `.env`, `backend/.env`, the session key and Docker access accordingly. The legacy Compose file also uses its configured PostgreSQL account for the backend. For new deployments use the workstation or isolated server workflow with a separate restricted web role.

With `REPORTING_BACKEND=postgres` the launcher can reuse a compatible snapshot. Without an existing snapshot it needs an authorised source. The default legacy browser port is 3000. Use the address printed by the launcher if it selects a different port. The legacy project does not use the workstation's `.laptop.local` or its data volume.

## Check the reporting generation

In a signed-in staff session, `GET /api/reporting/status` identifies the current reporting source, generation and timestamps when available. Compare the relevant date, currency, branch definition and customer scope with the approved source. A saved conversation can still show older values after a refresh. Request a fresh report before relying on the latest figures.

See [import validation](IMPORT.md), [offline recovery](OFFLINE.md) and [security controls](SECURITY.md) for the operator checks before rollout.
