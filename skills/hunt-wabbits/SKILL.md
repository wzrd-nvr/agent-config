---
name: hunt-wabbits
description: Poll a GitHub PR until CodeRabbit finishes reviewing, fix or decline each CodeRabbit finding, reply inline on every thread, push, and repeat until a clear end signal. Use when the user says hunt wabbits, /hunt-wabbits, poll the PR, or asks to handle CodeRabbit comments on a PR.
---

# Hunt wabbits

Work a PR's CodeRabbit review to zero open threads, then stop with an explicit end line.

Argument: a PR number. Without one, use the PR for the current branch (`gh pr view --json number -q .number`).

## Loop

1. **Wait.** Run `~/.claude/skills/hunt-wabbits/scripts/wait-review.sh <pr>` in the background (`run_in_background: true`). Don't poll it; you are notified when it exits. It waits for the CodeRabbit check on the head commit to complete, then prints `HEAD=`, `CODERABBIT=` and a JSON array of unresolved CodeRabbit threads.
   - Exit 2 (timed out after 30 min) or 3 (PR closed or merged): stop with `WABBITS STOPPED`.
2. **Triage.** Skip threads where `replied` is true; they were answered in an earlier round. For each remaining thread, read the cited code at HEAD before judging. CodeRabbit is often wrong or out of date, so verify every claim against the code. Also read CodeRabbit's top-level review body (`gh pr view <pr> --json reviews`) for "outside diff range" and nitpick items. They have no thread, so answer them in one PR comment.
3. **Act on each finding:**
   - **Real and in scope:** fix it with the smallest change. Follow the repo's commit rules: branch check, noreply email, no Co-Authored-By trailer, push right after committing.
   - **Wrong, or not worth it:** don't change code. Say why in one or two sentences.
   - **Real but out of scope** (pre-existing, or another agent's code): don't fix it. Say so, and offer the user an issue.
4. **Verify** before pushing: lint the touched files and run the tests. Quote the pass/fail line.
5. **Reply inline on every thread handled this round,** after the push so the reply can name the commit:
   `gh api repos/{owner}/{repo}/pulls/<pr>/comments/<commentId>/replies -f body="..."`
   - Fixed: `Fixed in <sha>: <what changed>.`
   - Declined: the reason.
   - Write normal prose. Don't resolve threads; CodeRabbit resolves the ones it agrees with.
6. **Repeat** from step 1 if you pushed this round, since the push triggers a new CodeRabbit review. If nothing was pushed, go to the end check.

## End signal

Stop and print exactly one of these as the final line:

- `WABBITS DONE #<pr> head=<sha>`: CodeRabbit's check on the current head is complete, and every unresolved CodeRabbit thread has your reply.
- `WABBITS STOPPED #<pr>: <reason>`: any of these happened:
  - the wait timed out
  - the PR closed or merged
  - 3 fix rounds passed and CodeRabbit is still raising new findings
  - CodeRabbit reports it is rate limited or paused
  - a finding needs a decision only the user can make

Above that line, list each finding, one line each: file:line, fixed (sha) / declined / out of scope, and why.

## Don't

- Reply before the fix is pushed.
- Resolve threads yourself.
- Fix findings in code this session didn't write unless the user said to.
- Loop past 3 rounds.
