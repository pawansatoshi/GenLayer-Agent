import json
import os
import shutil
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.agent698 import monitor
from scripts.agent698.ledger import Ledger
from scripts.agent698.schedule import scheduled_hour
from scripts.agent698.sources import SourceError, WALLET

PROFILE = {"agent":{"id":698,"wallet_address":WALLET}}


class ScheduleRecoveryTests(unittest.TestCase):
    def test_bounded_arrivals_and_fallback_crossing_midnight(self):
        self.assertEqual(scheduled_hour('43 * * * *', '2026-12-10T00:08:00Z'), '2026-12-09T23:00:00+00:00')
        self.assertIsNone(scheduled_hour('17 * * * *', '2026-12-10T00:49:00Z'))
        with self.assertRaises(ValueError):
            scheduled_hour('0 * * * *', '2026-12-10T00:08:00Z')
        with self.assertRaises(ValueError):
            scheduled_hour('43 * * * *', '2026-12-10T00:08:00')

    def test_restored_success_checks_identity_and_skips_reconciliation_for_same_hour(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = Path(temp) / 'journal.sqlite3'
            hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
            Ledger(journal).cover_hour(hour.isoformat(), '111')
            args = ['monitor', 'observe', '--journal', str(journal), '--execute-reviewed-free',
                    '--cron', '43 * * * *', '--scheduled-at', hour.replace(minute=45).isoformat()]
            env = {'GENLAYER_PORTAL_API_KEY':'fixture', 'GITHUB_EVENT_NAME':'schedule', 'GITHUB_RUN_ID':'222'}
            with patch.dict(os.environ, env), patch('sys.argv', args), patch.object(monitor, 'Coordinator') as coordination, \
                    patch.object(monitor, 'portal', return_value=PROFILE) as portal, \
                    patch.object(monitor, 'collect') as collect, patch('builtins.print') as result:
                monitor.main()
                result.assert_called_once()
                self.assertIn('already_covered', result.call_args.args[0])
                portal.assert_called_once_with('fixture', 'agents/me/')
                coordination.assert_not_called()
                collect.assert_not_called()

    def test_retry_recovers_coordinator_proof_and_portal_failures(self):
        for failure in ('coordination', 'proof', 'portal'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temp:
                journal = Path(temp) / 'journal.sqlite3'
                hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
                args = ['monitor', 'observe', '--journal', str(journal), '--execute-reviewed-free']
                env = {'GENLAYER_PORTAL_API_KEY': 'fixture', 'GITHUB_EVENT_NAME': 'schedule',
                       'GITHUB_ACTIONS': 'true', 'GITHUB_RUN_ID': '111'}
                row = {'state': 'settlement_verified', 'next': 'verify_existing_settlement_proof'}
                incomplete = {**row, **{
                    'coordination': {}, 'proof': {'execution': 'reconcile_existing_operation'},
                    'portal': {'portal_review': 'source_unavailable'},
                }[failure]}
                with patch.dict(os.environ, env), patch.object(monitor, 'Coordinator') as coordination, \
                        patch.object(monitor, 'portal', return_value=PROFILE), \
                        patch.object(monitor, 'collect', side_effect=[{'task': incomplete}, {'task': row}]), \
                        patch('builtins.print'):
                    request = coordination.return_value.request
                    request.side_effect = [monitor.CoordinationError() if failure == 'coordination' else {'stage': 'idle'},
                                           {'stage': 'idle'}]
                    with patch('sys.argv', [*args, '--cron', '17 * * * *', '--scheduled-at',
                                            hour.replace(minute=18).isoformat()]), self.assertRaisesRegex(
                        SystemExit, 'reconciliation incomplete'
                    ):
                        monitor.main()
                    self.assertIsNone(Ledger(journal).covered_hour(hour.isoformat()))
                    with patch.dict(os.environ, {'GITHUB_RUN_ID': '222'}), patch(
                        'sys.argv', [*args, '--cron', '43 * * * *', '--scheduled-at', hour.replace(minute=44).isoformat()]
                    ):
                        monitor.main()
                    self.assertEqual(Ledger(journal).covered_hour(hour.isoformat()), '222')
                    self.assertEqual([call.args for call in request.call_args_list], [('reconcile',), ('reconcile',)])
                    totals = Ledger(journal).metrics()['by_trigger']['schedule']
                    self.assertEqual(totals['failed_reads'], int(failure == 'portal'))

    def test_invalid_identity_or_expired_credential_has_no_coordinator_or_journal_writes(self):
        for value, error in (({"agent":{"id":699,"wallet_address":WALLET}}, None),
                             ({"agent":{"id":698,"wallet_address":"0x"+"a"*40}}, None),
                             (None,SourceError("Upstream returned HTTP 401"))):
            with self.subTest(value=value):
                read=Mock(return_value=value,side_effect=error)
                ledger, coordinator, submit=Mock(),Mock(),Mock()
                with self.assertRaises(SourceError):
                    monitor.observe_run(read, "unused.sqlite3", "hour", True, submit,
                                        ledger_factory=ledger, coordinator_factory=coordinator)
                read.assert_called_once_with("agents/me/")
                for write in (ledger,coordinator,submit):
                    write.assert_not_called()

    def test_wizard_contract_migration_is_a_read_only_review_state(self):
        from scripts.agent698 import missions

        state={"chain":{"chain_id":61999,"rpc_url":"https://studio.genlayer.com/api",
                       "contract_address":"0x"+"a"*40},
               "user":{"attempts_left_today":5,"bounty_won":False,"current_attempt":None},
               "is_active":True}
        review=missions.studio_observation("wizard",state,{"current_attempt":None})
        self.assertEqual(review.state,"contract_review_required")
        self.assertEqual(review.evidence["attempts_left"],5)
        self.assertEqual(review.next_step,"review_official_wizard_contract")
        state["chain"]["chain_id"]=1
        with self.assertRaises(SourceError):
            missions.studio_observation("wizard",state,{"current_attempt":None})

    def test_unsettled_proof_cache_expires_between_hourly_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            ledger = Ledger(Path(temp) / 'journal.sqlite3')
            ledger.record_proof_review('pending', 'pending', None)
            ledger.record_proof_review('credited', 'verified', 150)
            with ledger.connection() as db:
                db.execute("UPDATE portal_proof_reviews SET checked_at=strftime('%Y-%m-%dT%H:%M:%S+00:00','now','-1 hour')")
            self.assertIsNone(ledger.recent_proof_review('pending'))
            self.assertEqual(ledger.recent_proof_review('credited')[:2], ('verified', 150))

    def test_artifact_restore_paginates_and_rejects_artifacts_from_another_workflow(self):
        script = Path(__file__).resolve().parents[1] / 'scripts/agent698/restore-mission-journal.sh'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fake_gh = root / 'gh'
            fake_gh.write_text('''#!/bin/bash
case "$1 $2" in
  "api "*"/workflows/mission-monitor.yml") echo 45 ;;
  "api "*"/actions/artifacts?name=mission-journal&per_page=100&page=1") cat "$RUNNER_TEMP/first.json" ;;
  "api "*"/actions/artifacts?name=mission-journal&per_page=100&page=2") cat "$RUNNER_TEMP/second.json" ;;
  "api "*"/runs/333") cat "$RUNNER_TEMP/untrusted.json" ;;
  "api "*"/runs/222") cat "$RUNNER_TEMP/failed.json" ;;
  "api "*"/runs/111") cat "$RUNNER_TEMP/older.json" ;;
  "run download") echo "$3" > "$9/journal.sqlite3" ;;
  *) exit 9 ;;
esac
''')
            fake_gh.chmod(0o700)
            artifact = {'name': 'mission-journal', 'expired': False, 'size_in_bytes': 32}
            run = {'workflow_id': 45, 'status': 'completed', 'head_branch': 'main', 'event': 'schedule',
                   'head_repository': {'full_name': 'owner/repo'}}
            for key, value in {
                'first': {'total_count': 101, 'artifacts': [
                    {**artifact, 'created_at': '2026-12-10T05:00:00Z', 'workflow_run': {'id': 333, 'head_branch': 'main'}},
                    {**artifact, 'created_at': '2026-12-10T03:00:00Z', 'workflow_run': {'id': 111, 'head_branch': 'main'}},
                ]},
                'second': {'total_count': 101, 'artifacts': [
                    {**artifact, 'created_at': '2026-12-10T04:00:00Z', 'workflow_run': {'id': 222, 'head_branch': 'main'}},
                ]},
                'untrusted': {**run, 'id': 333, 'workflow_id': 99, 'conclusion': 'success'},
                'failed': {**run, 'id': 222, 'conclusion': 'failure'},
                'older': {**run, 'id': 111, 'conclusion': 'success'},
            }.items():
                (root / f'{key}.json').write_text(json.dumps(value))
            env = {**os.environ, 'PATH': f'{root}:{os.environ["PATH"]}', 'RUNNER_TEMP': str(root),
                   'GITHUB_REPOSITORY': 'owner/repo'}
            subprocess.run([shutil.which('bash'), str(script)], check=True, env=env)
            self.assertEqual((root / 'mission-state/journal.sqlite3').read_text().strip(), '222')

class TransportTests(unittest.TestCase):
    def test_rate_limited_reads_wait_for_a_new_cycle_and_transient_retry_is_bounded(self):
        from scripts.agent698 import sources

        with patch.object(sources,'_reply',side_effect=SourceError("Upstream returned HTTP 429")) as call, \
                patch.object(sources.time,'sleep') as sleep:
            with self.assertRaises(SourceError):
                sources.get_json("https://portal-admin.genlayer.foundation/api/v1/agents/me/")
            self.assertEqual(call.call_count,1)
            sleep.assert_not_called()
        temporary=SourceError("Upstream returned HTTP 503",transient=True)
        with patch.object(sources,'_reply',side_effect=[temporary,temporary]) as call, \
                patch.object(sources.time,'sleep') as sleep:
            with self.assertRaises(SourceError):
                sources.get_json("https://portal-admin.genlayer.foundation/api/v1/agents/me/")
            self.assertEqual(call.call_count,2)
            sleep.assert_called_once_with(1)
