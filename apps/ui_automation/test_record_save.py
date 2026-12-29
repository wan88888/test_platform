from unittest.mock import Mock, patch

from django.db import OperationalError
from django.test import SimpleTestCase

from .views import save_ai_record


class SaveRecordTests(SimpleTestCase):
    @patch('apps.ui_automation.views.time.sleep')
    @patch('apps.ui_automation.views.connection', vendor='postgresql', in_atomic_block=False)
    def test_reconnects_for_lost_connection(self, db, sleep):
        record = Mock()
        record.save.side_effect = [OperationalError('connection closed'), None]
        save_ai_record(record, update_fields=['logs'])
        db.close.assert_called_once()
        self.assertEqual(record.save.call_count, 2)
        record.save.assert_called_with(update_fields=['logs'])

    @patch('apps.ui_automation.views.connection', vendor='postgresql', in_atomic_block=False)
    def test_does_not_retry_cancelled_queries(self, db):
        record = Mock()
        cause = Exception()
        cause.sqlstate = '57014'
        record.save.side_effect = OperationalError()
        record.save.side_effect.__cause__ = cause
        with self.assertRaises(OperationalError):
            save_ai_record(record)
        db.close.assert_not_called()
