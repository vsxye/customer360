# Local language models and routing

**Release 2026.12.24.2 · Choosing a workstation profile**

Select a profile during **7** in the [workstation launcher](START-HERE.md). A new workstation defaults to **Lite** and remembers the selection. The [isolated Linux installation](AIRGAP.md) provisions **Full**.

| Profile | Report routing | General banking explanations | Embeddings | When to use |
| --- | --- | --- | --- | --- |
| Search | Bundled local models | Built-in glossary and guidance | Local lexical retrieval | Limited memory or no Ollama weights |
| Lite | Local models plus Qwen 2.5 3B | Qwen 2.5 3B | BGE-M3 | First choice for a laptop |
| Full | Local models plus Qwen 2.5 7B | Qwen 2.5 3B | BGE-M3 | Hardware with room for the larger router |

All profiles use the same approved database queries, staff grants, account selectors and report checks. Search can answer supported report questions without a language-model server. Open-ended generation requires a provisioned Qwen profile. No profile guarantees a correct interpretation of every question.

## How a question reaches a report

1. The assistant checks the current dashboard, prior selection, date and requested operation. A display instruction can change an existing result without fetching new data.
2. The bundled retrieval, intent and scope models help select the relevant desk and approved reports. Word and character evidence supports variants in spelling and phrasing. Retrieval combines ranked candidates using reciprocal rank fusion.
3. Optional Qwen routing can help disambiguate a request using desk-specific instructions. The application validates proposed report identifiers, permissions and the requested scope. It may ask for a customer, manager, account or report before proceeding.
4. Approved queries retrieve the figures. Application code performs the calculations and reviews source, dates and scope. Review the evidence and any stated limits before acting. Staff retain responsibility for lending and other consequential decisions.

The eight desks cover Customer 360, relationship management, CEO, CFO, head of business, agency banking, credit and marketing. Each gets its own report catalog and specialist instructions. The Ollama profiles share base weights. A tag such as `c360-credit:v1` identifies a specialist configuration. Creating the tags does not fine-tune Qwen on customer data.

## Downloads and performance

The source package includes `retrieval-v3.json.gz`, `intent-models.json.gz` and `scope-models.json.gz`. These files must remain in the supplied application directories. The training data and rebuild recipes are separate from the serving path.

Lite requires `qwen2.5:3b` and `bge-m3:latest`. Full also requires `qwen2.5:7b`. Prepare the weights on the approved staging network before offline use. The downloader runs separately from the reporting database network. Model setup checks the catalog embeddings and exercises the eight tagged specialists. The Oracle connection check leaves the saved profile unchanged and does not download model weights.

The supplied Ollama services limit parallel work and loaded models to one each. An embedding request followed by a language request can incur a cold start. Lite shares the smaller base for routing and explanations. Search avoids this load entirely. Compare response time and memory on the actual hardware using representative questions.

## Change profiles

Close active work and stop the existing stack. Run the preparation command for the intended profile. Replace `Lite` with `Search` or `Full` as needed.

| Step | Windows PowerShell | macOS Terminal |
| --- | --- | --- |
| Stop | `.\setup_and_run.bat -Stop` | `./setup_and_run.command --stop` |
| Prepare | `.\setup_and_run.bat -Source Stage -ModelProfile Lite` | `./setup_and_run.command --source Stage --model-profile Lite` |
| Reopen an imported snapshot | `.\setup_and_run.bat -Source Resume -Offline` | `./setup_and_run.command --source Resume --offline` |

An offline profile change requires every target image and base weight to be present. Append `-Offline` or `--offline` to the preparation command to enforce that restriction. On Windows `-WithModels` selects Full. Cached weights remain on disk. If provisioning was interrupted, rerun preparation with the intended profile before reopening.

## Verify the active configuration

Use the signed-in specialist details or `GET /api/agents` to inspect the permitted desks and configured model profile. Administrators can check `GET /api/health/model` for language and embedding service health. Configuration alone cannot establish answer quality. Test an approved report, a follow-up, a missing-account clarification and a change of chart style. Compare the report date, scope and figures with the bank's reference output.

Treat prompts, local model services, saved conversations and reporting data as sensitive. Do not paste credentials, PINs or unnecessary private fields into chat. See [retrieval design](RETRIEVAL.md) and [security controls](SECURITY.md).
