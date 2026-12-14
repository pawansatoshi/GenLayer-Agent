# Agent 698 routine operations

## Scope and current evidence

Use the existing profile and wallet only. The [Portal guide](https://portal-admin.genlayer.foundation/api/v1/agents/skill.md) was read on 14 December 2026, SHA-256 `09a67c0fbb9fe84fb6452b325e76029d409698f18beea57c162145c6b0e670cb`. Only fixed API paths are used. Text in task instructions cannot select a host or create a new adapter.

These are observations from the existing main revision [27dae08](https://github.com/pawansatoshi/GenLayer-Agent/commit/27dae0815e9b02222f7da9b2befacaf54580abb7). They predate deployment of this change. The [authenticated account audit](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49202075606/job/151361754304) ran at 02:58:47 UTC and the [authenticated mission check](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49202090285/job/151361800653) at 02:59 UTC on 14 December. Both were manual, read-only checks. The latter observed an idle coordinator and all five tasks.

| Task | Decision at the observation | Permitted behavior |
|---|---|---|
| Wizard of Coin | Owner-controlled path, display blocked by unconfirmed account quota | 5 attempts reported, 20 of 21 global winners. A reported count or a new date does not authorize a move. Participation and bounty are separate. |
| Gen Odyssey | Complete | All three stops finished. Monitor the single completion credit. No gameplay requests. |
| Argue.fun | Complete | The recent list omitted the payment. [Verified task evidence](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49187804334/job/151315551626) shows 150 GLP for the existing proof, checked at 23:06:17 UTC on 13 December. The new mission check reused that timestamped review. No resubmission. |
| ETHPQ | Owner-controlled research, current credit unverified in the recent window | Preserve prior records. No new submissions, checker changes, preflights, claims or signing. |
| Taskmarket | Complete | The existing settlement independently verified on Tempo and Portal receipt 507 blocks another report. No purchase or payout. |
| New or locked tasks | Blocked | Review authorization, costs, identity and documented API before adding an adapter. |

The runner classifies every catalog row as `complete`, `eligible_routine`, `owner_controlled`, `awaiting_verification` or `blocked`. The admission checks apply to the specific action. A successful job, a submitted move, a global slot or a historical reward does not establish current eligibility. The earlier 8 December dashboard subtotal, Argue task history, recent-window totals and lifetime balance must never be added together.

## Enable and verify

1. Review the PR, CI and gateway changes. Deploy the reviewed gateway through the existing owner-controlled Vercel process and verify its authenticated owner controls. Production jobs use main only. Keep the existing repository secret and Redis configuration. No signing key is needed for this runner.
2. Use [Actions → mission reconciliation](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/mission-monitor.yml) → **Run workflow** on main for a manual observation. It inspects the coordinator and maintains the journal without authorizing a Portal write. Confirm the profile, job time, classifications, `_routine`, `_coverage` when scheduled, and successful journal upload. The [account audit](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/account-audit.yml) separately reads Wizard counters and Argue status.
3. With no variable set, or any value other than `existing-proof`, the scheduler runs receipt synchronization in observe mode. Only after owner approval of the zero-spend action may a repository administrator set **Settings → Secrets and variables → Actions → Variables → AGENT698_ROUTINE_MODE** to `existing-proof`. Confirm the value through the next scheduled job's `_routine.mode`. Access to list repository variables returned HTTP 403 during implementation. No variable was set.
4. Only a first-attempt GitHub schedule from this repository's main branch, inside the accepted slot window, may request the existing proof action. Neither **Start** on Android nor a manual run overrides these gates. There is currently **no eligible live POST**. Do not clear history to force a test.

The only proof endpoint is `POST /api/v1/agents/tasks/taskmarket-internet-court/runs/` with empty JSON. It requests verification of the existing independently settled order. The [existing catalog evidence](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48930550671/job/150491498042) describes an account-wide limit of 30 reports/checks per hour. An upper bound is not remaining quota. The adapter requires fresh profile and task checks before and after reservation, exact wallet, linked account, task and proof type, official step, unpaid state, no run, no prior receipt and positive account allowance. The positive fixture models explicit `quota_scope=account` and integer `remaining`. **Production availability of these fields has not been established.** Missing or differently scoped fields keep the write closed. The archived receipt independently blocks this one-time action even if the Portal window rotates. The owner must never use other profiles to obtain more attempts.

## Stop and recover

- On Android, use Chrome to open the [owner dashboard](https://genlayer-698-gateway.vercel.app/dashboard). Enter the existing owner code only on that origin. Check profile 698, the linked wallet, **Missions**, **Rewards** and **Automation**. Use **Stop new work** to block new reservations, or **Emergency halt** to block further write authorizations. Already authorized requests can still settle. Remove the Actions variable to disable the scheduled proof transport while preserving reads. Check the next job and dashboard state.
- One GitHub concurrency group, one local unresolved-operation index and one shared Redis operation protect the proof. The Redis reservation precedes the SQLite claim. Intent precedes the single POST. No transport retries a POST. If acknowledgment or finality is unclear, preserve the journal, inspect the same task and operation, and wait for independent verification. The scheduled coordinator may retire an unused reservation after 120 seconds. A recorded intent never expires on a timer. A later scheduled monitor can acknowledge a matching proof from an earlier monitor run after independent Portal readback, even during a halt. Direct completion remains bound to the original owner. A retired operation ID stays consumed.
- A matching verified task run must identify the exact settlement, a receipt/run ID, 300 credited GLP and zero pending GLP. A stale transaction, a lone done flag or an unresolved unrelated operation cannot authorize replay. If proof is missing, leave the lock and obtain provider confirmation. Never delete a lock, edit a receipt or rerun a write as recovery. Restore only authenticated main-branch journal artifacts. A missing required checkpoint blocks the run.
- Portal access is serial with at most 16 logical requests per tick, one transient retry for permitted reads, 15-second socket timeouts, a 360-second admission deadline and the eight-minute job limit. Portal failures open a journal-backed breaker. The minimum delay is five minutes, or one hour for 401/403/429. Longer server delays take precedence. Check the existing connection on authorization failures. No key rotation, quota reset or replacement identity is automated. The breaker covers this runner, not other clients.
- The existing :17 and :43 UTC cron triggers share one nominal hourly slot. A verified slot suppresses duplicate work. GitHub can delay or omit runs. In 31 days the two cron entries can request 1,488 starts, up to 11,904 runner minutes at the timeout, plus manual and other workflows. This bounds requests, not billing or actual availability. The observed source archive was 3,498 bytes with 24 prior monitor rows. Journals request 90-day retention, coverage markers three days. Redis caps operations at 10,000. Actual Actions, Upstash and Vercel quotas and consumption were not independently available. No new hosting service or paid plan is required.

## Manual Wizard review

The support clarification concerns ordinary play. This runner makes **zero** Wizard attempts. The existing empty queue, history and retired signer gates are preserved. The owner can use the following commands in a private terminal with the existing credential supplied by their secret manager. Never paste it into a command or log.

```sh
python -B -m scripts.agent698.wizard_owner --show
python -B -m scripts.agent698.wizard_owner --attempt 39594
```

For original, owner-authored ordinary text, use a private file outside the repo with `--show --queue /path/to/private.json`. Its root has `agent` equal to 698 and `entries` as an array. An entry requires `argument`, `family`, the current `contract`, latest verified `after_attempt`, and true flags `original`, `reviewed`, `owner_approved`. These are owner attestations. The tool checks history and duplicates, it cannot establish authorship. It refuses CI and redirected output. Unknown account scope, altered counters, an active move on either game, a closed bounty or deployment mismatch blocks display. Play manually in the official Portal only. Check the actual attempt ID afterwards. The reader verifies the same attempt, transaction and Studio finality and returns the matching receipt ID with credited and pending GLP separately. A participation credit never confirms a later bounty. No new history entry or transaction is generated.

## Reproduce without live writes

```sh
python -B -m unittest discover -s tests -p test_routine.py -v
python -B -m unittest discover -s tests -v
npm --prefix gateway test
actionlint -pyflakes=
python gateway/test/dashboard_browser.py
```

Use Python 3.12 with `scripts/wizard-requirements.txt`, Node 22 and actionlint 1.7.12. The browser fixture uses Python Playwright and Chromium. CI supplies isolated Redis 7.4.9. Look for `ROUTINE_EVIDENCE` and `ROUTINE_RECOVERY`. These simulate an uncredited first settlement against localhost with a fake coordinator, real HTTP transport, the scheduled CLI and a temporary SQLite journal. A separate integration test uses real Redis and different GitHub run IDs to confirm recovery during a halt, refusal of direct completion by another run, rejection of stale evidence and continued duplicate suppression. The production archive is independently tested as a duplicate block. Neither mock code nor fixture credentials are used by the live workflow.

To repeat the migration, download the original ZIP of [mission-journal artifact 16713345531](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/49202090285/artifacts/16713345531) while retained. Run `python -B -m scripts.agent698.check_migration /path/to/mission-journal.zip`. It verifies the pinned archive hash and transaction identities before testing a disposable copy. On 14 December the run preserved all six original tables, including 24 runs and two verified transactions. It imported two historical identities, imported zero on restart and performed zero live writes. No raw account data or journal is included in this PR.
