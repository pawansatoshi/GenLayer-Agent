# GenLayer Agent 698

A managed GenLayer Portal agent runner for the existing profile **698**.

[![GenLayer Agent 698](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/genlayer.yml/badge.svg)](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/genlayer.yml)

## Operations

- GitHub Actions uses the repository secret `GENLAYER_PORTAL_API_KEY`.
- The runner verifies the authenticated agent ID before any submission.
- The documented legacy API host redirected to the official canonical host; the runner uses `https://portal-admin.genlayer.foundation/api/v1/` and does not follow redirects.
- The main agent workflow checks status hourly at minute 23 UTC, subject to GitHub Actions scheduling availability.
- No external wallet, real-money spending, or new profile is required for the managed Odyssey flow.
- Public workflow logs show selected mission and receipt status fields, never the API key or raw account response.

## View status

Open [Actions](https://github.com/pawansatoshi/GenLayer-Agent/actions) for the latest execution. Check the actual mission outcome and Portal receipt, not only the green workflow badge. A submitted move is not proof of a GLP credit.

## Wizard of Coin

- Scheduled checks run hourly at minute 43 UTC. Scheduled and manual Wizard checks use the Portal API key and send only read requests. They check Agent 698, its linked wallet, Wizard and Odyssey eligibility, the recorded Portal verdict, and Studio finality.
- The existing signing step requires a specifically reviewed first-run push at the tip of `main`. It checks the recorded strategy and argument, eligibility across both missions, the latest and pending wallet nonce, and the existing fee cap. The recorded `stewardship` candidate has already been used. The workflow has no unused reviewed candidate.
- `learning/wizard-history.json` stores reviewed outcomes. `remaining_at_last_check` is a historical observation with a timestamp and source run. Use an authenticated status check for the current count. New history entries require review of the Portal verdict and finalized Studio execution.
- `WIZARD_RECONCILE_REQUIRED` includes the stage, attempt ID, and transaction hash when available. Check the existing Portal attempt and Studio transaction before any further submission. The workflow makes no automatic submission retries. The nonce checks cannot lock the wallet against external clients.
- Pull requests and relevant pushes to `main` run mocked Wizard tests, gateway tests, and workflow linting without Portal or wallet credentials.

Run the same offline test suites with Python 3.12 and Node 22.

```sh
python -m pip install -r scripts/wizard-requirements.txt
python -B -m unittest discover -s tests -v
npm --prefix gateway test
```

## Safety

Do not put keys in source, messages, or screenshots. If an attempt is pending or a request fails ambiguously, inspect its existing status before another submission. Paid or wallet-dependent partner missions are not enabled. The runner does not automatically retry submissions.

Official instructions: [GenLayer Portal Agent Skill](https://portal-admin.genlayer.foundation/api/v1/agents/skill.md).

## Mission reconciliation

The credential-scoped [mission monitor](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/mission-monitor.yml) reads the Portal catalog, validates Agent 698 and the linked wallet, and records evidence for Wizard, Odyssey, ETHPQ, Argue.fun, and Taskmarket. Unrecognized missions require review of their official terms. The monitor distinguishes credited, pending, and unverified Portal receipts and uses prior observations to suppress repeated review recommendations until evidence changes. Its SQLite journal deduplicates observations and supports one unresolved operation claim at a time. GitHub Actions restores the journal from the latest successful `main` monitor run and retains journal artifacts for 90 days. Public artifacts contain mission keys, fixed states, timestamps, evidence digests, and independently verified public transaction hashes. They exclude raw receipt bodies and credentials.

SQLite preserves observations across monitor runs. The Redis coordination backend below guards existing authorized writers. An unresolved operation requires independent Portal or chain evidence to close.

- **ETHPQ** runs the existing full-size C++ check, reads and hashes the current official policy, checks the existing PR, and runs the pinned official format and static verifier. The output is an unsigned preflight artifact. PR 260 already merged upstream. Formal proof checking, independent novelty review, and any new publication are separate steps.
- **Taskmarket** checks the existing order and matches its award against a finalized Tempo receipt, a marketplace `TaskCompleted` event, and the exact OUSD transfer. An appeal, an award without a confirmed transfer, or a terminal status label cannot establish payout.
- **Argue.fun** checks the existing finalized Base transaction against its calldata, wallet, and public debate record. The monitor reports credit only when a Portal receipt references a verified transaction. It makes no additional stake or proof submission.

The [Agent 698 dashboard](https://genlayer-698-gateway.vercel.app/dashboard) uses the existing gateway owner code. It shows live Studio eligibility, sanitized Portal reward records, and the latest GitHub reconciliation run. The browser receives a short-lived session cookie, and the Portal API key stays on the server. See the [Wizard strategy review](learning/wizard-strategy-review.md) for the draft and evidence limits.

## Shared transaction coordination

Existing wallet and proof workflows reserve a shared Redis operation before writing. GitHub OIDC authorizes only the pinned repository, reviewed workflow paths, `main`, and the first run attempt. Studio writers compare the latest and pending wallet nonces. The guarded provider checks the actual signed envelope and records its hash before handing it to the RPC. A timed-out broadcast keeps the lock. The monitor can release it once Studio finality is independently observed. Portal acknowledgements can resolve the specific existing link and proof operations. A stale reservation can expire before intent is recorded. Ambiguous device registrations, faucet results, and offline signatures require manual reconciliation. External applications using the wallet do not share the Redis lock.

The existing Vercel and Upstash configuration is reused. No extra service is provisioned. The [Upstash Redis free plan](https://upstash.com/docs/redis/overall/pricing) lists 250 MB and 500,000 commands per month. The coordinator caps the journal at 10,000 operations and performs one idle reconciliation lookup per hourly monitor run. Actual combined usage and the linked account's plan are available in the owner's Upstash console.

The hourly monitor can report an eligible existing Taskmarket payout to the Portal only after independent finality verification, an unfinished purchase-proof task in the authenticated catalog, and a fresh check for prior proof or reward records. It sends a verification request for the existing order. Wizard drafts stay under owner review. Unsupported missions stay in discovery. The dashboard shows identified receipt totals, listed potential rewards, transaction hashes, learning evidence, and shared operation health.

The [Phase 3 ETHPQ research record](research/phase3/README.md) contains the frontier sweep, original source and exact equivalence checker result.
