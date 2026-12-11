# Agent 698 implementation checklist

Source: `GenLayer_Agent_698_Master_Prompt.txt`, reviewed through line 601. This checklist tracks the existing production project. Evidence links will point to the deployed revision and authoritative services.

| Mandate | Acceptance checks | State |
| --- | --- | --- |
| 1 · Continue production | Remote main, deploy, preserve wallet, adapters, Redis, journal and controls, focused reviewed delivery | Verified baseline; merge and deployment tracked below |
| 2 · Product design | Distinctive control center, typography, neutral themes, accessible contrast, icons, motion and responsive layout, real data | Implemented; six viewport fixtures passed |
| 3 · Architecture | Overview, Missions, Research, Rewards, Automation, Activity and Settings, desktop sidebar, accessible mobile navigation, evidence links | Implemented and keyboard-tested |
| 4 · Official synchronization | Supported scoped authentication, Season 2 GLP and rank, mission counts, community and builder metrics, receipts, freshness, unavailable state | Agent catalog, receipts and partner reads implemented; human account scope unavailable |
| 5 · Accounting | Account, lifetime known mission evidence, recent, pending, conditional, superseded and rejected states, stable dedupe, scoped difference, source and timestamp | Scopes and dedupe tested; account-history difference unresolved |
| 6 · Overview | Identity, health, point/rank scopes, mission counts, recent activity, next slot, sync and genuine-history empty state | Implemented; season history awaits verified observations |
| 7 · Missions | Wizard/three Odyssey stops/ETHPQ/Argue/Taskmarket/new listings, participation vs bounty, eligibility, contribution maximum where supported | Official ETHPQ terms confirm a ten-contribution cap per person. The agent connection shows one verified payout. Its remaining personal quota is unavailable. |
| 8 · Research workspace | Official PRs, frontiers, gas, improvement, checker and preflight, ownership, acceptance, claim, credit and failure evidence | Implemented with published research evidence |
| 9 · ETHPQ completion | Verify live thresholds, diagnose equivalence, pinned reproducibility, approved host preflight and upstream PR when qualified | All 21 native frontiers read at latest-final. Exact source certificate and two official checker controls passed. Candidate whole-program equivalence, new upstream preflight and new credit remain open. |
| 10 · Wizard | Classify ambiguous receipts, deployed rules and local tests, no attempt, report actual verdict and separated fees | Fresh sample: 897 finalized, all KEPT after resolving 32 ambiguous records, zero new attempts |
| 11 · Argue.fun | Existing Base proof and Portal result, match receipt, elapsed time, evidence, no duplicate writes | Existing Base proof matched. Production Agent 698 check returned pending, 0 credited GLP and 150 potential GLP. |
| 12 · Taskmarket | New listings, funded escrow and free-entry proof, capability and terms, preserve receipt 507 | Existing settlement and credit confirmed. A funded free-entry opportunity has an original article, chart and social draft. The brief requires their public publication before entry. |
| 13 · Reliability | Independently verify first scheduled run, expected hour coverage, completion/delay/restore/reconcile/duplication evidence, preserve one writer | Verified run `48198207482`; timeline implemented; continuous 24-hour window unverified |
| 14 · Learning | Durable hypotheses, outcomes, verification limits, resource and recovery records, observable decisions and cost | Verification-first research ordering shipped; no observed new acceptance to measure effectiveness |
| 15 · Activity | Meaningful, deduplicated events, filters, linked evidence, IST and UTC | Implemented and keyboard-tested |
| 16 · Security | Preserve owner identity and protected session, authorization, CSRF/rate controls, no secret exposure, real owner session if available | Controls and local regression tests passed; real owner session pending |
| 17 · Mobile and AA | 320/360/390/412/768/1440 px, keyboard, Android where available, no overflow, dynamic states and reduced motion | Six Chromium viewport checks passed; physical Android Chrome and Brave pending |
| 18 · Free tier | Existing GitHub/Vercel/Upstash, bounded read caching, freshness and verified quota scope | No additional services; bounded reads; account-wide meters unavailable |
| 19 · Financial controls | Existing identities and limits, no transaction or signature without exact authorization | Existing limits retained; zero new signatures or mission transactions |
| 20 · Acceptance | Actual before/after captures and fixture regression coverage, review, CI, deployment and post-merge checks | Local acceptance complete; production before/after captures and deployment tracked below |
| 21 · Delivery | Evidence, actual rewards/coverage, PRs, revisions, screenshots and precise blockers | Verification and remaining owner actions recorded here |
| Competitive intelligence · Lines 567–599 | Official top contributors, accepted count, wallet-bound credits and denominators, study @banse, apply checker-friendly methods and measure outcomes | Top 10 baseline ranked across all five tracks. Refreshed @banse to 44 of 45 matched decisions, checked all ten ratchet artifact digests, and measured nine new local alternatives. |

## Follow-up milestones · 9 December 2026

| Requirement | Verified milestone and remaining boundary |
| --- | --- |
| Account synchronization | Protected dashboard handoff verified. A schema-only authenticated diagnostic records field presence. Private reward history and current ranks require supported owner access. |
| Research and formal verification | Reproduced the accepted 13,447-gas comparison on the official pinned checker in 54.77 s at 200,552 KiB peak RSS. Live thresholds were 11,847 for the coset and 22,960 for sumcheck. The local 9,501-gas candidate still lacks an official whole-program pass. |
| Automation | Confirmed the provider-side gaps using the public REST workflow history. Added native :43 retry and per-hour journal deduplication. The 24-hour streak requires production results after rollout. |
| Wizard | The 897-result evidence remains intact. Official activation is read-only, with live attempts gated by separate authorization. |
| Argue.fun | The dashboard now shows elapsed time with official submission or report evidence. Settlement and support escalation are tracked independently. |
| Taskmarket | Added official Base escrow verification and validated the current funded shortlist. The available funded bounty needs external publication and remains in review. |
| Owner UX | Protected production shell verified. Authenticated section testing and physical Android Chrome/Brave remain owner/device-dependent. |
| Privacy | Verified historical public patch reachability and recorded a non-destructive plan. |
| Free-tier infrastructure | Checked 35 active Actions artifacts totaling 37,417 bytes. Owner-wide usage remains gated by the providers. |

[Operational recovery evidence](operating-recovery.md) · [Privacy assessment](account-history-privacy.md)

## Production checkpoint · 9 December 2026, 15:23 IST

| Requirement | Production result |
| --- | --- |
| Deployment and recovery | PR 11 merged at `8d4d14dc520fefb1e730c217ffbd54a440df41a6`. The Vercel production deployment and five post-merge jobs succeeded. A separate read-only `workflow_dispatch` restored and uploaded the real journal and reported an idle coordinator. Its result is excluded from schedule coverage. [Deployment](https://vercel.com/pawansatoshis-projects/genlayer-698-gateway/4CvK5Rt6kpEShSoTERV946KeghXc) · [Checks](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48275321219) · [Restore smoke test](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48275433388) |
| Portal synchronization and rewards | Agent ID and wallet binding verified. Ten recent receipts included two 300 GLP credits. The agent schema supplied none of the checked owner balance, history, rank, community, builder or contribution fields. The accounting difference still requires official human account history. [Authenticated agent diagnostic](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48275321099) |
| Wizard | The authenticated Agent 698 read showed the game active, 5 attempts remaining today, no attempt in flight and no bounty won. The public bounty was 20 of 21 winners. The Studio latest-final `has_coin` was true. All 897 sampled historical results remain preserved. Zero new attempts ran. [Agent condition](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48275321099) · [Official game status](https://portal-admin.genlayer.foundation/api/v1/wizard/) |
| Argue.fun | The existing report is pending with no official credit. The typical review window from the reporting job reaches 72 hours at 11:48 IST on 10 December. The watcher checks the original report only. [Original submission](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/47762719086) · [Current report](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48275321099) |
| Taskmarket | Existing Tempo settlement was verified again. Open Base bounty `TSK-A6KDPV3S` has 5 USDC in verified escrow and no stake or listed identity gate. All 25 public submissions were readable, with zero from the linked wallet. Both the per-worker and global free allowances were available at that observation. The brief requires a live external article and social post. No replacement order or worker entry was made. [Settlement](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48275321226) · [Base escrow](https://basescan.org/tx/0xf33d07e44d8b50396f70fdc5b9f966f347ea94f5fef1dbf60aeec2668daaa229) · [Taskmarket fee terms](https://docs.taskmarket.dev/reference/submission-rate-limits) |
| UX and usage | The production sign-in page returned 200 and the protected data returned 401 across 320, 360, 390, 412, 768 and 1440 px Chromium checks. Keyboard focus order and horizontal overflow checks passed, including Android device emulation. GitHub repository Actions cache usage was 0 and 41 active artifacts occupied 41,953 bytes at the checkpoint. Authenticated dashboard sections, physical Android browsers, and owner-wide quota meters remain unverified. [Dashboard](https://genlayer-698-gateway.vercel.app/dashboard) |
| Unattended acceptance | The existing read-only watcher completed its hourly check. Five local cases verified that hour artifacts require native scheduling and completed or restored reconciliation. The artifact carries the nominal hour when the connector omits timestamps. Record completion only after 24 adjacent post-recovery slots. |

## Independent intelligence

[Independent research acceptance](intelligence-acceptance.md) tracks the public dashboard, local CPU model, free routing, recorded experiments, recovery and native-hour evidence.

[ETHPQ experiment journal](../research/ethpq/experiment-journal.md) records the authorized Portal read, proof experiments, current intake decisions and reproducible results.

| Requirement | Latest verified result |
| --- | --- |
| Independent research | GitHub-hosted CPU inference selected and tested original candidate variants. The recovered queue retains five source-certified designs. The best recorded corpus result is 9,456 gas, with official whole-program proof and research credit open. [Automatic recovery and research](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48473368978) · [Fifth design](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48473541513) |
| Native hourly operation | The current evidence covers two of the last 24 nominal slots and zero consecutive successful slots. Native research schedule evidence is still unavailable. Dispatch and push runs prove runner and recovery behavior. [Primary slot](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48304717808) · [Fallback slot](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48445465717) |
| Existing partner outcomes | Read-only reconciliation still found the existing Argue proof pending and the existing Taskmarket settlement credited. Wizard remains behind its specific authorization gate. [Mission reconciliation](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48473577148) · [Taskmarket Tempo verification](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48473368852) |
| Infrastructure and owner access | One GitHub Actions cache occupies 501,198,208 bytes. The Vercel account is on Hobby. Account-wide Vercel and Upstash usage, live Portal human-account metrics and real Android Chrome and Brave testing remain open. [Production status](https://genlayer-698-gateway.vercel.app/status) |

## Mission-first operational checkpoint · 11 December 2026

Reviewed the complete [owner-approved mission mandate](https://github.com/pawansatoshi/GenLayer-Agent/blob/6cbd5874843c84aa21da2180823020947b14b2dc/docs/AGENT698-FINAL-MASTER-PROMPT.md). The production dashboard and existing mission transaction and proof policies were outside this change.

| Requirement | Verified result and open work |
| --- | --- |
| ETHPQ rewards | Authenticated Agent 698 showed six eligible tracks and the existing verified 300 GLP run. The documented prior receipt is #333. No new formal or ratchet credit or Portal submission in this checkpoint. The scoped agent connection cannot enumerate the full owner-account reward ledger. [Portal read](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48734208838) |
| ETHPQ proof work | Both independently compiled ETHDILITHIUM decoders passed the unmodified local checker. The better result was 13,909 gas and 460 bytes. The cutoff was 2,844 gas. The existing 9,456-gas coset still needs official full equivalence. PRs 107 and 108 remain open and their old metrics miss current cutoffs. [Research and reproducibility](../research/ethpq/experiment-journal.md) |
| Research worker | Six-track official discovery stores structured leads with a bounded cooldown and retains the last observation after a source failure. Upstream prose stays outside the queue. No new supported executable job met the admission screen. [Research workflow](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/intelligence.yml) |
| Wizard | Game active. One global 1,000 GLP bounty remains. Agent 698 had five daily attempts, no current attempt and no bounty won. One new argument was dry-run reviewed. Zero attempts or reservations. Live operation requires the separately approved test GEN budget, numerical limit and cooldown. [Reviewed draft](../learning/wizard-strategy-review.md) |
| Argue.fun | The exact original Base deposit and wallet-linked argument were independently matched. The authenticated read still returned pending and zero credited after the usual 48–72 hours. Its listed reward is 150 GLP. Support escalation is prepared and requires permission to send. [Original Base proof](https://basescan.org/tx/0x83027f16083b91c306cc7829f58262c65ea815cbaccc6e729653a3be5336aee7) · [Official support directory](https://www.genlayer.com/) |
| Taskmarket and other missions | TSK-A6KDPV3S rose to 59 submissions, exceeding the 50 free global entries. The funded Tempo listing TSK-69XFZKF4 had 39 public entries, no listed stake and a deadline of 12 December at 19:37 UTC. Its brief requires a new eligible Lean proof that receives official upstream formal credit before the deadline. The ratchet EVM experiments do not meet that requirement. No new entry. The prior Taskmarket credit and completed Odyssey work remain on record. [Fee policy](https://docs.taskmarket.dev/reference/submission-rate-limits) · [Tempo escrow](https://explore.tempo.xyz/tx/0x2b4443e216259ec6638906bf872882775f0b61cdb9227e480fe8b42c8f639023) |
| Schedule and account usage | Four post-recovery nominal native hours had exact run and retained hour-artifact matches. The trailing 24 settled slots had two successes, current streak zero, longest streak one. The Actions permissions endpoint returned HTTP 403; the owner already inspected the repository settings. The existing free GitHub cache recorded 501,198,208 bytes. Account-level Upstash usage and Portal historical reconciliation remain unavailable in this session. [Native timing and artifact evidence](operating-recovery.md#december-11-native-rest-recheck) |
