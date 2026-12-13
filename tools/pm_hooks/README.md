# DrivingRange Data delivery and usability hook

The four entries in [.codex/hooks.json](../../.codex/hooks.json) point to a pinned local copy of the reviewed AgentHub package. Node must be available on PATH. Review the exact commands and scripts in Codex `/hooks` before trusting them. Do not grant trust during a test.

## How the PM uses it

On startup or resume, check delivery evidence first. SubagentStart gives scoped guidance. SubagentStop queues a marker for the parent for up to one hour. The next parent UserPromptSubmit or resume checks once, even after several completions. No timer runs between prompts. The hook cannot launch agents or post to the idea board.

Use the exact project root. The Viewer must show a fresh snapshot under 15 seconds old and an explicit Project Manager role. A generic Project lead receives neutral context. See the [role handoff](../../dashboard/handoff-2026-12-12-viewer-pm-role.md). An agent profile alone is insufficient. Check actual sessions, task scopes and recent files before assigning anyone. A new profile also has a one-hour quiet period.

When there is no eligible delivery for two available roles, consider the suggested pair. For instance, ask one person to find an obstacle in the shot selection screen and the other to propose a change and test it. Switch partners when alternatives exist. If only two qualify, explain the constraint. If fewer qualify or the four suggested topic families are exhausted, report the gap. Return to delivery when work becomes eligible.

The designated author checks all board statuses, follows board/README.md and records both contributors in the idea's `contributors` array using objects such as `{"role":"visual-designer"}`. Include an updated timestamp. This persists pairing history beyond the short cache. Compare the actual user problem before posting because keyword matching alone can miss duplicates.

Record a PM visual usability review in project/log.md and the separate board/usability-reviews.json array as described by validReview in policy.cjs. Keep customer selection and promotions separate. No automatic approvals.

## Verification and rollback

Run `./tools/pm_hooks/verify.ps1` from the project root. It runs the shared suite and local cases, checks the hashes and registrations and writes evidence under build-evidence/pm-hooks. The command smoke test uses a synthetic session with a temporary cache and reads the current workspace. Synthetic events cannot establish live parent routing or trusted execution.

After trust, verify a real parent receives exactly one recheck after multiple completions. Check that a recorded pair changes when another idle role is verified. To roll back, disable or remove only the four handlers pointing to `cc0dfb558ce46f29/hook.cjs`. Leave unrelated registrations intact. Do not replace a reviewed package in place.
