# Bias Analysis — Unlinked Records & Downstream Effect

## `site_a` by Sex
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| F | 193 | 39 (20.2%) | 1/153 (0.7%) |
| M | 207 | 57 (27.5%) | 1/147 (0.7%) |

## `site_a` by Age
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| <30 | 81 | 22 (27.2%) | 1/60 (1.7%) |
| 30-49 | 93 | 18 (19.4%) | 0/72 (0.0%) |
| 50-69 | 111 | 19 (17.1%) | 0/90 (0.0%) |
| 70+ | 115 | 37 (32.2%) | 1/78 (1.3%) |

## `site_b` by Sex
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| F | 190 | 36 (18.9%) | 1/153 (0.7%) |
| M | 190 | 40 (21.1%) | 2/147 (1.4%) |

## `site_b` by Age
| Group | Total | Unlinked (%) | Missed True Matches (FN %) |
|---|---:|---:|---:|
| <30 | 65 | 8 (12.3%) | 0/57 (0.0%) |
| 30-49 | 96 | 21 (21.9%) | 0/70 (0.0%) |
| 50-69 | 117 | 26 (22.2%) | 0/89 (0.0%) |
| 70+ | 95 | 19 (20.0%) | 1/77 (1.3%) |
| implausible | 7 | 2 (28.6%) | 2/7 (28.6%) |

## Downstream Effect: Share of Hospital Patients (`site_a`) With a Lab Test
| Group | N | True Share | Linked Estimate | Bias |
|---|---:|---:|---:|---:|
| All | 400 | 75.0% | 76.0% | +1.0 pp |
| Sex: F | 193 | 79.3% | 79.8% | +0.5 pp |
| Sex: M | 207 | 71.0% | 72.5% | +1.4 pp |
| Age: <30 | 81 | 74.1% | 72.8% | -1.2 pp |
| Age: 30-49 | 93 | 77.4% | 80.6% | +3.2 pp |
| Age: 50-69 | 111 | 81.1% | 82.9% | +1.8 pp |
| Age: 70+ | 115 | 67.8% | 67.8% | +0.0 pp |
