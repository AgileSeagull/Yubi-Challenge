# Candidate details and freeze

The brief specifies Sunday at 5:00 PM IST as a hard cutoff for both submission and commits. Confirm the calendar date with the coordinator. Finish early enough to check reviewer access. Avoid any subsequent pushes to the submitted branch.

1. Fill in `candidate.json` in the project root. It is ignored by Git. In a fresh clone, copy `candidate.example.json` to that name first. Enter the full name, college, roll number as a string, and HTTPS GitHub repository URL.
2. Run `make prepare`. This copies those details into the tracked report, where reviewers will see them. Check the AI audit log and add any further tools used. Review the report and keep it below 800 words.
3. Run `make test` and `make run`. Review `git diff`, then commit the completed report before the deadline. For example, use `git add SUBMISSION.md && git commit -m "Complete candidate details for review"`.
4. Run `make packet` from a clean checkout. It writes the exact committed archive, expanded report and coordinator text under `packet/<SHA>/`. It never creates a commit, pushes, or sends a message.
5. Publish that commit to a public or reviewer-accessible GitHub repository. Verify the remote SHA and access. Send the coordinator your name, institution, roll number, Problem 1 title, repository URL and full target SHA before cutoff. Include the expanded report for the literal hash.

A commit hash depends on its contents. Typing that hash into the same commit would change it. The tracked report therefore uses Git's export substitution marker. The archive and coordinator copy contain the literal SHA. In a checkout, verify it with `git rev-parse HEAD`. If the coordinator needs a literal hash in a separate cover document, use the expanded copy. Rebuild the packet if the target changes before the deadline.
