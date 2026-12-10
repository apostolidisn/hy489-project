#!/usr/bin/env python3
"""Τυποποίηση πεδίων και έλεγχος εγκυρότητας/συμφωνίας ΑΜΚΑ για το Track 6 (WP1).

Παρέχει συναρτήσεις για την κανονικοποίηση ελληνικών ονομάτων (με χρήση του
names.csv), ημερομηνιών, τηλεφώνων και ταχυδρομικών κωδίκων, καθώς και για τον
έλεγχο εγκυρότητας ΑΜΚΑ και συμφωνίας του με την ημερομηνία γέννησης, χωρίς
να αντιμετωπίζεται το ελλιπές ΑΜΚΑ ως διαφωνία.
"""

from __future__ import annotations

import csv
import datetime as dt
import os
import re
import unicodedata
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_NAMES_CSV = os.path.join(HERE, "names.csv")


def norm_text(value: str | None) -> str:
    """Κανονικοποιεί κείμενο: πεζά, αφαίρεση τόνων/διακριτικών και σύμβολων."""
    if not value:
        return ""
    # Αποσύνθεση Unicode (NFKD) ώστε να αφαιρεθούν τόνοι και διακριτικά
    s = unicodedata.normalize("NFKD", value)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower()
    # Αντικατάσταση μη αλφαριθμητικών χαρακτήρων με κενό
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def load_name_table(path: str = DEFAULT_NAMES_CSV) -> dict[str, set[str]]:
    """Φορτώνει το names.csv σε λεξικό: παραλλαγή -> σύνολο κανονικών μορφών."""
    table: dict[str, set[str]] = defaultdict(set)
    if not os.path.exists(path):
        return table
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            variant = norm_text(row.get("variant"))
            canonical = norm_text(row.get("canonical"))
            if variant and canonical:
                # Αντιστοιχίζουμε τόσο την παραλλαγή όσο και την κανονική μορφή
                table[variant].add(canonical)
                table[canonical].add(canonical)
    return dict(table)


def canonical_name_forms(
    value: str | None, table: dict[str, set[str]] | None = None
) -> set[str]:
    """Επιστρέφει το σύνολο των κανονικών μορφών για ένα όνομα ή επώνυμο."""
    n = norm_text(value)
    if not n:
        return set()
    if table and n in table:
        return set(table[n])
    return {n}


def standardise_name(
    value: str | None, table: dict[str, set[str]] | None = None
) -> str:
    """Επιστρέφει μία κανονική μορφή ονόματος (αλφαβητικά πρώτη αν υπάρχουν πολλές)."""
    forms = canonical_name_forms(value, table)
    if not forms:
        return ""
    return sorted(forms)[0]


def standardise_date(value: str | None) -> str:
    """Αναλύει συνηθισμένες μορφές ημερομηνίας και επιστρέφει ISO YYYY-MM-DD."""
    if not value:
        return ""
    s = value.strip()
    if not s:
        return ""
    # Δοκιμάζουμε διαδοχικά ISO και ευρωπαϊκές μορφές ημερομηνίας
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            if fmt == "%Y-%m-%d" and len(s) >= 10 and s[4] == "-":
                return dt.date.fromisoformat(s[:10]).isoformat()
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def standardise_phone(value: str | None) -> str:
    """Αφαιρεί σύμβολα και πρόθεμα +30/0030· επιστρέφει 10ψήφιο τηλέφωνο ή ''."""
    if not value:
        return ""
    digits = re.sub(r"\D+", "", value)
    # Αφαίρεση διεθνούς κωδικού Ελλάδας αν υπάρχει
    if digits.startswith("0030") and len(digits) == 14:
        digits = digits[4:]
    elif digits.startswith("30") and len(digits) == 12:
        digits = digits[2:]
    return digits if len(digits) == 10 else ""


def standardise_postcode(value: str | None) -> str:
    """Αφαιρεί μη αριθμητικούς χαρακτήρες και επιστρέφει 5ψήφιο ΤΚ ή ''."""
    if not value:
        return ""
    digits = re.sub(r"\D+", "", value)
    return digits if len(digits) == 5 else ""


def check_amka(amka: str | None, birth_date: str | None = None) -> dict[str, object]:
    """Ελέγχει τη μορφή ΑΜΚΑ, την εγκυρότητα του ΗΗΜΜΕΕ και τη συμφωνία με το birth_date.

    Αν το ΑΜΚΑ λείπει, επιστρέφει None στα πεδία εγκυρότητας/συμφωνίας ώστε να
    μην αντιμετωπίζεται ποτέ ως διαφωνία.
    """
    raw = re.sub(r"\D+", "", amka or "")
    if not raw:
        return {
            "amka": "",
            "present": False,
            "valid_format": None,
            "valid_date": None,
            "concordant_with_dob": None,
        }

    valid_format = len(raw) == 11
    valid_date = False
    embedded = None
    if valid_format:
        dd, mm, yy = int(raw[0:2]), int(raw[2:4]), int(raw[4:6])
        if 1 <= mm <= 12 and 1 <= dd <= 31:
            # Έλεγχος ημερολογιακής εγκυρότητας (συμπεριλαμβανομένων δίσεκτων ετών)
            for century in (1900, 2000):
                try:
                    dt.date(century + yy, mm, dd)
                    valid_date = True
                    embedded = (dd, mm, yy)
                    break
                except ValueError:
                    continue

    concordant = None
    std_dob = standardise_date(birth_date)
    if valid_date and std_dob and embedded is not None:
        dob = dt.date.fromisoformat(std_dob)
        # Σύγκριση των 6 πρώτων ψηφίων του ΑΜΚΑ (ΗΗΜΜΕΕ) με την ημερομηνία γέννησης
        concordant = embedded == (dob.day, dob.month, dob.year % 100)

    return {
        "amka": raw if valid_format else "",
        "present": True,
        "valid_format": valid_format,
        "valid_date": valid_date,
        "concordant_with_dob": concordant,
    }


def standardise_row(
    row: dict[str, str], table: dict[str, set[str]] | None = None
) -> dict[str, object]:
    """Επιστρέφει τυποποιημένη αναπαράσταση μιας εγγραφής ασθενούς."""
    amka_info = check_amka(row.get("amka"), row.get("birth_date"))
    return {
        "patient_id": (row.get("patient_id") or "").strip(),
        "given_name": standardise_name(row.get("given_name"), table),
        "given_name_forms": canonical_name_forms(row.get("given_name"), table),
        "surname": standardise_name(row.get("surname"), table),
        "surname_forms": canonical_name_forms(row.get("surname"), table),
        "birth_date": standardise_date(row.get("birth_date")),
        "sex": norm_text(row.get("sex")).upper(),
        "postcode": standardise_postcode(row.get("postcode")),
        "phone": standardise_phone(row.get("phone")),
        "amka": amka_info["amka"],
        "amka_valid": bool(amka_info["valid_format"] and amka_info["valid_date"]),
        "amka_concordant": amka_info["concordant_with_dob"],
    }


if __name__ == "__main__":
    # Γρήγορος έλεγχος πάνω στα δύο αρχεία της Week 7
    name_table = load_name_table()
    for fname in ("site_a.csv", "site_b.csv"):
        path = os.path.join(HERE, "week07", "data", fname)
        with open(path, newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        present = sum(1 for r in rows if (r.get("amka") or "").strip())
        concordant = sum(
            1
            for r in rows
            if check_amka(r.get("amka"), r.get("birth_date"))["concordant_with_dob"] is True
        )
        discordant = sum(
            1
            for r in rows
            if check_amka(r.get("amka"), r.get("birth_date"))["concordant_with_dob"] is False
        )
        print(
            f"{fname}: rows={len(rows)}, amka_present={present}, "
            f"concordant={concordant}, discordant={discordant}"
        )
