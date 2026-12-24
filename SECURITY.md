# Staff access and data protection

**Release 2026.12.24.2**

Use [workstation setup](START-HERE.md) for one authorised employee on a managed computer. Use the [disconnected bank deployment](AIRGAP.md) for shared access behind the bank's HTTPS proxy. The application supplies staff authentication and access controls. A bank security review, operational controls and acceptance testing are still required before processing customer records.

## Deployment boundaries

| Area | Workstation | Shared bank service |
|---|---|---|
| Browser | Loopback only, normally `http://127.0.0.1:3300`. Do not forward or share the port. | Bind the upstream to loopback, normally port 3200. Publish only the registered HTTPS origin through the approved reverse proxy. |
| Settings | The launcher creates `.laptop.local` with separate database owner, web login and session keys. | The installer generates a private `.airgap.env` for this host. Keep it accessible only to the deployment operator. |
| Source reader | Use option **8** to check Oracle, then **2** to import. Enter read-only credentials at the hidden prompts. | An operator runs `python3 airgap.py refresh` from the installed directory and enters the source credentials at the prompt. |
| Models | Search uses bundled local routing files. Lite and Full require staged weights or initial provisioning. The downloader runs on its own network. | The verified kit supplies local images and model weights. The installed inference service only joins the internal network. |

The private web API connects as `workspace_user`. PostgreSQL, Redis, the API and the model server have no published host ports in these profiles. The one-time importer needs access to the approved source. Restrict its network path to the intended endpoint and use the bank's approved encrypted database transport. Do not assume a private subnet provides encryption. Keep local Docker access restricted to trusted operators.

**Existing Windows installations only.** Option 6 and `docker-compose.yml` use the [legacy workflow](LOCAL_REPORTING.md). It can save Oracle credentials in plain text in `backend/.env`, passes settings into the backend and uses the configured PostgreSQL account for web and maintenance operations. The example environment contains development defaults. Do not use that configuration as a shared bank server. Prefer the private import workflow for new installations.

## Ten controls to verify

| Control | Behaviour to check |
|---|---|
| 1. Staff sign-in | Production and workstation startup require authentication and a deployment-specific session key of at least 32 characters. Unauthenticated health requests provide a status and release identifier only. |
| 2. Passwords | The staff utility stores password hashes. Wrong, unknown and disabled credentials receive the same denial. An operator creates the first named staff account. |
| 3. Sign-in limits | Login accepts up to 4 KiB of JSON. Database counters limit validly formed attempts to five per account and 50 per immediate source address in five minutes. A successful login resets the account counter and offsets its own source attempt. A proxy may make many staff share one address. Test this under expected load. |
| 4. Session revocation | A signed HttpOnly cookie refers to a server-side token digest. Production cookies require HTTPS. Logout revokes the session. Test a role change, disablement and password reset against an existing session. |
| 5. Session deadlines | Staff sessions expire after 15 minutes without a protected request or one hour from sign-in, whichever comes first. Status polling and unsent typing do not extend access. A protected request can renew the idle timer even when the operation later fails. |
| 6. Browser origin | Keep the frontend and API on the same origin. Preserve Host, Origin and Fetch Metadata at the proxy. Production accepts explicit HTTPS origins. Workstation access is restricted to loopback. Clients without browser metadata still need staff authentication. |
| 7. Response privacy | The API sets no-store, frame, MIME and referrer policies. The included web proxy restricts script and network sources, disables API buffering and excludes request targets from access logs. Review any additional proxy or monitoring system separately. |
| 8. Role and customer scope | Staff grants are checked on requests. A reporting desk does not automatically give access to all customers. Test both authorised and denied customers, another staff member's history and a revoked desk grant. See [staff provisioning](LOCAL_REPORTING.md). |
| 9. Private fields | Routine responses mask recognised identifiers and restrict profile fields. A private reveal requires the `private_profile` role, customer access, an approved purpose, a valid date, a matching source and a successful audit write. Check the audit reference without copying sensitive values. |
| 10. Database privileges | The web role reads approved report relations and the embedding catalogue, maintains sessions, throttles and history, and appends audit entries. Account provisioning, migrations and report writes use separate maintenance jobs. Verify grants after each refresh before reopening access. |

For manually provisioned web roles, the idle timer needs `UPDATE (expires_at)` on `public.staff_sessions` alongside the existing session privileges. Keep client and server clocks synchronised. Customer access is enforced by the application. A database administrator or anyone with Docker control can reach data beyond an individual staff member's grants.

## Protect records and credentials

- Store the application and its local settings outside shared or synchronised folders. Keep encrypted backups of the database and matching settings. Do not include environment files, dumps, model volumes, exported conversations or logs in a source archive.
- Never paste credentials, private keys or connection strings into chat, tickets or command arguments. Expanded Compose configuration and container inspection can contain passwords. If exposed, revoke or rotate the affected credentials and sessions and review access logs under the bank's incident procedure.
- Use approved retention and disposal rules for source copies, prior snapshots, conversations, audit records, caches and backups. Signing out locks the view. It does not erase server-side history. Free text can contain details that automated masking misses.
- Treat local inference and shared cache data as confidential. Shared Redis entries are limited to reviewed aggregate report shapes and keyed by source, generation, date, report and filters. Small groups may still identify customers. Retire previous workers and handle any older cache entries and backups under the retention policy. Avoid clearing unrelated applications' caches.
- Lock the device before leaving it. Suspended tabs may retain a visible screen until they resume. Pointer entry on the on-screen keyboard cannot prevent capture by a compromised browser, operating system or screen recorder.

## Acceptance checks

Run the supplied isolated checks in the project's backend test environment, from the `backend` directory.

```sh
python -m pytest -q tests/test_security_controls.py tests/test_private_profile.py tests/test_evidence_controls.py tests/test_aggregate_cache.py tests/test_windows_setup.py tests/test_mac_launcher.py tests/test_airgap.py
```

Launcher tests use command doubles where supported. Check skipped tests and repeat acceptance on the actual target hosts. Before enabling staff access, verify the kit digest through an independent channel, perform a restore rehearsal, confirm outbound network restrictions, test the real browser and proxy, and reconcile [the import](IMPORT.md) against bank-approved control totals. These checks do not certify the deployment.
