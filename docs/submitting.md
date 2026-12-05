# Candidate details and freeze

The brief specifies **Sunday at 5:00 PM IST** as a hard cutoff for submissions and commits. Confirm the calendar date with the coordinator. Finish the entire process before the deadline, including the push and access check. Do not push later commits to the submitted branch.

## Prepare the report

1. Fill in `candidate.json` in the project root. In a fresh clone, copy `candidate.example.json` to that name first. Enter your full name, college, roll number as a string and HTTPS GitHub repository URL.
2. Run `make prepare`. It copies the details into the tracked report. The input file stays ignored, but the report will be visible to reviewers. Check the audit log for any other AI tools used and keep the report within 800 words.
3. Review `git diff`. Commit any other intended changes first. Leave only the reviewed report unstaged for the final command.

## Create and verify the local target

Run **`make freeze`** in the Git checkout. This checks the candidate fields, runs the tests and sample book, creates one local report commit, verifies its ID and writes the packet. Allow several minutes for the short SHA search. Run well ahead of the cutoff. If interrupted during the search, retry. If a Git hook changes or rejects the commit, inspect the working tree and history before retrying.

The report in a normal checkout contains a unique seven-character abbreviation of its own commit. Run `make verify` to check this independently against Git. That command checks identity only. A development snapshot can have a valid SHA while its candidate fields are still blank. `make packet` additionally requires matching candidate details and a clean checkout.

Under `packet/<full SHA>/` the ZIP contains the committed tree, the separate report prints the full SHA, and `coordinator.txt` supplies the submission details. These files stay local.

## How the short SHA works

The report is part of the commit, so typing the previous commit's hash would point to the wrong tree. The helper selects an unused seven-character prefix, puts it in the proposed report and varies an explicit counter in the commit message until Git's SHA-1 calculation starts with that prefix. It uses up to eight local Python processes. Search time varies. The pricing engine and Docker build never run this search.

The helper captures Git's actual author and committer times at the start of the search and holds them fixed while varying the counter. It uses a normal local Git commit, leaves history intact and verifies the resulting full ID and abbreviation. The search requires an unsigned SHA-1 repository. It stops if automatic signing is configured. The short prefix is for readability. Always use the full verified ID for submission.

## Deliver before the cutoff

Publish the verified commit to a public or reviewer-accessible GitHub repository. Confirm that the remote branch resolves to the full target SHA and that the designated reviewers can read it. Send the coordinator the candidate details, Problem 1 title, repository URL and full SHA. No command here publishes or messages anyone.
