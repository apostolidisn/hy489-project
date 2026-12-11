#!/usr/bin/env python3
"""
Work Package 2 (Member B) — Fellegi-Sunter Record Linkage with EM & Name Table.

Usage:
    python3 link.py --split              # Δημιουργεί truth_tuning.csv & truth_test.csv (50/50)
    python3 link.py --blocking           # Recall ceiling ανά στρατηγική blocking (tuning half)
    python3 link.py --tune               # Sweep thresholds & clerical review band (tuning half)
    python3 link.py                      # Τελική αξιολόγηση ΜΟΝΟ στο test half vs baseline
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import os
import random
import re
import sys
import unicodedata
from collections import defaultdict

# Εισαγωγή από week07/linkage.py για baseline σύγκριση και Jaro-Winkler
HERE = os.path.dirname(os.path.abspath(__file__))
# WEEK07_DIR = os.path.join(HERE, "week07")
# DATA_DIR = os.path.join(WEEK07_DIR, "data")
# DATA_DIR = os.path.join(HERE, "data")
DATA_DIR = os.path.join(HERE, "week07", "data")
# sys.path.insert(0, WEEK07_DIR)

from week07 import linkage as baseline  # noqa: E402

FIELDS = ["given_name", "surname", "birth_date", "sex", "postcode", "phone", "amka"]
CLOSE_FRACTION = 0.6

# 1. Read .csv files and split truth.csv
# This function returns a list of row dictionaries.
def read_csv(filepath):
    
    with open(filepath, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

# This function splits truth.csv into 150 tuning pairs and 150 test pairs.
def make_split(seed=489):
    truth_rows = read_csv(os.path.join(DATA_DIR, "truth.csv"))

    # Shuffle with a fixed seed for reproducibility
    rng = random.Random(seed)
    rng.shuffle(truth_rows)

    # Find the midpoint of the list
    half = len(truth_rows) // 2
    # Takes the first 150 shuffled pairs for tuning
    tuning_rows = truth_rows[:half]
    # Take the remaining 150 shuffled pairs for held-out evaluation    
    test_rows = truth_rows[half:]

    # Write both split files
    for filename, rows in [("truth_tuning.csv", tuning_rows), ("truth_test.csv", test_rows)]:
        out_path = os.path.join(DATA_DIR, filename)
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["a_id", "b_id"])
            writer.writeheader()
            writer.writerows(rows)

    print(f"Split complete: {len(tuning_rows)} tuning, {len(test_rows)} test.")

def load_data():
    # Load site_a, site_b, and the tuning/test truth splits
    a_rows = read_csv(os.path.join(DATA_DIR, "site_a.csv"))
    b_rows = read_csv(os.path.join(DATA_DIR, "site_b.csv"))

    tuning_path = os.path.join(DATA_DIR, "truth_tuning.csv")
    test_path = os.path.join(DATA_DIR, "truth_test.csv")

    # Create split files if they do not exist yet
    if not os.path.exists(tuning_path) or not os.path.exists(test_path):
        make_split()

    # Store pairs as (a_id, b_id) tuples
    truth_tuning = [(r["a_id"], r["b_id"]) for r in read_csv(tuning_path)]
    truth_test = [(r["a_id"], r["b_id"]) for r in read_csv(test_path)]

    return a_rows, b_rows, truth_tuning, truth_test


# 2. Text cleaning and name equivalence table
def clean_text(value):
    # Return empty string if value is missing (None)
    if value is None:
        return ""
    
    # Normalize unicode and remove accent or diacritic marks
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))

    # Lowercase and replace non-alphanumeric characters with spaces
    text = text.lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return text.strip()


def load_name_table(filepath):
    # Return an empty mapping if names.csv does not exist or is empty
    mapping = {}
    if not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
        return mapping

    # Read a name equivalence table (names.csv) and turn it into a Python dictionary that 
    # maps each spelling variation to a canonical form.
    with open(filepath, "r", newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            variant = (row.get("variant") or row.get("name") or row.get("raw") or "").strip()
            canonical = (row.get("canonical") or row.get("standard") or row.get("base") or "").strip()
            v_clean = clean_text(variant)
            c_clean = clean_text(canonical)
            if v_clean and c_clean:
                mapping[v_clean] = c_clean
    return mapping


NAME_MAP = load_name_table(os.path.join(HERE, "names.csv"))


def clean_field(value, field, name_map=NAME_MAP):
    # Return empty string if value is missing
    if value is None:
        return ""

    # Map given names and surnames to canonical forms when present in NAME_MAP
    if field in ("given_name", "surname"):
        cleaned = clean_text(value)
        return name_map.get(cleaned, cleaned)

    # Keep phone digits and strip country code 0030 / 30 if present
    if field == "phone":
        digits = re.sub(r"\D+", "", str(value))
        if digits.startswith("0030") and len(digits) > 10:
            digits = digits[4:]
        elif digits.startswith("30") and len(digits) == 12:
            digits = digits[2:]
        return digits

    # Keep digits only for postcode and AMKA
    if field in ("postcode", "amka"):
        return re.sub(r"\D+", "", str(value))

    return clean_text(value)


# 3. Blocking candidate pairs to shrink comparisons while preserving true matches
def key_birth_year(row):
    # Extract the 4-digit birth year if present
    year = (row.get("birth_date") or "").strip()[:4]
    return [year] if year else []


def key_surname_prefix(row):
    # Use canonical surname prefix (first 3 characters)
    surname = clean_field(row.get("surname"), "surname")
    return [surname[:3]] if surname else []


def key_postcode(row):
    # Use cleaned postcode when available
    postcode = clean_field(row.get("postcode"), "postcode")
    return [postcode] if postcode else []


def key_amka(row):
    # Use cleaned AMKA when available
    amka = clean_field(row.get("amka"), "amka")
    return [amka] if amka else []


def key_phone(row):
    # Use the last 7 digits of a cleaned phone number
    phone = clean_field(row.get("phone"), "phone")
    return [phone[-7:]] if len(phone) >= 7 else []


BLOCK_STRATEGIES = {
    "birth_year": [key_birth_year],
    "surname_prefix": [key_surname_prefix],
    "postcode": [key_postcode],
    "multi_lecture": [key_birth_year, key_surname_prefix, key_postcode],
    "multi_enhanced": [key_birth_year, key_surname_prefix, key_postcode, key_amka, key_phone],
}


def get_candidates(a_rows, b_rows, strategy="multi_enhanced"):
    # Collect unique (a_id, b_id) pairs that share at least one blocking key
    candidates = set()
    key_functions = BLOCK_STRATEGIES[strategy]

    for key_fn in key_functions:
        # Group site_b records by key
        b_index = defaultdict(list)
        for rb in b_rows:
            for k in key_fn(rb):
                if k:
                    b_index[k].append(rb)

        # Match site_a records against the site_b index
        for ra in a_rows:
            for k in key_fn(ra):
                if not k:
                    continue
                for rb in b_index.get(k, ()):
                    candidates.add((ra["patient_id"], rb["patient_id"]))

    return candidates


# 4. Field Comparison
def parse_date(date_str):
    # Parse ISO-like date strings (YYYY-MM-DD) into a date object,
    # so we can inspect day, month, and year separately 
    if not date_str:
        return None
    normalized = str(date_str).strip().replace("/", "-")
    try:
        return dt.date.fromisoformat(normalized[:10])
    except ValueError:
        return None


def compare_field(field, val_a, val_b):
    # Compare raw and cleaned/canonical values
    raw_a = clean_text(val_a)
    raw_b = clean_text(val_b)
    cleaned_a = clean_field(val_a, field)
    cleaned_b = clean_field(val_b, field)

    # Missing values are never treated as disagreements
    if not cleaned_a or not cleaned_b:
        return "missing"

    if field in ("given_name", "surname"):
        if raw_a == raw_b or cleaned_a == cleaned_b:
            return "agree"
        # checks Jaro–Winkler (baseline.jaro_winkler) and returns "close" if
        # similarity is at least 0.88 (or 0.90), else "disagree"
        similarity = max(
            baseline.jaro_winkler(raw_a, raw_b),
            baseline.jaro_winkler(cleaned_a, cleaned_b),
        )
        return "close" if similarity >= 0.88 else "disagree"

    if field == "birth_date":
        if cleaned_a == cleaned_b:
            return "agree"
        date_a = parse_date(val_a)
        date_b = parse_date(val_b)
        if date_a is None or date_b is None:
            return "disagree"

        # Transposed day and month within the same year
        if date_a.year == date_b.year and (date_a.day, date_a.month) == (date_b.month, date_b.day):
            return "close"

        # Two out of three components (year, month, day) match
        same_parts = sum([
            date_a.year == date_b.year,
            date_a.month == date_b.month,
            date_a.day == date_b.day,
        ])
        if same_parts >= 2:
            return "close"

        # Single-character difference in YYYY-MM-DD
        iso_a = date_a.isoformat()
        iso_b = date_b.isoformat()
        if sum(ch_a != ch_b for ch_a, ch_b in zip(iso_a, iso_b)) == 1:
            return "close"

        return "disagree"

    return "agree" if cleaned_a == cleaned_b else "disagree"


def compare_pair(row_a, row_b):
    # Return a dict of field -> comparison outcome for two records
    return {field: compare_field(field, row_a.get(field), row_b.get(field)) for field in FIELDS}


# 5. Expectation–Maximization (EM) parameter estimation, weights and scoring
CLOSE_WEIGHT_FACTOR = 0.6

def estimate_em(comparisons, max_iter=100, tol=1e-6):
    # Initialize prior match share pi and field probabilities m, u
    # Count how many candidate pairs we are running EM on
    n = len(comparisons)
    # If there are no candidates, return safe default starting values
    if n == 0:
        return 0.02, {f: 0.85 for f in FIELDS}, {f: 0.05 for f in FIELDS}

    # Initial guesses for prior match share (pi) and field match/non-match probabilities (m, u)
    pi = 0.02
    m = {f: 0.85 for f in FIELDS}
    u = {f: 0.05 for f in FIELDS}
    u["sex"] = 0.50     # Binary sex agrees by chance ~50% of the time for non-matches

    for _ in range(max_iter):
        # E-step: posterior match probability gamma for each candidate pair
        gammas = []
        for comp in comparisons:
            log_lr = 0.0    # Sum of log-likelihood ratios across non-missing fields
            for f in FIELDS:
                outcome = comp[f]
                if outcome == "missing":
                    continue    # Skip missing values (factor = 1.0, log = 0.0)
                if outcome == "agree":
                    log_lr += math.log(m[f] / u[f])
                elif outcome == "close":
                    log_lr += CLOSE_WEIGHT_FACTOR * math.log(m[f] / u[f])   # Partial match credit
                else:    # disagree
                    log_lr += math.log((1.0 - m[f]) / (1.0 - u[f]))

            # Combine prior log-odds with log-likelihood ratio and convert to probability via sigmoid
            log_odds = math.log(pi / (1.0 - pi)) + log_lr
            if log_odds > 50:
                gamma = 1.0
            elif log_odds < -50:
                gamma = 0.0
            else:
                gamma = 1.0 / (1.0 + math.exp(-log_odds))
            gammas.append(gamma)

        # M-step: update pi, m, and u ignoring missing values
        new_pi = max(min(sum(gammas) / n, 0.99), 1e-4)
        new_m = {}
        new_u = {}
        max_diff = abs(new_pi - pi)    # Track largest change for convergence check

        for f in FIELDS:
            m_num = m_den = u_num = u_den = 0.0
            for comp, g in zip(comparisons, gammas):
                outcome = comp[f]
                if outcome == "missing":
                    continue
                hit = 1.0 if outcome == "agree" else (CLOSE_WEIGHT_FACTOR if outcome == "close" else 0.0)
                m_num += g * hit       # Expected matches agreeing on field f
                m_den += g             # Total expected matches with non-missing field f
                u_num += (1.0 - g) * hit  # Expected non-matches agreeing on field f
                u_den += (1.0 - g)        # Total expected non-matches with non-missing field f

            mf = m_num / m_den if m_den > 0 else m[f]
            uf = u_num / u_den if u_den > 0 else u[f]
            new_m[f] = max(min(mf, 0.999), 0.001)
            new_u[f] = max(min(uf, 0.999), 0.001)
            max_diff = max(max_diff, abs(new_m[f] - m[f]), abs(new_u[f] - u[f]))

        pi, m, u = new_pi, new_m, new_u
        if max_diff < tol:    # Stop early once parameters stabilize
            break

    return pi, m, u


def compute_weights(m, u):
    # Convert m and u probabilities into Fellegi-Sunter weights in bits
    weights_by_field = {}
    for f in FIELDS:
        weights_by_field[f] = {
            "agree": math.log2(m[f] / u[f]),
            "close": CLOSE_WEIGHT_FACTOR * math.log2(m[f] / u[f]),
            "disagree": math.log2((1.0 - m[f]) / (1.0 - u[f])),
            "missing": 0.0,
        }
    return weights_by_field


# def score_candidates(pairs, a_by, b_by, weights_by_field):
#     # Score each candidate pair and collect its field comparisons
#     scored = []
#     comparisons = []
#     for aid, bid in sorted(pairs):
#         comp = compare_pair(a_by[aid], b_by[bid])
#         total_score = sum(weights_by_field[f][comp[f]] for f in FIELDS)
#         scored.append((total_score, aid, bid))
#         comparisons.append(comp)
#     return scored, comparisons

def score_candidates(pairs, a_by, b_by, weights_by_field=None):
    # Score each candidate pair and collect its field comparisons
    scored = []
    comparisons = []
    for aid, bid in sorted(pairs):
        comp = compare_pair(a_by[aid], b_by[bid])
        # Use 0.0 score when no weight dictionary is provided (e.g., before EM)
        total_score = (
            sum(weights_by_field[f][comp[f]] for f in FIELDS)
            if weights_by_field is not None
            else 0.0
        )
        scored.append((total_score, aid, bid))
        comparisons.append(comp)
    return scored, comparisons


# 6. Applying thresholds and a clerical review band to evaluate precision, recall, and F1 without tuning leakage
def clerical_band_size(scored, t_lower, t_upper):
    # Count candidate pairs whose score falls inside [t_lower, t_upper)
    # This function takes a list of (score, aid, bid) tuples, the lower threshold t_lower, and the upper threshold t_upper
    return sum(1 for score_val, _, _ in scored if t_lower <= score_val < t_upper)


def evaluate_split(linked_pairs, target_truth, other_truth):
    # Evaluate linked pairs against target_truth while excluding IDs from other_truth
    linked_set = set(linked_pairs)
    target_set = set(target_truth)
    other_set = set(other_truth)

    # Collect IDs belonging to the other split so we do not evaluate against the wrong half
    other_a = {a_id for a_id, _ in other_set}
    other_b = {b_id for _, b_id in other_set}
    linked_eval = {
        (a_id, b_id)
        for a_id, b_id in linked_set
        if a_id not in other_a and b_id not in other_b
    }

    # True positives, false positives, and false negatives on target_truth
    tp = len(linked_eval & target_set)
    fp = len(linked_eval - target_set)
    fn = len(target_set - linked_eval)

    # Precision, recall, and F1 score
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    # Return all six evaluation values in a tuple
    return tp, fp, fn, precision, recall, f1

# 7. Connect all together to get the final results
def main():
    # Load datasets and tuning/test truth splits
    a_rows, b_rows, truth_tuning, truth_test = load_data()
    a_by = {row["patient_id"]: row for row in a_rows}
    b_by = {row["patient_id"]: row for row in b_rows}

    total_possible = len(a_rows) * len(b_rows)
    tuning_set = set(truth_tuning)
    print(f"Loaded {len(a_rows)} Site A rows, {len(b_rows)} Site B rows ({total_possible} total pairs).")

    # Compare blocking strategies on the tuning split
    print("\n     Blocking Comparison (Tuning Split)     ")
    for name in BLOCK_STRATEGIES:
        cands = get_candidates(a_rows, b_rows, strategy=name)
        reduction = 1.0 - (len(cands) / total_possible) if total_possible else 0.0
        covered = len(cands & tuning_set)
        ceiling = covered / len(tuning_set) if tuning_set else 0.0
        print(
            f"{name:15s} | candidates={len(cands):5d} | "
            f"reduction={reduction:.4f} | tuning_recall_ceiling={covered}/{len(tuning_set)} ({ceiling:.3f})"
        )

    # Choose blocking strategy and score candidate pairs via EM + Fellegi-Sunter weights
    chosen_strategy = "multi_enhanced"
    candidates = get_candidates(a_rows, b_rows, strategy=chosen_strategy)
    # scored, comparisons = score_candidates(candidates, a_by, b_by, compute_weights(1, 1))
    _, comparisons = score_candidates(candidates, a_by, b_by, weights_by_field=None)


    # Estimate m, u, and pi via EM on candidate comparisons, then re-score with learned weights
    pi, m, u = estimate_em(comparisons)
    weights = compute_weights(m, u)
    scored, _ = score_candidates(candidates, a_by, b_by, weights)
    print(f"\nEM converged (strategy={chosen_strategy}): estimated pi={pi:.4f}")

    # Tune upper/lower thresholds on the tuning split
    print("\n     Threshold Tuning (Tuning Split)     ")
    threshold_grid = [
        (4.0, 10.0),
        (5.0, 12.0),
        (6.0, 14.0),
        (7.0, 16.0),
    ]
    best_cfg = threshold_grid[1]
    best_f1 = -1.0

    for t_low, t_high in threshold_grid:
        # auto_links = baseline.best_one_to_one(
        #     [(s, aid, bid) for s, aid, bid in scored if s >= t_high]
        # )

        # Filter scored candidates by t_high and enforce one-to-one matching
        auto_links = baseline.best_one_to_one(
            [(s, aid, bid) for s, aid, bid in scored if s >= t_high],
            t_high,
        )
        band_count = clerical_band_size(scored, t_low, t_high)
        tp, fp, fn, prec, rec, f1 = evaluate_split(auto_links, truth_tuning, truth_test)
        print(
            f"T_low={t_low:4.1f}, T_high={t_high:4.1f} | "
            f"links={len(auto_links):3d} | clerical_band={band_count:4d} | "
            f"P={prec:.3f} R={rec:.3f} F1={f1:.3f} (TP={tp}, FP={fp}, FN={fn})"
        )
        if f1 > best_f1:
            best_f1 = f1
            best_cfg = (t_low, t_high)

    t_low, t_high = best_cfg
    print(f"\nSelected tuning thresholds: T_low={t_low}, T_high={t_high}")

    # # Final evaluation on held-out test split vs. Week 7 baseline
    # final_links = baseline.best_one_to_one(
    #     [(s, aid, bid) for s, aid, bid in scored if s >= t_high]
    # )
        # Final auto-linked pairs on the test split using the tuned upper threshold
    final_links = baseline.best_one_to_one(
        [(s, aid, bid) for s, aid, bid in scored if s >= t_high],
        t_high,
    )

    tp, fp, fn, prec, rec, f1 = evaluate_split(final_links, truth_test, truth_tuning)
    print("\n     Final Test Evaluation (EM + Tuned Thresholds)     ")
    print(f"P={prec:.3f} R={rec:.3f} F1={f1:.3f} (TP={tp}, FP={fp}, FN={fn})\n")

    # Compare against Week 7 baseline link function
    # base_links = baseline.link(a_rows, b_rows)
    # b_tp, b_fp, b_fn, b_prec, b_rec, b_f1 = evaluate_split(base_links, truth_test, truth_tuning)
    # print("--- Week 7 Baseline (Test Split) ---")
    # print(f"P={b_prec:.3f} R={b_rec:.3f} F1={b_f1:.3f} (TP={b_tp}, FP={b_fp}, FN={b_fn})")
    
    u_base = baseline.estimate_u(a_rows, b_rows)
    w_base = baseline.weights(baseline.M_DEFAULT, u_base)
    cand_base = baseline.candidates(a_rows, b_rows, "multi")
    scored_base = baseline.score_all(a_rows, b_rows, cand_base, w_base)
    base_links = baseline.best_one_to_one(scored_base, 4.0)

    b_tp, b_fp, b_fn, b_prec, b_rec, b_f1 = evaluate_split(base_links, truth_test, truth_tuning)
    print("     Week 7 Baseline (Test Split, t=4.0)     ")
    print(f"P={b_prec:.3f} R={b_rec:.3f} F1={b_f1:.3f} (TP={b_tp}, FP={b_fp}, FN={b_fn})")


if __name__ == "__main__":
    main()



# # ----------------------------------------------------------------------
# # 1. Φόρτωση standardise.py / names.csv (WP1) με ασφαλές fallback
# # ----------------------------------------------------------------------
# def basic_norm(s: str | None) -> str:
#     if s is None:
#         return ""
#     s = unicodedata.normalize("NFKD", str(s))
#     s = "".join(c for c in s if not unicodedata.combining(c))
#     s = s.lower()
#     s = re.sub(r"[^a-z0-9]+", " ", s)
#     return s.strip()


# def load_name_table(path: str) -> dict[str, str]:
#     """Φορτώνει το names.csv σε dictionary variant -> canonical."""
#     mapping: dict[str, str] = {}
#     if not os.path.exists(path) or os.path.getsize(path) == 0:
#         return mapping
#     with open(path, newline="", encoding="utf-8") as fh:
#         reader = csv.DictReader(fh)
#         for row in reader:
#             variant = (row.get("variant") or row.get("name") or row.get("raw") or "").strip()
#             canonical = (row.get("canonical") or row.get("standard") or row.get("base") or "").strip()
#             if variant and canonical:
#                 mapping[basic_norm(variant)] = basic_norm(canonical)
#     return mapping


# def try_import_standardise():
#     std_path = os.path.join(HERE, "standardise.py")
#     if os.path.exists(std_path) and os.path.getsize(std_path) > 0:
#         try:
#             import standardise  # type: ignore
#             return standardise
#         except Exception:
#             return None
#     return None


# STANDARDISE_MOD = try_import_standardise()
# NAME_MAP = load_name_table(os.path.join(HERE, "names.csv"))


# def canonical_name(val: str | None, field: str) -> str:
#     if STANDARDISE_MOD is not None and hasattr(STANDARDISE_MOD, "standardise_name"):
#         try:
#             res = STANDARDISE_MOD.standardise_name(val, field)
#             normed = basic_norm(res)
#             return NAME_MAP.get(normed, normed)
#         except Exception:
#             pass
#     normed = basic_norm(val)
#     return NAME_MAP.get(normed, normed)


# def norm_field(val: str | None, field: str) -> str:
#     if val is None:
#         return ""
#     if field in ("given_name", "surname"):
#         return canonical_name(val, field)
#     if field == "phone":
#         digits = re.sub(r"\D+", "", str(val))
#         if digits.startswith("0030") and len(digits) > 10:
#             digits = digits[4:]
#         elif digits.startswith("30") and len(digits) == 12:
#             digits = digits[2:]
#         return digits
#     if field in ("postcode", "amka"):
#         return re.sub(r"\D+", "", str(val))
#     return basic_norm(val)


# # ----------------------------------------------------------------------
# # 2. Split του truth.csv (50% tuning / 50% test)
# # ----------------------------------------------------------------------
# def make_split(seed: int = 489) -> tuple[str, str]:
#     truth_path = os.path.join(DATA_DIR, "truth.csv")
#     tuning_path = os.path.join(DATA_DIR, "truth_tuning.csv")
#     test_path = os.path.join(DATA_DIR, "truth_test.csv")

#     with open(truth_path, newline="", encoding="utf-8") as fh:
#         rows = list(csv.DictReader(fh))

#     rng = random.Random(seed)
#     indices = list(range(len(rows)))
#     rng.shuffle(indices)
#     mid = len(indices) // 2
#     tuning_rows = [rows[i] for i in sorted(indices[:mid])]
#     test_rows = [rows[i] for i in sorted(indices[mid:])]

#     for out_path, subset in ((tuning_path, tuning_rows), (test_path, test_rows)):
#         with open(out_path, "w", newline="", encoding="utf-8") as fh:
#             writer = csv.DictWriter(fh, fieldnames=["a_id", "b_id"])
#             writer.writeheader()
#             writer.writerows(subset)

#     return tuning_path, test_path


# def load_data():
#     def read_csv(path):
#         with open(path, newline="", encoding="utf-8") as fh:
#             return list(csv.DictReader(fh))

#     a_rows = read_csv(os.path.join(DATA_DIR, "site_a.csv"))
#     b_rows = read_csv(os.path.join(DATA_DIR, "site_b.csv"))

#     tuning_path = os.path.join(DATA_DIR, "truth_tuning.csv")
#     test_path = os.path.join(DATA_DIR, "truth_test.csv")
#     if not (os.path.exists(tuning_path) and os.path.exists(test_path)):
#         make_split()

#     truth_tuning = [(r["a_id"], r["b_id"]) for r in read_csv(tuning_path)]
#     truth_test = [(r["a_id"], r["b_id"]) for r in read_csv(test_path)]
#     return a_rows, b_rows, truth_tuning, truth_test


# # ----------------------------------------------------------------------
# # 3. Συναρτήσεις σύγκρισης (agree / close / disagree / missing)
# # ----------------------------------------------------------------------
# def parse_date(s: str) -> dt.date | None:
#     s = s.strip().replace("/", "-")
#     try:
#         return dt.date.fromisoformat(s[:10])
#     except Exception:
#         return None


# def compare_field(field: str, va: str | None, vb: str | None) -> str:
#     raw_a = basic_norm(va)
#     raw_b = basic_norm(vb)
#     na = norm_field(va, field)
#     nb = norm_field(vb, field)

#     if not na or not nb:
#         return "missing"

#     if field in ("given_name", "surname"):
#         if raw_a == raw_b or na == nb:
#             return "agree"
#         jw = max(baseline.jaro_winkler(raw_a, raw_b), baseline.jaro_winkler(na, nb))
#         return "close" if jw >= 0.88 else "disagree"

#     if field == "birth_date":
#         if na == nb:
#             return "agree"
#         da = parse_date(str(va))
#         db = parse_date(str(vb))
#         if da is None or db is None:
#             return "disagree"
#         if da.year == db.year and (da.day, da.month) == (db.month, db.day):
#             return "close"
#         same_parts = sum([da.year == db.year, da.month == db.month, da.day == db.day])
#         if same_parts >= 2:
#             return "close"
#         sa, sb = da.isoformat(), db.isoformat()
#         if sum(ca != cb for ca, cb in zip(sa, sb)) == 1:
#             return "close"
#         return "disagree"

#     return "agree" if na == nb else "disagree"


# def compare_pair(ra: dict, rb: dict) -> dict[str, str]:
#     return {f: compare_field(f, ra.get(f), rb.get(f)) for f in FIELDS}


# # ----------------------------------------------------------------------
# # 4. Blocking
# # ----------------------------------------------------------------------
# def key_birth_year(r):
#     return [(r.get("birth_date") or "")[:4]]


# def key_surname_prefix(r):
#     s = canonical_name(r.get("surname"), "surname")
#     return [s[:3]] if s else []


# def key_postcode(r):
#     p = norm_field(r.get("postcode"), "postcode")
#     return [p] if p else []


# def key_amka(r):
#     a = norm_field(r.get("amka"), "amka")
#     return [a] if a else []


# def key_phone(r):
#     p = norm_field(r.get("phone"), "phone")
#     return [p[-7:]] if len(p) >= 7 else []


# BLOCK_STRATEGIES = {
#     "birth_year": [key_birth_year],
#     "surname_prefix": [key_surname_prefix],
#     "postcode": [key_postcode],
#     "multi_lecture": [key_birth_year, key_surname_prefix, key_postcode],
#     "multi_enhanced": [key_birth_year, key_surname_prefix, key_postcode, key_amka, key_phone],
# }


# def generate_candidates(a_rows, b_rows, strategy: str = "multi_enhanced") -> set[tuple[str, str]]:
#     out: set[tuple[str, str]] = set()
#     for keyfn in BLOCK_STRATEGIES[strategy]:
#         idx = defaultdict(list)
#         for rb in b_rows:
#             for k in keyfn(rb):
#                 if k:
#                     idx[k].append(rb)
#         for ra in a_rows:
#             for k in keyfn(ra):
#                 if not k:
#                     continue
#                 for rb in idx.get(k, ()):
#                     out.add((ra["patient_id"], rb["patient_id"]))
#     return out


# # ----------------------------------------------------------------------
# # 5. Εκτίμηση m, u με EM (χωρίς ετικέτες truth) & Fellegi-Sunter
# # ----------------------------------------------------------------------
# def estimate_em(comparisons: list[dict[str, str]], max_iter: int = 100, tol: float = 1e-6):
#     """
#     Expectation-Maximization για εκτίμηση (pi, m, u) σε υποψήφια ζεύγη.
#     Τα missing πεδία αγνοούνται στην ενημέρωση και συνεισφέρουν παράγοντα 1.0.
#     """
#     n = len(comparisons)
#     pi = 0.02
#     m = {f: 0.85 for f in FIELDS}
#     u = {f: 0.05 for f in FIELDS}
#     u["sex"] = 0.50

#     for _ in range(max_iter):
#         gammas = []
#         for comp in comparisons:
#             log_lr = 0.0
#             for f in FIELDS:
#                 out = comp[f]
#                 if out == "missing":
#                     continue
#                 elif out == "agree":
#                     log_lr += math.log(m[f] / u[f])
#                 elif out == "close":
#                     log_lr += CLOSE_FRACTION * math.log(m[f] / u[f])
#                 else:
#                     log_lr += math.log((1.0 - m[f]) / (1.0 - u[f]))

#             log_odds = math.log(pi / (1.0 - pi)) + log_lr
#             if log_odds > 50:
#                 gamma = 1.0
#             elif log_odds < -50:
#                 gamma = 0.0
#             else:
#                 gamma = 1.0 / (1.0 + math.exp(-log_odds))
#             gammas.append(gamma)

#         new_pi = max(min(sum(gammas) / n, 0.99), 1e-4)
#         new_m = {}
#         new_u = {}
#         max_diff = abs(new_pi - pi)

#         for f in FIELDS:
#             m_num = m_den = u_num = u_den = 0.0
#             for comp, g in zip(comparisons, gammas):
#                 out = comp[f]
#                 if out == "missing":
#                     continue
#                 hit = 1.0 if out == "agree" else (CLOSE_FRACTION if out == "close" else 0.0)
#                 m_num += g * hit
#                 m_den += g
#                 u_num += (1.0 - g) * hit
#                 u_den += (1.0 - g)

#             mf = m_num / m_den if m_den > 0 else m[f]
#             uf = u_num / u_den if u_den > 0 else u[f]
#             new_m[f] = max(min(mf, 0.999), 0.001)
#             new_u[f] = max(min(uf, 0.999), 0.001)
#             max_diff = max(max_diff, abs(new_m[f] - m[f]), abs(new_u[f] - u[f]))

#         pi, m, u = new_pi, new_m, new_u
#         if max_diff < tol:
#             break

#     return pi, m, u


# def compute_weights(m: dict[str, float], u: dict[str, float]) -> dict[str, dict[str, float]]:
#     w = {}
#     for f in FIELDS:
#         w[f] = {
#             "agree": math.log2(m[f] / u[f]),
#             "close": CLOSE_FRACTION * math.log2(m[f] / u[f]),
#             "disagree": math.log2((1.0 - m[f]) / (1.0 - u[f])),
#             "missing": 0.0,
#         }
#     return w


# def score_candidates(pairs, a_by, b_by, w):
#     scored = []
#     comparisons = []
#     for aid, bid in sorted(pairs):
#         comp = compare_pair(a_by[aid], b_by[bid])
#         s = sum(w[f][comp[f]] for f in FIELDS)
#         scored.append((s, aid, bid))
#         comparisons.append(comp)
#     return scored, comparisons


# # ----------------------------------------------------------------------
# # 6. Αξιολόγηση (με σωστό διαχωρισμό tuning / test half)
# # ----------------------------------------------------------------------
# def evaluate_split(
#     linked_pairs: list[tuple[str, str]],
#     target_truth: list[tuple[str, str]],
#     other_truth: list[tuple[str, str]],
# ):
#     """
#     Αξιολογεί μόνο στο target_truth (π.χ. truth_test), εξαιρώντας από τα False Positives
#     τα ζεύγη που ανήκουν στο other_truth (π.χ. truth_tuning) ώστε να μην τιμωρούνται
#     σωστές συνδέσεις του άλλου μισού.
#     """
#     linked_set = set(linked_pairs)
#     target_set = set(target_truth)
#     other_set = set(other_truth)

#     other_a = {a for a, _ in other_set}
#     other_b = {b for _, b in other_set}
#     linked_eval = {(a, b) for a, b in linked_set if a not in other_a and b not in other_b}

#     tp = len(linked_eval & target_set)
#     fp = len(linked_eval - target_set)
#     fn = len(target_set - linked_eval)
#     prec = tp / (tp + fp) if (tp + fp) else 0.0
#     rec = tp / (tp + fn) if (tp + fn) else 0.0
#     f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
#     return tp, fp, fn, prec, rec, f1


# def clerical_band_size(scored, t_lower: float, t_upper: float) -> int:
#     """Πλήθος υποψήφιων ζευγών στη ζώνη χειρωνακτικού ελέγχου [t_lower, t_upper)."""
#     return sum(1 for s, _, _ in scored if t_lower <= s < t_upper)


# # ----------------------------------------------------------------------
# # 7. CLI Αναφορές
# # ----------------------------------------------------------------------
# def main():
#     ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
#     ap.add_argument("--split", action="store_true", help="Create tuning/test split of truth.csv")
#     ap.add_argument("--blocking", action="store_true", help="Measure blocking recall ceiling on tuning half")
#     ap.add_argument("--tune", action="store_true", help="Sweep thresholds on tuning half")
#     ap.add_argument("--t-lower", type=float, default=4.0, help="Lower threshold (clerical review)")
#     ap.add_argument("--t-upper", type=float, default=12.0, help="Upper threshold (auto-link)")
#     args = ap.parse_args()

#     if args.split:
#         p1, p2 = make_split()
#         print(f"Created split:\n  {p1}\n  {p2}")
#         return

#     a_rows, b_rows, truth_tuning, truth_test = load_data()
#     a_by = {r["patient_id"]: r for r in a_rows}
#     b_by = {r["patient_id"]: r for r in b_rows}

#     if args.blocking:
#         total_possible = len(a_rows) * len(b_rows)
#         t_set = set(truth_tuning)
#         print(f"\nBLOCKING (Tuning Half: {len(t_set)} pairs)")
#         print(f"{'Strategy':<18} {'Pairs':>8} {'Red.Ratio':>10} {'Recall Ceiling':>15}")
#         for name in BLOCK_STRATEGIES:
#             cand = generate_candidates(a_rows, b_rows, name)
#             rr = 1.0 - len(cand) / total_possible
#             rec = len(cand & t_set) / len(t_set)
#             print(f"{name:<18} {len(cand):>8d} {rr*100:>9.2f}% {rec*100:>14.2f}%")
#         return

#     # 1) Blocking
#     candidates = generate_candidates(a_rows, b_rows, "multi_enhanced")
#     comparisons = [compare_pair(a_by[aid], b_by[bid]) for aid, bid in sorted(candidates)]

#     # 2) EM Parameter Estimation (unsupervised)
#     pi, m_em, u_em = estimate_em(comparisons)
#     w_em = compute_weights(m_em, u_em)
#     scored, _ = score_candidates(candidates, a_by, b_by, w_em)

#     print(f"EM converged: prior pi = {pi:.5f}, candidates = {len(candidates)}")
#     print(f"{'Field':<14} {'m (EM)':>8} {'u (EM)':>10} {'w_agree':>9} {'w_disagree':>11}")
#     for f in FIELDS:
#         print(f"{f:<14} {m_em[f]:>8.4f} {u_em[f]:>10.5f} {w_em[f]['agree']:>+9.2f} {w_em[f]['disagree']:>+11.2f}")

#     if args.tune:
#         print("\nTHRESHOLD SWEEP ON TUNING HALF")
#         print(f"{'Thresh':>7} {'TP':>5} {'FP':>5} {'FN':>5} {'Prec':>8} {'Recall':>8} {'F1':>7}")
#         for t in [-4, 0, 2, 4, 6, 8, 10, 12, 14, 16, 20]:
#             linked = baseline.best_one_to_one(scored, t)
#             tp, fp, fn, p, r, f1 = evaluate_split(linked, truth_tuning, truth_test)
#             print(f"{t:>7d} {tp:>5d} {fp:>5d} {fn:>5d} {p*100:>7.1f}% {r*100:>7.1f}% {f1:>7.3f}")
#         band = clerical_band_size(scored, args.t_lower, args.t_upper)
#         print(f"\nClerical review band [{args.t_lower}, {args.t_upper}): {band} candidate pairs")
#         return

#     # 3) Final Evaluation on TEST HALF ONLY vs Week 7 Baseline
#     u_base = baseline.estimate_u(a_rows, b_rows)
#     w_base = baseline.weights(baseline.M_DEFAULT, u_base)
#     cand_base = baseline.candidates(a_rows, b_rows, "multi")
#     scored_base = baseline.score_all(a_rows, b_rows, cand_base, w_base)

#     base_linked_t4 = baseline.best_one_to_one(scored_base, 4.0)
#     base_linked_t8 = baseline.best_one_to_one(scored_base, 8.0)

#     our_autolink = baseline.best_one_to_one(scored, args.t_upper)
#     our_with_review = baseline.best_one_to_one(scored, args.t_lower)
#     band = clerical_band_size(scored, args.t_lower, args.t_upper)

#     print(f"\nTEST HALF RESULTS ONLY ({len(truth_test)} true pairs)")
#     print(f"Clerical review band [{args.t_lower}, {args.t_upper}): {band} pairs")
#     print(f"{'Model / Threshold':<34} {'TP':>4} {'FP':>4} {'FN':>4} {'Prec':>8} {'Recall':>8} {'F1':>7}")
#     for label, lnk in [
#         ("Week7 Baseline (t=4, best F1)", base_linked_t4),
#         ("Week7 Baseline (t=8, default)", base_linked_t8),
#         (f"WP2 EM + NameTable (t_upper={args.t_upper})", our_autolink),
#         (f"WP2 EM + NameTable (t_lower={args.t_lower})", our_with_review),
#     ]:
#         tp, fp, fn, p, r, f1 = evaluate_split(lnk, truth_test, truth_tuning)
#         print(f"{label:<34} {tp:>4d} {fp:>4d} {fn:>4d} {p*100:>7.1f}% {r*100:>7.1f}% {f1:>7.3f}")


# if __name__ == "__main__":
#     main()
