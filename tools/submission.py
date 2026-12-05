"""Personalize the tracked report, then export a SHA-stamped copy from committed HEAD."""
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "SUBMISSION.md"
TOKEN = "$Format:%H$"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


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


def main(mode):
    text = REPORT.read_text(encoding="utf8")
    start, end = text.index("**Candidate Name**"), text.index("**Target Commit Hash**")
    personal = text[:start]+header()+text[end:]
    if len(personal.split()) > 800 or TOKEN not in personal:
        raise SystemExit("Check report length and the Git export placeholder")
    if mode == "prepare":
        REPORT.write_text(personal, encoding="utf8")
        print("Review SUBMISSION.md and commit it before running make packet.")
        return
    if mode != "packet":
        raise SystemExit("Use prepare or packet")
    if personal != text or git("status", "--porcelain"):
        raise SystemExit("Run make prepare, review changes and commit the intended final tree first.")
    sha = git("rev-parse", "HEAD")
    output = ROOT / "packet" / sha
    output.mkdir(parents=True, exist_ok=True)
    archive = output / "parline.zip"
    git("archive", "--format=zip", "-o", str(archive), sha)
    with zipfile.ZipFile(archive) as z:
        report = z.read("SUBMISSION.md").decode()
    if report != personal.replace(TOKEN, sha):
        raise SystemExit("Export mismatch. Check .gitattributes and the committed report.")
    (output / "SUBMISSION.md").write_text(report, encoding="utf8")
    (output / "coordinator.txt").write_text(report.split("## 1.")[0].replace("<br>", "").replace(" (expanded in the frozen export)", ""), encoding="utf8")
    print(f"Frozen export {output}\nTarget commit {sha}\nNo network actions taken.")


if __name__ == "__main__":
    main(sys.argv[1])
