"""Create an ordinary local Git commit whose real short ID appears in its report.

Only the visible message counter varies during the search. Git computes the final
object, runs its usual hooks and advances the branch. Existing history is untouched.
"""
import hashlib
import itertools
import multiprocessing
import os
from pathlib import Path
import re
import secrets
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "SUBMISSION.md"
HASH_LINE = re.compile(r"^\*\*Target Commit Hash\*\* .+$", re.M)
BATCH = 100_000


def git(*args, data=None, env=None):
    return subprocess.check_output(["git", *args], cwd=ROOT, input=data, env=env)


def read(*args):
    return git(*args).decode().strip()


def stamp(text, short):
    if len(HASH_LINE.findall(text)) != 1:
        raise SystemExit("Expected exactly one Target Commit Hash line")
    return HASH_LINE.sub(f"**Target Commit Hash** `{short}`", text)


def verified_head():
    sha = read("rev-parse", "HEAD")
    text = git("show", "HEAD:SUBMISSION.md").decode()
    if text != stamp(text, sha[:7]) or read("rev-parse", "--disambiguate="+sha[:7]) != sha:
        raise SystemExit("The committed report needs a unique matching short SHA. Run make freeze.")
    return sha


def prospective_tree(parent, report):
    blob = git("hash-object", "-w", "--stdin", data=report).strip()
    entries = git("ls-tree", "-z", parent).split(b"\0")
    for i, entry in enumerate(entries):
        if entry.endswith(b"\tSUBMISSION.md"):
            entries[i] = b"100644 blob "+blob+b"\tSUBMISSION.md"
            return git("mktree", "-z", data=b"\0".join(entries)).strip()
    raise SystemExit("SUBMISSION.md must already be tracked")


def search_block(args):
    prefix, short, block = args
    base = hashlib.sha1(prefix)
    for n in range(block*BATCH, (block+1)*BATCH):
        suffix = b"%016x\n" % n
        digest = base.copy()
        digest.update(suffix)
        if digest.hexdigest().startswith(short):
            return suffix, digest.hexdigest()
    return None


def find_message(headers, subject, short):
    message = subject.encode()+b"\n\nReport SHA counter: "
    body = headers+message
    prefix = b"commit %d\0" % (len(body)+17) + body
    workers = min(8, os.cpu_count() or 1)
    print(f"Finding a unique report prefix {short} using {workers} workers. "
          "This can take several minutes.", flush=True)
    jobs = ((prefix, short, i) for i in itertools.count())
    with multiprocessing.get_context("spawn").Pool(workers) as pool:
        for found in pool.imap_unordered(search_block, jobs):
            if found:
                suffix, sha = found
                return message+suffix, sha


def check_workspace():
    if read("rev-parse", "--show-object-format") != "sha1":
        raise SystemExit("This helper requires a SHA-1 Git repository")
    signed = subprocess.run(["git", "config", "--bool", "commit.gpgsign"],
                            cwd=ROOT, capture_output=True).stdout.strip()
    if signed == b"true":
        raise SystemExit("Signed commits change the calculated ID. No signing settings were changed.")
    if read("diff", "--cached", "--name-only") or read(
            "status", "--porcelain", "--", ".", ":(exclude)SUBMISSION.md"):
        raise SystemExit("Commit other changes and leave only the unstaged report before stamping.")
    if any(Path(read("rev-parse", "--absolute-git-dir"), name).exists()
           for name in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")):
        raise SystemExit("Finish the pending Git operation first")


def commit_report(subject):
    check_workspace()
    parent = read("rev-parse", "HEAD")
    original = REPORT.read_bytes()
    short = secrets.token_hex(4)[:7]
    while read("rev-parse", "--disambiguate="+short):
        short = secrets.token_hex(4)[:7]
    report = stamp(original.decode(), short).encode()
    tree = prospective_tree(parent, report)
    # The hash includes both timestamps. Capture Git's real operation start once.
    # Neither the caller nor the search can select another day or time.
    env = os.environ.copy()
    headers = b"tree "+tree+b"\nparent "+parent.encode()+b"\n"
    for role in ("AUTHOR", "COMMITTER"):
        env.pop(f"GIT_{role}_DATE", None)
        ident = git("var", f"GIT_{role}_IDENT", env=env).strip()
        env[f"GIT_{role}_DATE"] = ident.rsplit(b"> ", 1)[1].decode()
        headers += role.lower().encode()+b" "+ident+b"\n"
    message, expected = find_message(headers+b"\n", subject, short)
    check_workspace()
    if read("rev-parse", "HEAD") != parent or REPORT.read_bytes() != original:
        raise SystemExit("Repository changed during the search. Retry after review.")
    REPORT.write_bytes(report)
    git("commit", "--only", "--cleanup=verbatim", "-F", "-", "--", REPORT.name,
        data=message, env=env)
    if verified_head() != expected:
        raise SystemExit("Git produced a different commit. Inspect local hooks before exporting.")
    print("Verified local commit", expected)
