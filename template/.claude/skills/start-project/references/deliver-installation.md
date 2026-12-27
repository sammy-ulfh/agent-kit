# Deliver the installation

Only when the kit is not in the base branch yet, the files of step 5 are written, and the person asks you to
deliver them. Each step stops the next one if it fails.

1. **The issue.** Its ID is in the branch name. Read it in Linear: it must exist, be in the configured project, be
   about installing the kit and not be Done. If not, **stop**: the person creates that issue, never you, and corrects
   the branch name if necessary (`git branch -m <new name>`). If only the format of the ID is wrong and the meaning is
   clear, such as `ABC1` for `abc-1`, correct the branch name yourself and say so.
2. **Check and commit.** Run `scripts/agent-setup.sh` and then `scripts/agent-doctor.sh`, and stop if a `✗` is left. Look at
   `git status`: no secret, and every file is one of the kit or one of the summary. Then commit everything together:
   `chore: install agent-kit (<ID>)`.
3. **Verify:** `scripts/agent-verify.sh --report .agent-kit-verify-report.md`. A vulnerability that was already there
   also makes it fail: solve it as `secure-change`, `references/dependencies.md` says, with the person's approval.
4. **Independent review**, as in `linear-issue-workflow` step 7, against the installation issue and the summary that
   the person confirmed. Leave the kit's own files out of the diff:
   `git diff --output=.agent-kit-review.diff <remote>/<base>...HEAD -- . ':!.agent-kit/hooks' ':!.agent-kit/semgrep-requirements.txt' ':!.claude/skills' ':!scripts/agent-*.sh'`
   Any correction: commit, and verify again.
5. **Read the issue again**: it still exists and is the right one. Then `git push -u <remote> <branch>`, as its own
   command.
6. **PR:** `gh pr create --base <base> --title "chore: install agent-kit (<ID>)" --body-file .agent-kit-pr-body.md`, with
   the body of `linear-issue-workflow` step 8.
7. **CI:** `gh pr checks --watch`. If it says that there are no checks yet, wait a little and repeat. If it is red, correct it on this branch, from point 2.
8. **The first automation.** The issue must move to `in_review` by itself. **Do not move it**: this PR is the test of the
   connection between Linear and GitHub. If it does not move in a few minutes, tell the person to stop and correct the
   connection before merging.

Then stop. The person reviews and merges, and checks that the issue moves to `done` by itself, the second automation.
