"""Personalize, verify and export the report. No network operations."""
import json
import re
import subprocess
import sys
import zipfile

from stamp import ROOT, REPORT, commit_report, git, read, stamp, verified_head


def header():
    path = ROOT / "candidate.json"
    if not path.exists():
        raise SystemExit("Copy candidate.example.json to candidate.json and fill all fields.")
    data = json.loads(path.read_text(encoding="utf8"))
    keys = ("full_name", "college", "roll_number", "github_repository")
    for key in keys:
        value = data.get(key)
        if not isinstance(value, str) or not value.strip() or len(value.splitlines()) != 1:
            raise SystemExit(f"Fill {key} with a single line in candidate.json")
    name, college, roll, repo = (data[k].strip() for k in keys)
    if not re.fullmatch(r"https://github\.com/[\w.-]+/[\w.-]+/?", repo):
        raise SystemExit("Use the HTTPS GitHub repository URL")
    return (f"**Candidate Name** {name}<br>\n"
            f"**Institution & Roll Identifier** {college} | {roll}<br>\n"
            f"**GitHub Repository Link** {repo}<br>\n")


def personalized(text):
    start, end = text.index("**Candidate Name**"), text.index("**Target Commit Hash**")
    report = text[:start]+header()+text[end:]
    if len(report.split()) > 800:
        raise SystemExit("Shorten the report to at most 800 words")
    return report


def packet():
    sha = verified_head()
    report = git("show", "HEAD:SUBMISSION.md").decode()
    if read("status", "--porcelain") or personalized(report) != report:
        raise SystemExit("Commit the reviewed candidate report with make freeze first.")
    output = ROOT / "packet" / sha
    output.mkdir(parents=True, exist_ok=True)
    archive = output / "parline.zip"
    git("archive", "--format=zip", "-o", str(archive), sha)
    with zipfile.ZipFile(archive) as z:
        if z.read("SUBMISSION.md").decode() != report or "candidate.json" in z.namelist():
            raise SystemExit("Archive verification failed")
    expanded = stamp(report, sha)
    (output / "SUBMISSION.md").write_text(expanded, encoding="utf8")
    summary = expanded.split("## 1.")[0].replace("<br>", "").replace("**", "").replace("`", "")
    (output / "coordinator.txt").write_text(summary, encoding="utf8")
    print(f"Verified packet {output}\nTarget commit {sha}\nNothing was published.")


def main(mode):
    if mode == "verify":
        print("Report SHA matches", verified_head())
    elif mode == "prepare":
        text = personalized(REPORT.read_text(encoding="utf8"))
        REPORT.write_text(stamp(text, "pending"), encoding="utf8")
        print("Review SUBMISSION.md, then run make freeze to create the local target commit.")
    elif mode == "freeze":
        text = REPORT.read_text(encoding="utf8")
        if personalized(text) != text:
            raise SystemExit("Run make prepare and review the report first.")
        subprocess.run([sys.executable, "-m", "unittest", "discover", "-q"], cwd=ROOT, check=True)
        subprocess.run([sys.executable, "-m", "src", "examples/book.jsonl"], cwd=ROOT,
                       stdout=subprocess.DEVNULL, check=True)
        commit_report("Finalize the reviewed candidate submission")
        packet()
    elif mode == "packet":
        packet()
    else:
        raise SystemExit("Use prepare, freeze, verify or packet")


if __name__ == "__main__":
    main(sys.argv[1])
