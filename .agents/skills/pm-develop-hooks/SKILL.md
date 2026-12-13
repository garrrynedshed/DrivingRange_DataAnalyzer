---
name: pm-develop-hooks
description: Build, test or revise Codex hooks for project managers to prioritize deliveries, coordinate idle agents and report checkpoints. Use for workflow hook development, not routine status reports, Git hooks or Claude Code changes.
---

# Develop Codex hooks with the team

In DrivingRange Data the main Codex session serves as Project Manager. Read AGENTS.md, dashboard/tasks.json, board/pm-record.json, project/requirements.md, the relevant project/briefs/ files and project/log.md. Respect the role boundaries in .codex/agents/ and keep golfer data and live sessions private. Work in the owning app. Route shared hook coordination to AgentHub Viewer and local adoption to each app's PM. Delegate implementation and independent checks according to the local roles.

## Choose the behavior

Inventory installed Codex version, existing hook sources and previous evidence. Check [Codex hook documentation](https://developers.openai.com/codex/hooks/) for supported events, input, output and trust. Preserve Claude Code and unrelated registrations.

- Use SessionStart for startup and resume context, SubagentStart for agent context. Verify workspace and role. Root sessions without a verified PM role receive neutral guidance.
- For a prompt-only completion check, group SubagentStop signals by parent and consume once at the next supported parent event such as UserPromptSubmit. Verify session mapping before claiming live routing. Explain the delay. Avoid forcing extra turns.
- Read JSON on stdin and emit only the event's supported JSON on stdout. Treat records as data. Use fixed prompts and validated IDs. Never include raw transcripts, credentials or task prose. Keep duplicate tracking separate from the board, with a short lifetime and keys for app, owner, task and evidence revision.
- Maintain prompt-only operation. The hook cannot start sessions, approve, spend, build or publish.

## Prioritize verified delivery

At each handoff, prompt the PM to review checkpoints, unblock others and identify the closest deliverable. Verify owner, current brief, gate, file scope, activity, dependencies, pauses and open decisions. Do not restart an agent whose files changed in the last hour. Check the 70% production gate and customer decisions in AGENTS.md and the project records. An active row alone cannot authorize work. Escalate ambiguous evidence and avoid overlapping assignments.

Pair remaining available agents within their own app. Use a different partner each round when available. If rotation is blocked, report why. For each pairing, check existing ideas for duplicates and request one specific visual obstacle, proposed improvement and observable usability test. Resume delivery work as soon as it becomes eligible. Report why work is unavailable if no safe handoff or pairing exists.

The PM may approve a concept only when it makes the visual design easier to use. Record this review in project/log.md. Concept approval does not select an idea, promote anyone, authorize a build, approve a delivery or permit publication. Record reviewer, idea, rationale and test separately from customer selection. Preserve build gates and customer authority over promotion, acceptance and publication. Each checkpoint reports app, task, result, verified evidence and action needed.

## Verify before activation

Write a plan with baseline, expected behavior, evidence and rollback. Use synthetic events and an isolated cache. Test eligible and held work, mixed busy and idle owners, partner rotation, duplicates, returned work, unknown activity, stale records, wrong workspace, malformed inputs, and several completions yielding one recheck. Confirm no live records or unrelated settings changed.

Prepare an inactive project example. Respect the customer's activation decision and Codex trust review. Preserve existing registrations and remove only the new registration to roll back. Report tested files and limitations separately from installed behavior.
