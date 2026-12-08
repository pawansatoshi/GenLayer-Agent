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
