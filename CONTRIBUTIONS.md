# Contributions

## Team Division

| Member            | Student ID  | Work Package                                                  | Regulatory Package                        | Main Files
| Aggelos Zoumis    | `csd5587`   | WP1 — Standardisation & Greek Name Table                      | R3 — Classification (MDR / AI Act)        | `names.csv`, `standardise.py`, `outputs/profiling_report.md`, `regulatory/R3.md`
| Maria Kasapaki    | `csd5419`   | WP2 — Record Linkage Model (EM & Fellegi-Sunter)              | R2 — Dataset Description, Label & Permit  | `week07/data/truth_tuning.csv`, `truth_test.csv`, `link.py`, `regulatory/R2.md`
| Nikos Apostolidis | `csd5577`   | WP3 — Bloom Filter PPRL, Frequency Attack, Bias & Stress Test | R1 — Governance                           | `pprl.py`, `outputs/pprl_results.csv`, `outputs/attack_results.md`, `outputs/bias_analysis.md`, `outputs/harder_results.csv`, `regulatory/R1.md`
| All three members |     —       | Integration, Reporting & Presentation                         | R4 — Real Data Access Policy              | `REPORT.md`, `README.md`, `CONTRIBUTIONS.md`, `regulatory/R4.md`, `slides.pdf`

## Summary of Individual Contributions

- **Aggelos Zoumis (`csd5587`):** Built the Greek name-equivalence table (`names.csv`), implemented field standardisation and AMKA validity/concordance checks (`standardise.py`), profiled both files with `quality.py` (`outputs/profiling_report.md`), and authored R3 (MDR Rule 11, EU AI Act Article 6, intended purpose, Annex IV).
- **Maria Kasapaki (`csd5419`):** Created and committed the 50/50 tuning/test split of `truth.csv`, evaluated blocking strategies and recall ceilings, implemented comparison functions with partial date agreement and missing-as-missing handling, implemented unsupervised EM parameter estimation and Fellegi-Sunter scoring with upper/lower thresholds and clerical review band (`link.py`), and authored R2 (Articles 77, 78, 53).
- **Nikos Apostolidis (`csd5577`):** Implemented keyed HMAC-SHA256 Bloom filter linkage with Dice similarity, evaluated the privacy-recall/precision trade-off against `link.py` on the test half, implemented and ran the frequency cryptanalysis attack, performed the unlinked-record bias analysis and downstream share evaluation, tested the linkage on a second `gen_sites.py` seed (`pprl.py`), and authored R1 (six governance paragraphs for TTP & key holder).

## Tools and AI Assistants Used

- **Python 3** (standard library only) and **Git / GitHub** for version control and collaboration.
- **AI coding assistants** (e.g., Gemini, Claude) were used for code structuring, debugging, drafting documentation, and reviewing regulatory structure. Every line of code and every section of the report was reviewed, tested, and verified by the team members, who take full responsibility for the submission.

## Signatures

- Aggelos Zoumis (`csd5587`): Aggelos Zoumis
- Maria Kasapaki (`csd5419`): Maria Kasapaki
- Nikos Apostolidis (`csd5577`): Nikos Apostolidis
