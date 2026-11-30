# Slicing and stacking

## Count

`git diff --numstat <base>`, insertions plus deletions, plus the lines of any untracked new file. A deleted file counts as one line; lockfiles and snapshots don't count. Aim for 150, never past 165.

## Cut along seams the change already has

Plan the slices before writing code; cutting up a finished branch is harder. In order:

1. **A refactor or new shared type**, with its tests, off `master`. No behaviour change, so it is the quickest to review and merge.
2. **Existing code moved onto it.** Still no behaviour change.
3. **The behaviour change**, smallest first. A rule or case that stands alone is its own slice.
4. **The frontend.** Every frontend path, typed API mirrors included, goes in its own PR, cut from `origin/master` and outside the backend stack. When the project asks for mirrors in the same change, the frontend PR is that change's other half, and each body names the other. The backend ships first, unless it makes a new request field required and the old server ignores unknown fields; then the frontend ships first, so the request never fails in between. Both bodies state the order.
5. **Migrations and clean-up** last.

Every slice compiles, passes its tests and is safe to deploy alone. Never split one concern into halves that only work together: the number drops, and two reviewers each see half a change. When one concern has no seam and runs past 165 lines, say so and let the user decide.

## Stacks

A stack holds at most four PRs, and chains only slices that need the one below: a symbol it adds, or a hunk that won't apply without it. Every other slice is its own PR off `origin/master`, so reviewers can take them in parallel.

- To check a slice, apply its own diff to `master` in a scratch index (`GIT_INDEX_FILE=<tmp> git read-tree origin/master`, then `git apply --cached --check`), grep it for symbols lower slices add, and compile it.
- When a chain runs past four, ship the bottom four first. Keep the rest as drafts until those merge, then rebase them onto `master`.
- GitHub cannot take some PRs out of a stack: `POST repos/{owner}/{repo}/stacks/<n>/unstack` removes them all, so recreate the stacks that should stay.

Check each PR in a long stack against `master` alone: some don't need the PRs under them.

## Branches and worktrees

- One branch per backend slice, migrations included, cut from the slice it needs, or from `origin/master` when it needs none.
- Work in worktrees under `.claude/worktrees/<name>`. Address them with `git -C <path>` and subshells such as `(cd <path>/<module> && <build command>)`. Never `cd ..` in a chain: after a failed step it leaves you in the main checkout, and the next commit lands on the user's branch.
- When a lower slice changes, restack explicitly: `git -C <path> rebase --onto <new-tip> <old-tip> <branch>`.
- Before merging a slice that retypes a shared field, `git fetch` and compile the tests against the current `origin/master`. A file added to `master` since your last merge has no conflict with your branch, so both PRs stay green until `master` breaks.

## Ship

1. Push each branch and open it as a draft: `gh pr create --draft --base <branch below>`, the bottom slice and the frontend PR against `master`.
2. End each body with the stack line from [the PR shape](../explain-it/SKILL.md#pr-description).
3. Watch checks in a background shell with `gh pr checks <n> --watch`. Report failures and stop. A job cancelled after about five minutes with no runner assigned means the CI runners are down; re-running will not help.
4. To turn an existing PR into the top slice without a force push, merge the lower slice's branch into it, check the tree is unchanged, then retarget its base. Once GitHub has detected a stack, it refuses base changes from `gh` and the REST API (422); retarget from the PR page.
5. Once checks pass, suggest a [reviewer](#reviewer).

## Reviewer

Whoever knows the changed code best. Skip this for a PR that already has one.

- `git blame` the touched lines and `git log --since="6 months ago"` the changed files. Recent work on the same feature outweighs old authorship.
- Only when history is thin, search ClickUp for tickets on the same area and weigh their assignees.
- Map an author to a login with `gh api repos/{owner}/{repo}/commits/<sha> --jq .author.login`. Never the PR author, a bot, or anyone outside `gh api --paginate orgs/{owner}/teams/devs/members --jq '.[].login'`.
- Between close candidates, pick whoever has fewer open requests: `gh pr list --search "review-requested:<login> is:open"`. If nobody stands out, say so and ask.
- Pass it on as a note that stands alone, since the user may be busy by then: the PR link, that checks passed, the reviewer and why. Run `gh pr edit <n> --add-reviewer <login>` only on the user's yes.
