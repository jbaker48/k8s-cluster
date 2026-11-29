> **Archived.** The staged auto-merge / health-gate / exclusion-gate design described here is superseded by issue #1248 (simplified PR merge and test pipeline). These docs are kept for history only; see `AGENTS.md` for the current merge policy.

# SRE Agent: staged Renovate/PR auto-merge

This directory contains archived GSD `.planning/` reference material and the current auto-merge policy. Live issue tracking is in GitHub issues; `k8s-*` IDs below are retired Beads IDs (auto-merge go-live is #1201).

- `AUTOMERGE-OWNER.md` - current auto-merge ownership policy and ARC runner image tracking rationale
- `PROJECT.md`, `ROADMAP.md`, `REQUIREMENTS.md` - scope, phases, requirement IDs
- `WINDOWS.md` - defect ledger as of 2026-08-19 (open items re-filed under `k8s-zdb.5`)
- `phase-5/` - health-gate context, verification, UAT, code review, validation strategy
- `runbooks/` - manual live-verification procedures for review fixes CR-02 and CR-03 (`k8s-zdb.5.3`)
