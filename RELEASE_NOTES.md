# Customer 360 · 2026.12.24.2

**Staff release candidate · 24 December 2026**

## Before using this version

Start from a clean extracted directory and a bank-approved Docker installation. Do not copy prior practice volumes or staff credentials into a fresh deployment. Preserve any banking installation and its approved backups. For an existing environment, start with [local reporting](LOCAL_REPORTING.md). The downloadable source does not include bank data, Docker images or the Qwen and BGE model volumes.

## Changes for staff

- **Staff access only.** The release excludes the practice database, guest sign-in, seed utilities and standalone data simulator. A saved HTML shortcut opens the actual local service. Private profile fields require a staff grant, an authorised customer, a purpose and an audit event.
- **Conversations.** A greeting leaves the preceding report selection intact. The active tab follows a restored chat or a permitted handoff. A desk loads its overview after permissions resolve. A clarification preserves the canvas. Staff can choose a specific account or all accounts when the report permits it.
- **Chart commands.** Colors and chart types can target a named report, positions, a group, all charts, all widgets or the preceding edit. A group of tables stays intact when only graphs are requested. The response says how many changed. Incompatible, empty, stale and ambiguous selections are handled explicitly.
- **Reporting.** Reports open in a focused dialog. Numeric results normally start in tables. Built-in overviews retain chart presets. Filters, currency, dates and numeric measures survive visual edits. Branch and currency splits preserve the native row grain of compatible reports.
- **Credit and repayment.** Questions about what a borrower already paid are distinguished from future capacity. Credit review and repayment risk remain separate. Assumptions and evidence are visible. No approval, payment or change to the customer file can be made through the assistant.
- **Language and context.** Eight trained intent classifiers and eight trained scope classifiers complement the existing lexical models. New phrase coverage includes joined words, short forms, noisy spellings, business terminology and questions spanning desks. The desk models share no bank data with external services.
- **Evidence.** The detail panel distinguishes phrase, trained intent, scope, local ranking and actual Qwen selection when recorded. It separates a description of the result from suggested checks. An unavailable source is distinct from an empty report.
- **India-specific wording.** The offline glossary explains selected payments and asset-classification terms. A request for a regulatory measure cannot reuse an internal NPL result by changing a label. Lakh and crore scale thresholds in the report’s own units. They do not convert a currency or change the underlying schema.

## Installation and verification

Windows and macOS launchers check the local Docker context, configuration and approved files. The Windows launcher can open the operating system keyboard. Use the preflight option before a company import. The private deployment separates staff service access, maintenance credentials and the one-off source reader.

See [setup](START-HERE.md), [model options](MODELS.md), [the verification record](VERIFICATION.md) and [security checks](SECURITY.md). Native target hardware, real Oracle mappings and bank policy acceptance require a supervised pilot.
