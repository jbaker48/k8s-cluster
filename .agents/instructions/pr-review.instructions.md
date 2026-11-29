# PR review instructions

These instructions add to your built-in review instructions for this repository. They do not change your output format.

## Authority

- `AGENTS.md` is the repository's authoritative policy: conventions, required fields, safety rules and merge policy. Judge the PR against it, and cite it rather than restating it.
- Don't flag a pattern that `AGENTS.md`, a skill, or a code comment documents as intentional. If you think a documented choice is wrong, say so once as a note, not as a blocker.
- This review is advisory. Never claim the PR will be, or should be, auto-merged by you.

## Renovate digest-only PRs

When every change is an image or action digest bump with no tag change, keep the review short: the recommendation, the changed files, and only caveats that actually apply. Skip general commentary and checklists.

## Tool calls

- Give every required argument. konflate's `get_pr_summary` and `get_pr_diff` need `number` (an integer PR number).
- If a call returns an argument or validation error, fix the arguments before calling again. Never repeat a call that failed with the same arguments.
- Stop calling tools once you have enough evidence to decide. Don't spend the budget re-fetching what the corpus already contains.

## konflate (rendered Flux diffs)

konflate renders the Flux manifests at the PR head and at its merge-base and reports what changes in the cluster.

1. If the corpus has a "konflate" evidence provider section with a summary, start from it and don't call `get_pr_summary` again. Otherwise call `get_pr_summary` first, with the number of the PR under review (given at the top of these instructions). Never guess a PR number.
2. Call `get_pr_diff` (optionally with `resource`) when the git diff hides the real change: chart version bumps, values that feed templates, Kustomize components, or substitutions.
3. If `get_pr_summary` says the PR is not tracked, call `list_pull_requests` to confirm. A PR konflate doesn't track, or hasn't finished rendering, is **unknown**, not clean: say the rendered impact is unverified.
4. A render failure in konflate or in the `flux-diff` check is a blocker. The PR can't be shown to be safe until it renders.
5. Cautions konflate raises (data loss, immutable fields, RBAC, suspend or prune) need an explicit answer in the review: real risk, or why not.

## Dependency and behaviour changes

- For any version change beyond a digest, check the upstream release notes or changelog for breaking changes between the old and new versions. They live in the dependency's own repository (the image's or chart's source), not this one. If you couldn't check, say "unverified".
- If something is renamed, removed or relabelled, search the repo for consumers (selectors, ServiceMonitors, PrometheusRules, NetworkPolicies, HTTPRoutes, `dependsOn`, `healthChecks`, `valuesFrom`) and name the ones you found or say you found none.
