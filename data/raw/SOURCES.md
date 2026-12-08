# Sources of the raw documents

The PDFs in this folder are not committed. `uv run arag download --config configs/default.yaml`
fetches them from the links below, as listed in `data/documents.csv`. Each file is
pinned by SHA-256 in that CSV: download and ingest refuse a file that differs, so a
publisher changing a PDF cannot silently change the corpus.

All documents were retrieved on 2026-12-06 and again on 2026-12-08. Licenses have not been verified yet. Check each
publisher's terms before redistributing a document or publishing text taken from it.

| File | Publisher | Title | License | Link |
|---|---|---|---|---|
| `jarir_board_report_2024_ar.pdf` | Jarir Marketing Co. | Board of Directors Report 2024 (Arabic) | Not verified | [link](https://wps-media.jarir.com/wp-content/uploads/2025/05/JB_Board-Report_2024_AR.pdf) |
| `jarir_board_report_2024_en.pdf` | Jarir Marketing Co. | Board of Directors Report 2024 (English) | Not verified | [link](https://wps-media.jarir.com/wp-content/uploads/2025/05/JB_Board-Report_2024_EN.pdf) |
| `labor_regulations_ar.pdf` | HRSD | Implementing Regulations of the Labor Law and its Annexes (Arabic) | Not verified | [link](https://www.hrsd.gov.sa/sites/default/files/2025-04/%D8%A7%D9%84%D9%84%D8%A7%D8%A6%D8%AD%D8%A9%20%D8%A7%D9%84%D8%AA%D9%86%D9%81%D9%8A%D8%B0%D9%8A%D8%A9%20%D9%84%D9%86%D8%B8%D8%A7%D9%85%20%D8%A7%D9%84%D8%B9%D9%85%D9%84%20%D9%88%D9%85%D9%84%D8%AD%D9%82%D8%A7%D8%AA%D9%87%D8%A7.pdf) |
| `labor_regulations_en.pdf` | HRSD | Implementing Regulations of the Labor Law and its Annexes (English) | Not verified | [link](https://www.hrsd.gov.sa/sites/default/files/2023-02/The%20Implementing%20Regulations%20of%20Labor%20Law%20and%20its%20Annexes.pdf) |
| `labor_law_amendments_2024_ar.pdf` | HRSD | Summary of amendments to the Labor Law (Arabic) | Not verified | [link](https://hrsd.gov.sa/sites/default/files/2024-08/%D9%85%D9%84%D8%AE%D8%B5%20%D8%A7%D9%84%D8%AA%D8%B9%D8%AF%D9%8A%D9%84%D8%A7%D8%AA%20%D8%A7%D9%84%D8%AA%D9%8A%20%D8%AA%D9%85%D8%AA%20%D8%B9%D9%84%D9%89%20%D9%86%D8%B8%D8%A7%D9%85%20%D8%A7%D9%84%D8%B9%D9%85%D9%84.pdf) |
| `pdpl_en.pdf` | MISA | Personal Data Protection Law (English) | Not verified | [link](https://misa.gov.sa/app/uploads/2025/08/PersonalDataProtectionLaw.pdf) |
| `pdpl_handbook_ar.pdf` | Umm Al-Qura University | Personal Data Protection Law handbook (Arabic) | Not verified | [link](https://drive.uqu.edu.sa/_/dmo/files/%D8%AF%D9%84%D9%8A%D9%84+%D9%86%D8%B8%D8%A7%D9%85+%D8%AD%D9%85%D8%A7%D9%8A%D8%A9+%D8%A7%D9%84%D8%A8%D9%8A%D8%A7%D9%86%D8%A7%D8%AA+%D8%A7%D9%84%D8%B4%D8%AE%D8%B5%D9%8A%D8%A9+HANDBOOK_AR_.pdf) |
| `hrsd_worker_rights_guide_ar.pdf` | HRSD | Worker guide to key rights and duties under the Saudi Labor Law (Arabic) | Not verified | [link](https://hrsd.gov.sa/sites/default/files/2021-01/4012021.pdf) |
| `hr_policy_jtaos_ar.pdf` | Northern Ardiyah Development Association | Human resources and work organization regulation (Arabic) | Not verified | [link](https://jtaos.org.sa/wp-content/uploads/2024/03/%D9%84%D8%A7%D8%A6%D8%AD%D8%A9-%D8%A7%D9%84%D9%85%D9%88%D8%A7%D8%B1%D8%AF-%D8%A7%D9%84%D8%A8%D8%B4%D8%B1%D9%8A%D8%A9.pdf) |
| `hr_policy_hayat_ar.pdf` | Hayat Family Association | Human resources policies and procedures manual (Arabic) | Not verified | [link](https://www.hayat.org.sa/rafed/uploads/website_regulations/64e45120b933a.pdf) |

## Notes

- `labor_regulations_ar.pdf` was uploaded in 2025-04 and may be a newer edition than the
  English file, which was uploaded in 2023-02. Check that the articles line up before pairing
  questions across the two.
- `pdpl_en.pdf` comes from MISA because sdaia.gov.sa blocks automated downloads.
