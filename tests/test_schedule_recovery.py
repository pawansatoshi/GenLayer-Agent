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
