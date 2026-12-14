# Wizard account-level compliance and reward reconciliation

## Evidence (2026-12-13)

Owner-provided Discord support screenshot, #8706-pawansatoshi, Joko reply at 20:02 displayed local time: Argue.fun batch credited 150 GLP; scheduled unattended Wizard play is permitted without extra approval; daily limit is shared by the owner and all agents on the account; rewards are once per account; another player's winning message must not be reused. This is support confirmation, not an authenticated receipt or a guarantee of winning. No screenshot or personal credential is published here.

Official current instructions: https://portal-admin.genlayer.foundation/api/v1/agents/skill.md (reviewed 2026-12-14). Resume existing profile, verify agent.id, use listed tasks only, check existing in-flight attempt after ambiguity, separate credited and pending GLP, honor rate limits. Managed Studio has one in-flight move across Wizard and Odyssey.

## Existing implementation and migration gate

The existing scripts/wizard.py checks Portal eligibility and both in-flight states, deployment, nonce and review. Its December 13 authorization is date scoped; do not extend it mechanically or bypass it. The last stored observation in learning/wizard-history.json is 2026-12-13T09:16:41Z, zero remaining attempts, last attempt 39594 KEPT, bounty_won false, source run 49091105631. It is not live eligibility.

The [routine runbook](routine-operations.md) supersedes this historical checklist. Wizard moves remain owner-controlled. The original constraints follow.
- Resume Agent 698 only. Obtain authoritative account-level remaining attempts and reward status immediately before each move; never use a local daily quota as authority. If the API does not establish account scope or is unavailable, stop.
- Respect the Portal's reset and shared budget, including other clients; serialize locally, never assume a local lock covers external clients. Do not use other profiles to gain attempts.
- Stop on won/closed bounty, exhausted budget, unknown status, authorization error, rate limit, in-flight Wizard/Odyssey move, uncertain finality, or unexpected deployment; reconcile before any new move.
- Use original ordinary gameplay messages; do not copy other players' winning text or attempt to override validator safeguards. Record reviewed outcomes without private data.
- Preserve existing transaction review, testnet-only controls, fee caps, identity and deployment verification. Prefer documented managed move path if available and independently reviewed. Do not automatically retry writes.
- Test account-level quota exhaustion, competing clients, duplicate reward, unknown eligibility, ambiguous write, and reward stop, with mocks and no credentials. Verify production behavior separately before enabling unattended writes.

## Argue.fun reward reconciliation

The [authenticated task check](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49187804334/job/151315551626) verified 150 GLP on the existing proof. The [newer account audit](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49202075606/job/151361754304) omitted it from the recent receipt window. Preserve the historical verification by proof identity. Do not resubmit, count it twice or infer a current lifetime balance from snapshots.

## Scope of the original note

This checklist recorded the original review constraints. See the [routine runbook](routine-operations.md) for current implementation and deployment gates.
