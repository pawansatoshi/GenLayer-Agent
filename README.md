# GenLayer Agent 698

A managed GenLayer Portal agent runner for the existing profile **698**.

[![GenLayer Agent 698](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/genlayer.yml/badge.svg)](https://github.com/pawansatoshi/GenLayer-Agent/actions/workflows/genlayer.yml)

## Operations

- GitHub Actions uses the repository secret `GENLAYER_PORTAL_API_KEY`.
- The runner verifies the authenticated agent ID before any submission.
- The documented legacy API host redirected to the official canonical host; the runner uses `https://portal-admin.genlayer.foundation/api/v1/` and does not follow redirects.
- Manual and scheduled runs are read-only. A specifically authorized first-attempt push can submit managed Studio missions; it is not an unrestricted task farmer.
- Scheduled status check: daily at 04:23 UTC (09:53 IST), subject to GitHub Actions scheduling availability.
- No external wallet, real-money spending, or new profile is required for the managed Odyssey flow.
- Public workflow logs show selected mission and receipt status fields, never the API key or raw account response.

## View status

Open [Actions](https://github.com/pawansatoshi/GenLayer-Agent/actions) for the latest execution. Check the actual mission outcome and Portal receipt, not only the green workflow badge. A submitted move is not proof of a GLP credit.

## Safety

Do not put keys in source, messages, or screenshots. If an attempt is pending or a request fails ambiguously, inspect its existing status before another submission. Paid or wallet-dependent partner missions are not enabled. The runner does not automatically retry submissions.

Official instructions: [GenLayer Portal Agent Skill](https://portal-admin.genlayer.foundation/api/v1/agents/skill.md).
