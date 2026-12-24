# Customer 360 on an isolated Linux server

**Release 2026.12.24.2 · Staff installation**

Build a transfer kit on a connected staging host. Verify it on the destination before loading images. The kit supplies the web app, API, PostgreSQL with pgvector, Redis, Ollama and the Full model profile. Provision staff and import the bank's approved reporting data on the destination.

## Prerequisites

- Use two Linux hosts with matching Docker CPU architectures, Python 3.11 or later, local Docker Engines and Docker Compose v2 supporting `--wait` and `--pull never`. Use a local Unix socket and an authorised Docker operator.
- On staging, allow access to the approved image registries, dependency sources and Ollama model registry. Use a clean source release. Reserve capacity for temporary builds, images, weights and multi-gigabyte transfer files.
- On the bank host, reserve separate capacity for snapshots, indexes, temporary storage and backups. Arrange an internal HTTPS name, trusted certificate and TLS reverse proxy. Apply the bank's access and egress controls.
- Keep a trusted copy of the released `airgap.py` available separately from the transferred kit. Use this copy for verification and installation.

## 1. Build on the connected host

Run from the extracted source directory. Choose a new output directory whose parent exists.

```sh
python3 airgap.py export ../customer360-kit
```

The exporter uses the release build allowlists. It builds both application images, pulls the three supporting images and obtains Qwen 2.5 7B, Qwen 2.5 3B and BGE-M3. It runs migrations in a disposable database, provisions eight specialist profiles and checks routing and embeddings. It packages the five images, model manifests and weight files, installation commands and a manifest. Staff accounts, settings, database volumes and customer records stay outside the kit.

Record the printed SHA-256 digest of `manifest.json` in an independently trusted channel. Transfer the complete kit unchanged using approved media. Keep it read-only. The source archive alone lacks the Docker images and language-model weights needed for an offline installation.

## 2. Verify and install on the destination

Run these commands from the directory containing the trusted `airgap.py`. Replace the path, digest, origin and target directory with approved values. Use an HTTPS origin without a path or trailing slash. The installation directory must be new, outside the kit and under an existing writable parent.

```sh
KIT=/media/transfer/customer360-kit
DIGEST=REPLACE_WITH_TRUSTED_SHA256
python3 airgap.py verify "$KIT" --digest "$DIGEST"
```

Stop on any mismatch. Verification checks the file inventory, manifest digest, file hashes, model archive structure and required weight blobs. Installation repeats verification and checks the Docker platform, existing project volumes and conflicting image tags.

```sh
python3 airgap.py install "$KIT" --digest "$DIGEST" \
  --into /srv/customer360-bank --origin https://customer360.bank.example
cd /srv/customer360-bank
python3 airgap.py status
```

The installer generates fresh owner, API database and session secrets in `.airgap.env`. It loads the images, restores the model volume and runs migrations, offline inference checks and grant checks before serving the application. Keep `.airgap.env` readable only by its owner with mode `600`. Protect the installation directory, manifest and matching Docker volumes.

**Configure the bank's TLS proxy** to forward the approved HTTPS origin to `http://127.0.0.1:3200` on the same host. The install option `--port` changes this upstream port. Preserve the original Host header, serve the UI and API on the same origin and allow sufficient time for local inference. Exclude request targets, bodies and headers from proxy logs because they can contain customer identifiers and session information. Production staff cookies require HTTPS. Keep the upstream port private.

## 3. Provision staff and data

From the installed directory, run the appropriate command for each authorised staff member. Replace the example usernames. Passwords and customer identifiers are entered at private terminal prompts. Repeat `--prompt-cif` for additional permitted customers.

```sh
python3 airgap.py staff create portfolio_reader --role bank_reporting
python3 airgap.py staff create customer_reader --role analyst --prompt-cif
```

Portfolio reporting and individual customer access are separate grants. The `private_profile` permission additionally requires a customer grant. The shared web database login `workspace_user` has restricted reporting reads and application permissions. Short-lived maintenance tasks use the database owner for migrations, staff administration, imports, model catalog changes and grants. Restrict Docker administration accordingly.

The new server starts with no reporting data. Schedule a maintenance window while the stack is running. Allow only the approved Oracle destination on the temporary import network. At an interactive terminal, run the following command from the installation directory.

```sh
python3 airgap.py refresh
```

Enter the Oracle service address, read-only username, password and optional schema owner at the hidden prompts. The reader uses these credentials only for this run. It checks the 24 approved sources and their counts, copies the projection and publishes the snapshot in PostgreSQL. The web services stop before refresh and restart after grant verification. A completely isolated host without a route to Oracle requires a separately approved data-transfer procedure. This command does not restore a dump.

## 4. Accept and operate

Before opening the service to staff, verify the HTTPS origin, login and logout, permitted and denied customer access, reporting date, source counts and representative totals. Reconcile results with bank-approved reports. Test audit retention, backup restoration and access revocation under the bank's release process.

Run maintenance from the installed directory.

| Command | Effect |
| --- | --- |
| `python3 airgap.py status` | Lists the deployment services. |
| `python3 airgap.py stop` | Stops services and preserves volumes. |
| `python3 airgap.py start` | Checks the release, services, models and grants before reopening. |
| `python3 airgap.py staff disable customer_reader` | Disables the specified account and revokes its sessions. |

After a failed refresh, leave the web services stopped until you know which generation is published. A failed copy rolls back the staging transaction. A grant failure after successful publication leaves the new generation in place. Correct the cause, run `python3 airgap.py start` and reconcile the active generation before returning it to staff. Restore changed installation files from the verified kit and the matching protected settings from backup.
