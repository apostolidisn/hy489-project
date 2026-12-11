from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import hmac
import os
import random
import re
import unicodedata
from collections import Counter, defaultdict

import link as member_b
from week07 import gen_sites
from week07 import linkage as baseline

HERE = os.path.dirname(os.path.abspath(__file__)) # Το path του φακέλου που περιέχει το τρέχον αρχείο (pprl.py)
WEEK07 = os.path.join(HERE, "week07") # Το path του week07 για τα αρχεία gen_sites.py και linkage.py
DATA = os.path.join(WEEK07, "data") # Το path του φακέλου που περιέχει τα δεδομένα (site_a.csv, site_b.csv, truth.csv, truth_tuning.csv, truth_test.csv)
OUT = os.path.join(HERE, "outputs") # Το path του φακέλου που θα περιέχει τα αποτελέσματα (pprl_results.csv, attack_results.md, bias_analysis.md, harder_results.csv)
HARDER = os.path.join(HERE, "data_harder") # Το path του φακέλου που θα περιέχει τα δεδομένα για το δεύτερο dataset (site_a.csv, site_b.csv, truth.csv)

KEY = b"hy489-project-2026-5577-5419-5587" # Το κοινό μυστικό κλειδί για το PPRL σε bytes (θα χρησιμοποιηθεί για την κωδικοποίηση των Bloom filters)
M_BITS = 512   # Το μέγεθος του Bloom filter σε bits
K_HASH = 15    # Ο αριθμός των hash functions που χρησιμοποιούνται για κάθε bigram
TODAY = dt.date(2026, 12, 10) # Η ημερομηνία αναφοράς για τον υπολογισμό της ηλικίας (10 Δεκεμβρίου 2026)


# Βοηθητικές συναρτήσεις


"""Παίρνει ένα string, αφαιρεί τους τόνους και τα μη-αλφαριθμητικά, και το επιστρέφει σε πεζά"""
def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


"""Παίρνει ένα path σε csv αρχείο και επιστρέφει μια λίστα από dictionaries όπου κάθε dictionary αντιπροσωπεύει μια γραμμή του csv"""
def load_csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


"""Παίρνει ένα path σε csv αρχείο και επιστρέφει μια λίστα από ζεύγη (a_id, b_id) που περιέχει το csv"""
def load_pairs(path: str) -> list[tuple[str, str]]:
    return [(r["a_id"], r["b_id"]) for r in load_csv(path)]


"""Φορτώνει το επίσημο split της Μαρίας (week07/data/truth_tuning.csv και truth_test.csv)"""
def load_splits() -> tuple[list[tuple[str, str]], list[tuple[str, str]], bool]:
    tune_p = os.path.join(DATA, "truth_tuning.csv")
    test_p = os.path.join(DATA, "truth_test.csv")
    if os.path.exists(tune_p) and os.path.exists(test_p):
        return load_pairs(tune_p), load_pairs(test_p), True
    # Προσωρινό fallback αν λείπουν τα split αρχεία
    truth = load_pairs(os.path.join(DATA, "truth.csv"))
    rng = random.Random(489)
    rng.shuffle(truth)
    mid = len(truth) // 2
    return sorted(truth[:mid]), sorted(truth[mid:]), False


"""Υπολογίζει Precision/Recall/F1 για ένα split του truth.csv (αγνοώντας τα true IDs του άλλου split)"""
def eval_split(linked, target_truth, other_truth):
    t_set, o_set = set(target_truth), set(other_truth)
    other_a = {a for a, _ in o_set}
    other_b = {b for _, b in o_set}
    # Κρατάμε μόνο προβλέψεις που δεν ανήκουν στα true IDs του άλλου split
    kept = {(a, b) for a, b in linked if (a, b) in t_set or (a not in other_a and b not in other_b)}
    return baseline.evaluate(kept, t_set)


# Bloom filter functions


"""Παίρνει ένα string, το κανονικοποιεί (μέσω της normalize) και επιστρέφει μια λίστα από bigrams (ζεύγη χαρακτήρων) με padding "_" στην αρχή και στο τέλος"""
def bigrams(text: str) -> list[str]:
    v = normalize(text)
    if not v:
        return []
    padded = f"_{v}_"
    return [padded[i:i + 2] for i in range(len(padded) - 1)]


"""Κωδικοποιεί μια λίστα από tokens (bigrams) σε ένα Bloom filter χρησιμοποιώντας HMAC-SHA256 και επιστρέφει το αποτέλεσμα ως ακέραιο (bitmask)"""
def bloom_encode(tokens: list[str], key: bytes = KEY) -> int:
    bf = 0
    for tok in set(tokens):
        for i in range(K_HASH):
            digest = hmac.new(key, f"{i}:{tok}".encode(), hashlib.sha256).digest()
            pos = int.from_bytes(digest[:4], "big") % M_BITS
            bf |= 1 << pos  # Ανάβει το bit στη θέση pos
    return bf


"""Υπολογίζει την Dice similarity μεταξύ δύο Bloom filters (μετράει τα 1s του καθενός και τα κοινά 1s) και επιστρέφει την τιμή ως float"""
def dice(a: int, b: int) -> float:
    ca, cb = f"{a:b}".count("1"), f"{b:b}".count("1")
    return (2.0 * f"{a & b:b}".count("1")) / (ca + cb) if (ca + cb) else 0.0


"""Μετατρέπει μια γραμμή από το csv (dictionary) σε ένα tuple από τρία Bloom filters για τα πεδία given_name, surname και birth_date και το επιστρέφει"""
def encode_row(row: dict, key: bytes = KEY) -> tuple[int, int, int]:
    return (
        bloom_encode(bigrams(row["given_name"]), key),
        bloom_encode(bigrams(row["surname"]), key),
        bloom_encode(bigrams(row["birth_date"]), key),
    )


"""Υπολογίζει τα scores μεταξύ όλων των ζευγών γραμμών από a_rows και b_rows χρησιμοποιώντας τα Bloom filters και επιστρέφει μια λίστα από tuples (score, a_id, b_id)"""
def score_pprl(a_rows: list[dict], b_rows: list[dict], key: bytes = KEY):
    a_bf = [(r["patient_id"], encode_row(r, key)) for r in a_rows]
    b_bf = [(r["patient_id"], encode_row(r, key)) for r in b_rows]
    scored = []
    for aid, (ga, sa, da) in a_bf:
        for bid, (gb, sb, db) in b_bf:
            # Σταθμισμένος μέσος όρος Dice (όνομα 25%, επώνυμο 35%, ημ. γέννησης 40%)
            s = 0.25 * dice(ga, gb) + 0.35 * dice(sa, sb) + 0.40 * dice(da, db)
            scored.append((s, aid, bid))
    return scored


"""Τρέχει το κύριο linkage μοντέλο της Μαρίας (WP2: EM + Fellegi-Sunter + πίνακας ονομάτων από το link.py)"""
def run_member_b(a_rows: list[dict], b_rows: list[dict], t_high: float = 10.0):
    a_by = {r["patient_id"]: r for r in a_rows}
    b_by = {r["patient_id"]: r for r in b_rows}
    candidates = member_b.get_candidates(a_rows, b_rows, strategy="multi_enhanced")
    _, comparisons = member_b.score_candidates(candidates, a_by, b_by, weights_by_field=None)
    _, m, u = member_b.estimate_em(comparisons)
    weights = member_b.compute_weights(m, u)
    scored, _ = member_b.score_candidates(candidates, a_by, b_by, weights)
    return baseline.best_one_to_one([(s, aid, bid) for s, aid, bid in scored if s >= t_high], t_high)


"""Τρέχει το baseline linkage από το week07/linkage.py"""
def run_baseline(a_rows: list[dict], b_rows: list[dict], threshold: float = 8.0):
    u = baseline.estimate_u(a_rows, b_rows)
    w = baseline.weights(baseline.M_DEFAULT, u)
    pairs = baseline.candidates(a_rows, b_rows, "multi")
    return baseline.best_one_to_one(baseline.score_all(a_rows, b_rows, pairs, w), threshold)


# Frequency attack function


"""Προσομοιώνει μια επίθεση συχνότητας (frequency attack) χωρίς γνώση του κλειδιού, όπου ο επιτιθέμενος ταιριάζει τα πιο συχνά Bloom filters από το target_rows με τις πιο συχνές plaintext τιμές από το ref_rows για ένα συγκεκριμένο πεδίο (field)"""
def frequency_attack(target_rows: list[dict], ref_rows: list[dict], field: str):
    # Κωδικοποίηση του στόχου και μέτρηση συχνότητας κάθε Bloom filter
    bf_counts = Counter()
    bf_true = defaultdict(Counter)
    for r in target_rows:
        val = normalize(r[field])
        if val:
            bf = bloom_encode(bigrams(val))
            bf_counts[bf] += 1
            bf_true[bf][val] += 1

    # Ταξινόμηση των plaintext τιμών αναφοράς από τη συχνότερη στη σπανιότερη
    ref_ranked = [name for name, _ in Counter(normalize(r[field]) for r in ref_rows if normalize(r[field])).most_common()]

    # Αντιστοίχιση 1-προς-1 βάσει συχνότητας και έλεγχος επιτυχίας
    hits_distinct, hits_records, table = 0, 0, []
    for (bf, count), guess in zip(bf_counts.most_common(), ref_ranked):
        true_val = bf_true[bf].most_common(1)[0][0]
        ok = (guess == true_val)
        if ok:
            hits_distinct += 1
            hits_records += count
        table.append((count, true_val, guess, ok))

    total_rec = sum(bf_counts.values())
    return {
        "field": field,
        "unique": len(bf_counts),
        "records": total_rec,
        "hits_distinct": hits_distinct,
        "hits_records": hits_records,
        "table": table,
    }


# Bias analysis functions


"""Υπολογίζει την ηλικιακή κατηγορία (age band) από μια ημερομηνία γέννησης (dob_str) και επιστρέφει μια από τις κατηγορίες: "<30", "30-49", "50-69", "70+", ή "implausible" αν η ημερομηνία είναι άκυρη ή η ηλικία είναι αρνητική ή μεγαλύτερη από 115"""
def age_band(dob_str: str) -> str:
    try:
        age = (TODAY - dt.date.fromisoformat(dob_str.strip())).days / 365.25
    except ValueError:
        return "implausible"
    if age < 0 or age > 115:
        return "implausible"
    if age < 30:
        return "<30"
    if age < 50:
        return "30-49"
    if age < 70:
        return "50-69"
    return "70+"


"""Δημιουργεί μια αναφορά σε Markdown για την ανάλυση bias, εξετάζοντας τα unlinked records και τον downstream effect και επιστρέφει το αποτέλεσμα ως string"""
def build_bias_report(a_rows, b_rows, truth, linked) -> str:
    linked_a, linked_b = {a for a, _ in linked}, {b for _, b in linked}
    truth_a, truth_b = {a for a, _ in truth}, {b for _, b in truth}
    lines = ["# Bias Analysis — Unlinked Records & Downstream Effect\n"]

    # Πίνακες unlinked εγγραφών και χαμένων true matches ανά φύλο και ηλικία
    for side, rows, l_ids, t_ids in (
        ("site_a", a_rows, linked_a, truth_a),
        ("site_b", b_rows, linked_b, truth_b),
    ):
        for title, fn, order in (
            ("Sex", lambda r: r["sex"], ["F", "M"]),
            ("Age", lambda r: age_band(r["birth_date"]), ["<30", "30-49", "50-69", "70+", "implausible"]),
        ):
            lines.append(f"## `{side}` by {title}")
            lines.append("| Group | Total | Unlinked (%) | Missed True Matches (FN %) |")
            lines.append("|---|---:|---:|---:|")
            for g in order:
                sub = [r for r in rows if fn(r) == g]
                if not sub:
                    continue
                unlinked = sum(1 for r in sub if r["patient_id"] not in l_ids)
                t_cnt = sum(1 for r in sub if r["patient_id"] in t_ids)
                missed = sum(1 for r in sub if r["patient_id"] in t_ids and r["patient_id"] not in l_ids)
                m_pct = (100.0 * missed / t_cnt) if t_cnt else 0.0
                lines.append(f"| {g} | {len(sub)} | {unlinked} ({100*unlinked/len(sub):.1f}%) | {missed}/{t_cnt} ({m_pct:.1f}%) |")
            lines.append("")

    # Downstream effect: πραγματικό vs εκτιμώμενο ποσοστό ασθενών με εργαστηριακή εξέταση
    lines.append("## Downstream Effect: Share of Hospital Patients (`site_a`) With a Lab Test")
    lines.append("| Group | N | True Share | Linked Estimate | Bias |")
    lines.append("|---|---:|---:|---:|---:|")
    groups = [("All", a_rows)]
    groups += [(f"Sex: {s}", [r for r in a_rows if r["sex"] == s]) for s in ("F", "M")]
    groups += [(f"Age: {b}", [r for r in a_rows if age_band(r["birth_date"]) == b]) for b in ("<30", "30-49", "50-69", "70+")]
    for label, sub in groups:
        if not sub:
            continue
        t_sh = 100.0 * sum(1 for r in sub if r["patient_id"] in truth_a) / len(sub)
        e_sh = 100.0 * sum(1 for r in sub if r["patient_id"] in linked_a) / len(sub)
        lines.append(f"| {label} | {len(sub)} | {t_sh:.1f}% | {e_sh:.1f}% | {e_sh - t_sh:+.1f} pp |")
    return "\n".join(lines) + "\n"


# Harder dataset check


"""Τρέχει το gen_sites.py για να δημιουργήσει ένα δεύτερο dataset με διαφορετικό seed, φορτώνει τα δεδομένα και τρέχει το κύριο linkage (link.py) και το PPRL linkage με το δοσμένο threshold"""
def run_harder_check(threshold: float, seed: int = 2026):
    gen_sites.SEED = seed
    gen_sites.OUT = HARDER
    gen_sites.main()
    ha = load_csv(os.path.join(HARDER, "site_a.csv"))
    hb = load_csv(os.path.join(HARDER, "site_b.csv"))
    ht = load_pairs(os.path.join(HARDER, "truth.csv"))

    member_b_res = baseline.evaluate(run_member_b(ha, hb), ht)
    pprl_res = baseline.evaluate(baseline.best_one_to_one(score_pprl(ha, hb), threshold), ht)
    return member_b_res, pprl_res


# Main function


"""Εκτελεί τα βήματα του PPRL threshold sweep, της επίθεσης συχνότητας, της ανάλυσης bias και του ελέγχου με το δεύτερο dataset"""
def main():
    # Παράμετροι γραμμής εντολών
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="Report held-out test-half results")
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    # Φόρτωση δεδομένων και splits
    a_rows = load_csv(os.path.join(DATA, "site_a.csv"))
    b_rows = load_csv(os.path.join(DATA, "site_b.csv"))
    truth_all = load_pairs(os.path.join(DATA, "truth.csv"))
    tune, test, official = load_splits()

    # Έλεγχος αν τα splits/truth_tune.csv και truth_test.csv υπάρχουν, αν όχι, εμφανίζει μήνυμα ότι χρησιμοποιείται προσωρινό split
    if not official:
        print("[NOTE] splits/truth_tune.csv not committed yet -> using temporary 50/50 split.\n")

    # 1. Τρέχει το PPRL linkage για διάφορα thresholds στην tuning half και εμφανίζει τα αποτελέσματα Precision/Recall/F1, κρατώντας το καλύτερο threshold
    scored = score_pprl(a_rows, b_rows)
    print("=== 1. PPRL Bloom Filter Sweep (tuning half) ===")
    best_f1, best_t = -1.0, 0.75
    for t in [0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]:
        linked = baseline.best_one_to_one(scored, t)
        tp, fp, fn, p, r, f1 = eval_split(linked, tune, test)
        print(f"  t={t:.2f} | TP={tp:3d} FP={fp:2d} FN={fn:2d} | P={100*p:5.1f}% R={100*r:5.1f}% F1={f1:.3f}")
        if f1 > best_f1:
            best_f1, best_t = f1, t

    # Αξιολόγηση του καλύτερου threshold, του κύριου μοντέλου (WP2 link.py) και του baseline στο επιλεγμένο split (tune ή test)
    eval_t, other_t = (test, tune) if args.test else (tune, test)
    split_name = "test" if args.test else "tune"
    pprl_links = baseline.best_one_to_one(scored, best_t)
    member_b_links = run_member_b(a_rows, b_rows)
    base_links = run_baseline(a_rows, b_rows)
    p_res = eval_split(pprl_links, eval_t, other_t)
    mb_res = eval_split(member_b_links, eval_t, other_t)
    b_res = eval_split(base_links, eval_t, other_t)
    print(f"\nBest t={best_t:.2f} on {split_name}: PPRL     P={100*p_res[3]:.1f}% R={100*p_res[4]:.1f}% F1={p_res[5]:.3f}")
    print(f"Member B (link.py) on {split_name}:    P={100*mb_res[3]:.1f}% R={100*mb_res[4]:.1f}% F1={mb_res[5]:.3f}")
    print(f"Baseline (t=8.0) on {split_name}:      P={100*b_res[3]:.1f}% R={100*b_res[4]:.1f}% F1={b_res[5]:.3f}")
    print(f"PPRL cost vs Member B ({split_name}):  dP={100*(p_res[3]-mb_res[3]):+.1f} pp, dR={100*(p_res[4]-mb_res[4]):+.1f} pp")

    with open(os.path.join(OUT, "pprl_results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "split", "threshold", "tp", "fp", "fn", "precision", "recall", "f1"])
        w.writerow(["pprl_bloom", split_name, best_t, *p_res[:3], f"{p_res[3]:.4f}", f"{p_res[4]:.4f}", f"{p_res[5]:.4f}"])
        w.writerow(["member_b_em", split_name, 10.0, *mb_res[:3], f"{mb_res[3]:.4f}", f"{mb_res[4]:.4f}", f"{mb_res[5]:.4f}"])
        w.writerow(["week07_baseline", split_name, 8.0, *b_res[:3], f"{b_res[3]:.4f}", f"{b_res[4]:.4f}", f"{b_res[5]:.4f}"])

    # 2. Επίθεση συχνότητας στα Bloom filters του site_a (χωρίς να γνωρίζουμε το κλειδί)
    print("\n=== 2. Frequency Attack on site_a Bloom Filters (key unknown) ===")
    atk_lines = ["# Frequency Attack Results\n", "| Field | Distinct Recovered | Records Recovered |", "|---|---:|---:|"]
    for field in ("given_name", "surname"):
        res = frequency_attack(a_rows, b_rows, field)
        pct = 100.0 * res["hits_records"] / res["records"]
        print(f"  {field:11s}: {res['hits_distinct']:2d}/{res['unique']} distinct | {res['hits_records']:3d}/{res['records']} records ({pct:.1f}%)")
        atk_lines.append(f"| `{field}` | {res['hits_distinct']}/{res['unique']} | {res['hits_records']}/{res['records']} ({pct:.1f}%) |")
    with open(os.path.join(OUT, "attack_results.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(atk_lines) + "\n")

    # 3. Ανάλυση bias πάνω στο κύριο linkage (Member B link.py): εξετάζει τα unlinked records και τον downstream effect
    bias_md = build_bias_report(a_rows, b_rows, truth_all, member_b_links)
    with open(os.path.join(OUT, "bias_analysis.md"), "w", encoding="utf-8") as fh:
        fh.write(bias_md)
    print("\n=== 3. Bias Analysis (on Member B link.py) saved to outputs/bias_analysis.md ===")

    # 4. Το δυσκολότερο dataset (νέο seed μέσω gen_sites.py)
    print("\n=== 4. Second Dataset Check (gen_sites.py, seed=2026) ===")
    hmb_res, hp_res = run_harder_check(best_t, seed=2026)
    print(f"  Member B (link.py): P={100*hmb_res[3]:.1f}% R={100*hmb_res[4]:.1f}% F1={hmb_res[5]:.3f}")
    print(f"  PPRL:               P={100*hp_res[3]:.1f}% R={100*hp_res[4]:.1f}% F1={hp_res[5]:.3f}")
    with open(os.path.join(OUT, "harder_results.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["method", "seed", "tp", "fp", "fn", "precision", "recall", "f1"])
        w.writerow(["member_b_em", 2026, *hmb_res[:3], f"{hmb_res[3]:.4f}", f"{hmb_res[4]:.4f}", f"{hmb_res[5]:.4f}"])
        w.writerow(["pprl_bloom", 2026, *hp_res[:3], f"{hp_res[3]:.4f}", f"{hp_res[4]:.4f}", f"{hp_res[5]:.4f}"])


if __name__ == "__main__":
    main()
