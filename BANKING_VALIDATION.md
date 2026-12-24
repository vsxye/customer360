# India glossary validation

The app answers definitions locally. Its synthetic NPL reports use the share of disbursed amounts on loans over 90 days past due. This is a dashboard measure. An Indian commercial bank needs approved asset classifications, advances and provision data before reporting regulatory ratios. The workbench cannot determine an account's regulatory status, file a return, verify a beneficiary or track a payment.

## Reproduce the checks

In the backend environment, run `python -m pytest -q tests/test_banking_glossary.py`. For a manual check, use Credit in the signed-in app and in the freshly exported HTML.

| Ask in sequence | Expected behavior |
| --- | --- |
| What is the difference between gross and net NPAs? | Explains the two reporting bases without retrieving records. |
| Show NPL by branch | Opens the existing branch report, subject to access and available data. |
| Rename this chart to GNPA | Leaves the chart unchanged and asks for clarification. |
| Show SMA-2 by branch | Explains the source limitation. An NPL report requires a separate choice. |
| NEFT vs IMPS | Explains the two payment systems locally. |
| IFSC for this branch | Declines the directory lookup. No bank code is invented. |

Before enabling a new regulatory report, reconcile its source fields, effective dates, facility rules, adjustments, totals and permissions against the bank's approved returns. Review the applicable RBI directions for the institution and reporting period. The terms below are general explanations for Indian banking and do not certify compliance.

## Primary references

- [RBI commercial bank directions on income recognition, asset classification and provisioning](https://rbi.org.in/scripts/BS_ViewMasDirections.aspx?id=13146), definitions, paragraphs 31, 34 and 42 and [Annex I](https://rbidocs.rbi.org.in/rdocs/content/pdfs/164MD01102026_ANN1.pdf) cover classification, gross and net advances, deductions and ratios.
- [RBI clarification on SMA and NPA classification](https://www.rbi.org.in/scripts/FS_Notification.aspx?Id=12194&Mode=0&fn=14), paragraph 3, explains early signs of stress.
- [RBI NEFT FAQ](https://rbi.org.in/scripts/FS_FAQs.aspx?Id=60&fn=9), questions 1–4, describes batch processing and the role of IFSC.
- NPCI describes [UPI](https://www.npci.org.in/what-we-do/upi/faqs) and [IMPS](https://www.npci.org.in/product/imps) and gives the [IMPS name and scope in section 2](https://www.npci.org.in/uploads/IMPS_Consolidated_Circular_final_d2392682fb.pdf#page=5).

These links support manual review. The application does not fetch the documents at runtime.
