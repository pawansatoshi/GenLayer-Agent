import os
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from scripts.agent698 import monitor
from scripts.agent698.ledger import Ledger
from scripts.agent698.schedule import scheduled_hour


class ScheduleRecoveryTests(unittest.TestCase):
    def test_bounded_arrivals_and_fallback_crossing_midnight(self):
        self.assertEqual(scheduled_hour('43 * * * *', '2026-12-10T00:08:00Z'), '2026-12-09T23:00:00+00:00')
        self.assertIsNone(scheduled_hour('17 * * * *', '2026-12-10T00:49:00Z'))
        with self.assertRaises(ValueError):
            scheduled_hour('0 * * * *', '2026-12-10T00:08:00Z')
        with self.assertRaises(ValueError):
            scheduled_hour('43 * * * *', '2026-12-10T00:08:00')

    def test_restored_success_skips_coordinator_and_portal_for_same_hour(self):
        with tempfile.TemporaryDirectory() as temp:
            journal = Path(temp) / 'journal.sqlite3'
            hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
            Ledger(journal).cover_hour(hour.isoformat(), '111')
            args = ['monitor', 'observe', '--journal', str(journal), '--execute-reviewed-free',
                    '--cron', '43 * * * *', '--scheduled-at', hour.replace(minute=45).isoformat()]
            env = {'GENLAYER_PORTAL_API_KEY':'fixture', 'GITHUB_EVENT_NAME':'schedule', 'GITHUB_RUN_ID':'222'}
            with patch.dict(os.environ, env), patch('sys.argv', args), patch.object(monitor, 'Coordinator') as coordination, \
                    patch.object(monitor, 'collect') as collect, patch('builtins.print') as result:
                monitor.main()
                result.assert_called_once()
                self.assertIn('already_covered', result.call_args.args[0])
                coordination.assert_not_called()
                collect.assert_not_called()

    def test_retry_recovers_unavailable_coordinator_and_pending_proof(self):
        for error in (True, False):
            with self.subTest(coordinator_unavailable=error), tempfile.TemporaryDirectory() as temp:
                journal = Path(temp) / 'journal.sqlite3'
                hour = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
                args = ['monitor', 'observe', '--journal', str(journal), '--execute-reviewed-free']
                env = {'GENLAYER_PORTAL_API_KEY': 'fixture', 'GITHUB_EVENT_NAME': 'schedule',
                       'GITHUB_ACTIONS': 'true', 'GITHUB_RUN_ID': '111'}
                row = {'state': 'settlement_verified', 'next': 'verify_existing_settlement_proof'}
                incomplete = {**row, 'execution': 'reconcile_existing_operation'} if not error else row
                with patch.dict(os.environ, env), patch.object(monitor, 'Coordinator') as coordination, \
                        patch.object(monitor, 'collect', side_effect=[{'task': incomplete}, {'task': row}]), \
                        patch('builtins.print'):
                    request = coordination.return_value.request
                    request.side_effect = [monitor.CoordinationError() if error else {'stage': 'idle'}, {'stage': 'idle'}]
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
