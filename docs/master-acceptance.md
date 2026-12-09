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
| 7 · Missions | Wizard/three Odyssey stops/ETHPQ/Argue/Taskmarket/new listings, participation vs bounty, eligibility, contribution maximum where supported | Implemented; official individual ETHPQ maximum unavailable |
| 8 · Research workspace | Official PRs, frontiers, gas, improvement, checker and preflight, ownership, acceptance, claim, credit and failure evidence | Implemented with published research evidence |
| 9 · ETHPQ completion | Verify live thresholds, diagnose equivalence, pinned reproducibility, approved host preflight and upstream PR when qualified | All 21 native frontiers read at latest-final. Exact source certificate and two official checker controls passed. Candidate whole-program equivalence, new upstream preflight and new credit remain open. |
| 10 · Wizard | Classify ambiguous receipts, deployed rules and local tests, no attempt, report actual verdict and separated fees | Fresh sample: 897 finalized, all KEPT after resolving 32 ambiguous records, zero new attempts |
| 11 · Argue.fun | Existing Base proof and Portal result, match receipt, elapsed time, evidence, no duplicate writes | Base proof matched; latest live Portal result requires owner session |
| 12 · Taskmarket | New listings, funded escrow and free-entry proof, capability and terms, preserve receipt 507 | Fresh bounded scan; downstream eligibility or funding blocked worker entry |
| 13 · Reliability | Independently verify first scheduled run, expected hour coverage, completion/delay/restore/reconcile/duplication evidence, preserve one writer | Verified run `48198207482`; timeline implemented; continuous 24-hour window unverified |
| 14 · Learning | Durable hypotheses, outcomes, verification limits, resource and recovery records, observable decisions and cost | Verification-first research ordering shipped; no observed new acceptance to measure effectiveness |
| 15 · Activity | Meaningful, deduplicated events, filters, linked evidence, IST and UTC | Implemented and keyboard-tested |
| 16 · Security | Preserve owner identity and protected session, authorization, CSRF/rate controls, no secret exposure, real owner session if available | Controls and local regression tests passed; real owner session pending |
| 17 · Mobile and AA | 320/360/390/412/768/1440 px, keyboard, Android where available, no overflow, dynamic states and reduced motion | Six Chromium viewport checks passed; physical Android Chrome and Brave pending |
| 18 · Free tier | Existing GitHub/Vercel/Upstash, bounded read caching, freshness and verified quota scope | No additional services; bounded reads; account-wide meters unavailable |
| 19 · Financial controls | Existing identities and limits, no transaction or signature without exact authorization | Existing limits retained; zero new signatures or mission transactions |
| 20 · Acceptance | Actual before/after captures and fixture regression coverage, review, CI, deployment and post-merge checks | Local acceptance complete; production before/after captures and deployment tracked below |
| 21 · Delivery | Evidence, actual rewards/coverage, PRs, revisions, screenshots and precise blockers | Verification and remaining owner actions recorded here |
| Competitive intelligence · Lines 567–599 | Official top contributors, accepted count, wallet-bound credits and denominators, study @banse, apply checker-friendly methods and measure outcomes | Top 10 matched and ranked across all five tracks; 59 unmatched excluded; scanner updated |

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
