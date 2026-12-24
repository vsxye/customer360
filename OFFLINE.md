# Working without internet access

**Release 2026.12.24.2 · Staff operations**

The application serves data from a private PostgreSQL snapshot. The source archive includes the application and local routing models. The first installation also needs Docker images and dependencies. Lite and Full require separate model weights. Prepare these before disconnecting.

| Situation | Next step |
| --- | --- |
| Laptop away from the bank | Choose **7** on an approved staging network to prepare services and a staff account. |
| Laptop at the office with access to company Oracle | Choose **8** to check, then **2** to import. The reader needs an approved network route to Oracle. |
| Laptop with an existing snapshot | Use the offline resume command below. |
| Windows laptop with a trusted dump | After staging, use `.\setup_and_run.bat -Source Dump -Offline` and select the approved file. |
| Shared Linux server without registry access | Build and verify the [transfer kit](AIRGAP.md) on a separate connected Linux machine of the same architecture. |

Staging alone leaves the workstation without a published snapshot. The first successful [import](IMPORT.md) supplies the reporting data. An intranet-only refresh still needs source connectivity. The offline flag blocks external database access as well as builds and downloads.

## Reopen the workstation

From the original extracted directory, use the matching command. The launcher reuses the selected profile and checks the local services, reporting generation and database grants.

**Windows PowerShell**

```powershell
.\setup_and_run.bat -Source Resume -Offline
```

**macOS Terminal**

```sh
./setup_and_run.command --source Resume --offline
```

Once ready, open [Customer 360 on this computer](http://127.0.0.1:3300). If you selected a different port, use the address shown by the launcher. Staff must sign in. Check the reporting date before answering a time-sensitive question. No automatic refresh takes place while disconnected.

To stop services while preserving the Docker volumes, run `.\setup_and_run.bat -Stop` on Windows or `./setup_and_run.command --stop` on macOS.

## Recovery

| Symptom | What to check |
| --- | --- |
| A required image or model is missing | Repeat **7** on the approved staging network with the intended [profile](MODELS.md). The source archive cannot restore missing model weights by itself. |
| A volume exists but settings are missing | Restore the original `.laptop.local` and profile markers from the matching backup. Do not generate replacement keys against an existing volume. |
| The menu offers Resume but the snapshot is missing | The ready marker records a previous startup. Verify the Docker engine, volume and settings belong together. Restore a tested backup or repeat an approved import. |
| Oracle validation failed | Check Docker network access, the service name, owner and read permissions. Resolve count differences with the DBA and rerun **8**. |
| Copy or indexing failed | The staging transaction rolls back on failure. If a previous snapshot exists, use Resume to reopen it after correcting the local problem. |
| Publication succeeded but access verification failed | The new generation may already be active. Correct the grant or maintenance issue and retry Resume. Verify the generation and row counts before allowing access. |
| The portal shows an unexpected version | Check the extracted folder, local port, Docker context and running project. Stop the old application before starting the intended release. |

Keep the original settings, database volumes and model volumes together under the bank's backup controls. Never use a volume-deleting cleanup command to repair a failed launch. Start with [the workstation guide](START-HERE.md) when preparing a replacement device.
