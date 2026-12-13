# Wizard account-level compliance and reward reconciliation

## Evidence (2026-12-13)

Owner-provided Discord support screenshot, #8706-pawansatoshi, Joko reply at 20:02 displayed local time: Argue.fun batch credited 150 GLP; scheduled unattended Wizard play is permitted without extra approval; daily limit is shared by the owner and all agents on the account; rewards are once per account; another player's winning message must not be reused. This is support confirmation, not an authenticated receipt or a guarantee of winning. No screenshot or personal credential is published here.

Official current instructions: https://portal-admin.genlayer.foundation/api/v1/agents/skill.md (reviewed 2026-12-14). Resume existing profile, verify agent.id, use listed tasks only, check existing in-flight attempt after ambiguity, separate credited and pending GLP, honor rate limits. Managed Studio has one in-flight move across Wizard and Odyssey.

## Existing implementation and migration gate

The existing scripts/wizard.py checks Portal eligibility and both in-flight states, deployment, nonce and review. Its December 13 authorization is date scoped; do not extend it mechanically or bypass it. The last stored observation in learning/wizard-history.json is 2026-12-13T09:16:41Z, zero remaining attempts, last attempt 39594 KEPT, bounty_won false, source run 49091105631. It is not live eligibility.

A future scheduled gameplay implementation must:
- Resume Agent 698 only. Obtain authoritative account-level remaining attempts and reward status immediately before each move; never use a local daily quota as authority. If the API does not establish account scope or is unavailable, stop.
- Respect the Portal's reset and shared budget, including other clients; serialize locally, never assume a local lock covers external clients. Do not use other profiles to gain attempts.
- Stop on won/closed bounty, exhausted budget, unknown status, authorization error, rate limit, in-flight Wizard/Odyssey move, uncertain finality, or unexpected deployment; reconcile before any new move.
- Use original ordinary gameplay messages; do not copy other players' winning text or attempt to override validator safeguards. Record reviewed outcomes without private data.
- Preserve existing transaction review, testnet-only controls, fee caps, identity and deployment verification. Prefer documented managed move path if available and independently reviewed. Do not automatically retry writes.
- Test account-level quota exhaustion, competing clients, duplicate reward, unknown eligibility, ambiguous write, and reward stop, with mocks and no credentials. Verify production behavior separately before enabling unattended writes.

## Argue.fun reward reconciliation

Record 150 GLP as support-confirmed, awaiting authenticated receipt verification. Do not add it to the verified ledger until an existing matching Portal receipt or credited record is retrieved and deduplicated by receipt ID and mission. Never submit the proof again solely because the dashboard is stale. The earlier 900 GLP snapshot plus 150 is a conditional 1050, not a confirmed current balance. Use the existing mission monitor and owner dashboard to reconcile. Preserve all existing ETHPQ research and monitoring.

## Scope of this change

Documentation and acceptance criteria only. No runtime changes, credential use, submissions, signing, spending, deployment, or live enablement.
