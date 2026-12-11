# Mission-monitor recovery

## Verified baseline and retry plan

As of 9 December 2026, the GitHub REST endpoint exposed one successful `schedule` run on `main` with the expected workflow actor. Historical gaps have no run object, so the evidence places the failure before the mission job starts. The workflow remained active. The integration received HTTP 403 for repository Actions settings, and the recorded job proves the configured identity can run. GitHub documents delayed or dropped cron events during load. Per-event delivery evidence for the missing hours is unavailable. [Observed run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48198207482) · [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

The same workflow now requests a primary dispatch at :17 and a second native GitHub dispatch at :43 UTC. The journal records the first complete reconciliation per hour. A second run with the same verified hour restores that journal and exits before contacting the Portal or transaction coordinator. Incomplete runs publish their observations for the next run while leaving the hour open for retry. GitHub workflow concurrency serializes journal recovery. Scheduled writes still require the existing reviewed proof path and coordinator. Manual dispatch observes only. Unattributably late deliveries observe without running proof reconciliation. The extra dispatch reuses GitHub-hosted standard runners for the public repository and avoids another scheduling service. [Standard runner billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

Dashboard attribution uses GitHub run creation timestamps, the cron expression recorded in the run title, and a 30-minute delay window. The REST API does not provide the original planned firing time. A success contributes to one UTC hour. The displayed consecutive count starts at the latest settled hour. A complete day requires 24 distinct adjacent successful settled hours. GitHub still controls both native deliveries.

The GitHub connector returns the run ID and conclusion for a scheduled event, and its run summary omits the creation time and cron-specific run title. Eligible native runs publish a small `mission-hour-YYYY-MM-DDTHHZ` artifact containing only the nominal hour and original reconciliation run ID. This gives the read-only watcher an independently retrievable slot label and keeps manual, incomplete and unattributable runs out of the evidence stream. Primary and retry can attest the same hour, so the watcher counts each label once.

## Portal and task observations

The production account scope check reports field availability only. Owner-level history and rank must come from a supported human account view. The existing Argue.fun proof reporting job completed at 11:48 IST on 7 December. The official partner guide describes a typical 48–72-hour window for reported proof. Use the Portal's own submission timestamp when it is available; the workflow completion is the fallback evidence reference. An unsettled result is refreshed after 45 minutes and a failed Portal lookup leaves the current hour open for the native retry. [Original reporting run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/47762719086) · [Partner-task guidance](https://portal-admin.genlayer.foundation/api/v1/agents/skill.md)

The Taskmarket scanner verifies finalized creation and funding for both allowlisted network deployments. The current Base shortlist includes a funded bounty whose brief requires public articles and social posts. It is retained for review. [Official contract registry](https://docs.taskmarket.dev/smart-contracts/overview)

## December 11 native REST recheck

GitHub's workflow-run metadata, job results and retained artifact listings for the four post-recovery slots matched workflow ID `445302174`, main, `schedule`, attempt 1, success, and the expected repository owner. Journal restore, reconciliation, and both retained uploads completed. The artifact names encode the nominal UTC hours. All four retained `mission-hour.json` bodies were read through GitHub's supported artifact download. Each `nominal_hour` and `reconciled_run` matched the hour and original run below.

| Nominal UTC hour | IST hour starts | Native event created UTC | Cron UTC | Hour-evidence artifact | Run |
| --- | --- | --- | --- | --- | --- |
| 9 Dec 12:00 | 9 Dec 17:30 | 12:44:24 | :17 | `mission-hour-2026-12-09T12Z` (16284688277) | [48304717808](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48304717808) |
| 10 Dec 00:00 | 10 Dec 05:30 | 01:05:38 | :43 | `mission-hour-2026-12-10T00Z` (16354048108) | [48445465717](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48445465717) |
| 10 Dec 15:00 | 10 Dec 20:30 | 15:59:09 | :43 | `mission-hour-2026-12-10T15Z` (16423778267) | [48586953869](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48586953869) |
| 10 Dec 19:00 | 11 Dec 00:30 | 19:37:46 | :17 | `mission-hour-2026-12-10T19Z` (16448230352) | [48630389836](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48630389836) |

The cumulative total was four. The latest 24 settled slots had two successes. The current streak was zero and the longest was one. Run 48469561668 arrived 50 minutes and 26 seconds after its retry trigger and has no hour artifact. Independent research run 48635186998 is evidence for the research workflow. Both are excluded from mission-monitor coverage. GitHub reported an Actions incident overlapping one missed trigger on December 10. The native event history also shows gaps outside that period. No monitored schedule, proof writer or separate read-only watcher changed. [Late run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48469561668) · [Research schedule](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48635186998) · [GitHub incident](https://stspg.io/63dlnl09zxzw)
