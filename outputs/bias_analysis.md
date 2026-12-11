# Bias Analysis — Unlinked Records & Downstream Effect

## `site_a` by Sex
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| F | 193 | 40 (20.7%) | 1/153 (0.7%) |
| M | 207 | 63 (30.4%) | 3/147 (2.0%) |

## `site_a` by Age
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| <30 | 81 | 22 (27.2%) | 1/60 (1.7%) |
| 30-49 | 93 | 20 (21.5%) | 0/72 (0.0%) |
| 50-69 | 111 | 22 (19.8%) | 1/90 (1.1%) |
| 70+ | 115 | 39 (33.9%) | 2/78 (2.6%) |

## `site_b` by Sex
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| F | 190 | 37 (19.5%) | 1/153 (0.7%) |
| M | 190 | 46 (24.2%) | 3/147 (2.0%) |

## `site_b` by Age
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| <30 | 65 | 8 (12.3%) | 0/57 (0.0%) |
| 30-49 | 96 | 25 (26.0%) | 0/70 (0.0%) |
| 50-69 | 117 | 28 (23.9%) | 0/89 (0.0%) |
| 70+ | 95 | 19 (20.0%) | 1/77 (1.3%) |
| implausible | 7 | 3 (42.9%) | 3/7 (42.9%) |

## Downstream Effect: Share of Hospital Patients (`site_a`) With a Lab Test
| Group | N | True Share | Linked Estimate | Bias |
|---|---:|---:|---:|---:|
| All | 400 | 75.0% | 74.2% | -0.8 pp |
| Sex: F | 193 | 79.3% | 79.3% | +0.0 pp |
| Sex: M | 207 | 71.0% | 69.6% | -1.4 pp |
| Age: <30 | 81 | 74.1% | 72.8% | -1.2 pp |
| Age: 30-49 | 93 | 77.4% | 78.5% | +1.1 pp |
| Age: 50-69 | 111 | 81.1% | 80.2% | -0.9 pp |
| Age: 70+ | 115 | 67.8% | 66.1% | -1.7 pp |
