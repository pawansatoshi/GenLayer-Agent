# Mission-monitor recovery

## Verified baseline and retry plan

As of 9 December 2026, the GitHub REST endpoint exposed one successful `schedule` run on `main` with the expected workflow actor. Historical gaps have no run object, so the evidence places the failure before the mission job starts. The workflow remained active. The integration received HTTP 403 for repository Actions settings, and the recorded job proves the configured identity can run. GitHub documents delayed or dropped cron events during load. Per-event delivery evidence for the missing hours is unavailable. [Observed run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48198207482) · [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

The same workflow now requests a primary dispatch at :17 and a second native GitHub dispatch at :43 UTC. The journal records the first complete reconciliation per hour. A second run with the same verified hour restores that journal and exits before contacting the Portal or transaction coordinator. GitHub workflow concurrency serializes journal recovery. Scheduled writes still require the existing reviewed proof path and coordinator. Manual dispatch observes only. Unattributably late deliveries observe without running proof reconciliation. The extra dispatch reuses GitHub-hosted standard runners for the public repository and avoids another scheduling service. [Standard runner billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

Dashboard attribution uses GitHub run creation timestamps, the cron expression recorded in the run title, and a 30-minute delay window. The REST API does not provide the original planned firing time. A success contributes to one UTC hour. The displayed consecutive count starts at the latest settled hour. A complete day requires 24 distinct adjacent successful settled hours. GitHub still controls both native deliveries.

## Portal and task observations

The production account scope check reports field availability only. Owner-level history and rank must come from a supported human account view. The existing Argue.fun proof reporting job completed at 11:48 IST on 7 December. The official partner guide describes a typical 48–72-hour window for reported proof. Use the Portal's own submission timestamp when it is available; the workflow completion is the fallback evidence reference. [Original reporting run](https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/47762719086) · [Partner-task guidance](https://portal-admin.genlayer.foundation/api/v1/agents/skill.md)

The Taskmarket scanner verifies finalized creation and funding for both allowlisted network deployments. The current Base shortlist includes a funded bounty whose brief requires public articles and social posts. It is retained for review. [Official contract registry](https://docs.taskmarket.dev/smart-contracts/overview)
