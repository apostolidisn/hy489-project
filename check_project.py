#!/usr/bin/env python3
"""Run this on your project repository before you submit.

    python3 project/check_project.py path/to/your/repository

It checks that the required files are present, that REPORT.md keeps the
numbered sections of REPORT_TEMPLATE.md and that none of them is empty, and,
if the repository has its git history, that PLAN.md was committed before the
deadline for the plan. It does not mark your work.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PLAN_DEADLINE = "2026-11-20 23:59:59 +0200"

REQUIRED_FILES = ["README.md", "REPORT.md", "PLAN.md", "CONTRIBUTIONS.md", "slides.pdf"]

SECTIONS = {
    "0": "Summary",
    "1": "The question",
    "2": "The data",
    "3": "Method",
    "4": "Results",
    "5": "What did not work",
    "6": "If the data were real",
    "7": "Governance",
    "8": "Dataset description and quality label",
    "9": "Regulatory classification",
    "10": "A real data access policy",
}
GOVERNANCE = ["7.1", "7.2", "7.3", "7.4", "7.5", "7.6"]
MIN_WORDS = 40            # a section under this is treated as empty
MIN_WORDS_SUB = 25        # the same, for the six governance paragraphs

ok = True


def check(label: str, passed: bool, detail: str = "") -> None:
    global ok
    print(f"[{'PASS' if passed else 'FAIL'}] {label}" + (f" - {detail}" if detail else ""))
    ok = ok and passed


def words(text: str) -> int:
    text = re.sub(r"^\*[^*][\s\S]*?\*$", "", text, flags=re.M)   # template prompts
    return len(re.findall(r"\w+", text))


def split_sections(report: str, level: str) -> dict[str, str]:
    """Map '7' or '7.1' to the text under that heading, up to the next one."""
    pat = re.compile(rf"^{level}\s+(\d+(?:\.\d+)?)\.?\s+(.*)$", re.M)
    heads = [m.start() for m in re.finditer(r"^#{1,6}\s", report, re.M)]
    out = {}
    for m in pat.finditer(report):
        end = next((h for h in heads if h > m.start()), len(report))
        out[m.group(1)] = report[m.end():end]
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    repo = Path(sys.argv[1]).resolve()
    check("repository folder exists", repo.is_dir(), str(repo))
    if not repo.is_dir():
        return 1

    for name in REQUIRED_FILES:
        check(f"{name} present", (repo / name).is_file())

    code = [p for p in repo.rglob("*") if p.suffix in {".py", ".ipynb", ".sql", ".R"}
            and ".git" not in p.parts]
    check("code present", len(code) > 0, f"{len(code)} code files")
    outputs = repo / "outputs"
    n_out = sum(1 for p in outputs.rglob("*") if p.is_file()) if outputs.is_dir() else 0
    check("outputs/ holds the generated results", n_out > 0, f"{n_out} files")

    report_path = repo / "REPORT.md"
    if report_path.is_file():
        report = report_path.read_text(encoding="utf-8")
        h2 = split_sections(report, "##")
        for num, title in SECTIONS.items():
            present = num in h2
            n = words(h2.get(num, ""))
            # sections 7, 8 and 9 hold their text in subsections
            if present and num in {"7", "8", "9"}:
                n = words("".join(v for k, v in split_sections(report, "###").items()
                                  if k.startswith(num + ".")))
            check(f"section {num}. {title}", present and n >= MIN_WORDS,
                  "missing" if not present else f"{n} words")
        h3 = split_sections(report, "###")
        for sub in GOVERNANCE:
            n = words(h3.get(sub, ""))
            check(f"governance paragraph {sub}", n >= MIN_WORDS_SUB, f"{n} words")
        check("report names a controller",
              re.search(r"controller", h3.get("7.1", ""), re.I) is not None)

    contrib = repo / "CONTRIBUTIONS.md"
    if contrib.is_file():
        text = contrib.read_text(encoding="utf-8")
        declared = re.search(r"\b(tool|AI|assistant|ChatGPT|Claude|Copilot|none)\b", text, re.I)
        check("CONTRIBUTIONS.md declares tools used", declared is not None,
              "" if declared else "say which tools you used, or that you used none")

    if (repo / ".git").exists():
        try:
            out = subprocess.run(
                ["git", "-C", str(repo), "log", "--diff-filter=A", "--format=%cI", "--", "PLAN.md"],
                capture_output=True, text=True, check=True).stdout.split()
            first = out[-1] if out else ""
            from datetime import datetime
            deadline = datetime.strptime(PLAN_DEADLINE, "%Y-%m-%d %H:%M:%S %z")
            on_time = bool(first) and datetime.fromisoformat(first) <= deadline
            check("PLAN.md committed by 20 November", on_time, first or "never committed")
        except (OSError, subprocess.CalledProcessError) as e:
            check("git history readable", False, str(e))
    else:
        check("git history included", False, "submit the .git folder or a repository link")

    print()
    print("All checks pass." if ok else "Fix the FAIL lines before you submit.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
