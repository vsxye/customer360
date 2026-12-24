# Customer 360 workstation setup

**Release 2026.12.24.2 · Windows 11 and macOS**

For a new staff laptop, prepare it with **7**, check company Oracle with **8**, then copy the approved data with **2**. After the first successful import, **1** reopens the local PostgreSQL snapshot. For a shared Linux server, follow [the server installation guide](AIRGAP.md).

## Before you begin

- Extract the entire source archive into a private, unsynced folder on an approved device. Keep the hidden `.env.example` file and both application folders. Use a separate, clean copy of the source for any transfer.
- Start Docker Desktop with a **local Linux engine** and Docker Compose v2. On Windows the launcher can offer installation if Docker is missing. Use your organisation's software channel if required. A WSL 2 installation or restart may be necessary. Install Docker Desktop separately on macOS.
- Reserve Docker storage for images, model files, two database generations, indexes and temporary work. See [import planning](IMPORT.md). The source archive contains the trained routing files. Docker images, Qwen and BGE weights, staff accounts and bank data are provisioned separately.
- Confirm approval for the laptop to store the reporting data, including sensitive customer fields. Keep passwords, connection strings and identifiers out of command lines, screenshots and support messages.

## Check a transferred ZIP

Before opening the launcher, compare the entire ZIP's SHA-256 with the digest supplied separately for this release. A digest inside the same archive only helps detect missing or damaged files. Keep the original ZIP for comparison. Repacking it or using GitHub's generated ZIP changes the archive digest.

- On Windows, open PowerShell in the download folder and run `Get-FileHash -Algorithm SHA256 -LiteralPath .\Customer360-Windows.zip`.
- On macOS, open Terminal in the download folder and run `shasum -a 256 Customer360-Windows.zip`. In the extracted **customer360** folder, `shasum -a 256 -c SHA256SUMS` checks individual files.

If the digest differs, pause and confirm the file with the deployment owner. A matching digest does not establish that a package is suitable for use with customer records.

## Start the launcher

**Windows 11** — Double-click `setup_and_run.bat` in the extracted folder. It calls the supplied PowerShell script. Option **9** opens the Windows On-Screen Keyboard and returns to the menu. Click the terminal before entering private inputs. Screen capture and observation remain possible.

**macOS** — Double-click `setup_and_run.command` in Finder. If an archive tool removed its executable bit, open Terminal in the extracted folder and run `/bin/bash ./setup_and_run.command`. Follow your organisation's approval process for downloaded software.

Run the launcher again for each step. On a fresh installation the normal default is the Oracle check, so choose **7** explicitly while away from the bank.

| Option | What it does |
| --- | --- |
| **5** | Checks local files, Docker and Compose configuration. It leaves services and reporting data unchanged. |
| **7** | Prepares local services, staff access and the selected model profile. It does not connect to company Oracle or open the workspace. |
| **8** | Checks Oracle sign-in, approved columns, report projections and counts for all 24 sources. It publishes no snapshot. |
| **2** | Rechecks Oracle, copies the approved projection, verifies the snapshot and starts the workspace. |
| **3** | Copies from an approved PostgreSQL server. Enter the source connection string at the private prompt. |
| **1** | Verifies and opens the published local snapshot. Its reporting date remains unchanged until a refresh. |

Windows also supports **4** for a [trusted PostgreSQL dump](IMPORT.md) and **6** for an [existing legacy installation](LOCAL_REPORTING.md). On macOS choose **0** to stop the stack. On Windows use `.\setup_and_run.bat -Stop` from PowerShell.

## Before going to the office

1. Choose **5** to confirm local prerequisites, then **7** on an approved staging network. The first build needs image and package registries. Model downloads can take several GB.
2. At the model prompt press Enter for **Lite**. Select **Search** if the laptop cannot run local language models, or **Full** for the larger router. The launcher remembers your choice. See [model profiles](MODELS.md).
3. Create the first staff account at the prompts. Select only approved desk and customer grants. Revealing private fields also requires the private profile permission. This login is separate from the Oracle reader account.
4. Protect `.laptop.local`, `.laptop-models.local` and `.laptop-ready.local` when present. The first file contains generated database and session secrets. Back it up with the matching Docker volumes using the bank's recovery procedure. Never publish the configured folder.

## On the bank network

1. Confirm the authorised service is reachable **from Docker**. Coordinate the read window with the database owner. Use **8** and enter the service address, read-only username, password and optional schema owner at the hidden prompts.
2. After the check succeeds, choose **2**. The single-use reader prompts again. Keep the network connected and the laptop awake through copying, indexing and verification. During a refresh, web services stop before the copy.
3. Wait for the verified row total, reporting date and ready message. Open [the local workspace](http://127.0.0.1:3300) if the browser did not open. Windows uses the default browser. macOS opens Safari. Sign in with the staff account.
4. Reconcile dates and representative loan, deposit and branch totals with approved source reports. Check that the intended customer and role restrictions apply before relying on a result.

## Command shortcuts

Run one row at a time from the extracted folder. Add `-NoBrowser` or `--no-browser` to suppress browser launch.

| Task | Windows PowerShell | macOS Terminal |
| --- | --- | --- |
| Check locally | `.\setup_and_run.bat -CheckOnly` | `./setup_and_run.command --check-only` |
| Prepare | `.\setup_and_run.bat -Source Stage -ModelProfile Lite` | `./setup_and_run.command --source Stage --model-profile Lite` |
| Check Oracle | `.\setup_and_run.bat -Source OracleCheck` | `./setup_and_run.command --source OracleCheck` |
| Import | `.\setup_and_run.bat -Source Oracle` | `./setup_and_run.command --source Oracle` |
| Open offline | `.\setup_and_run.bat -Source Resume -Offline` | `./setup_and_run.command --source Resume --offline` |
| Stop | `.\setup_and_run.bat -Stop` | `./setup_and_run.command --stop` |

Offline mode prevents image builds, downloads and external source reads. Use [offline operation and recovery](OFFLINE.md) for a missing image, interrupted refresh or existing volume. Keep the workstation port on loopback.
