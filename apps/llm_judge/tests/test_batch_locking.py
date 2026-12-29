from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.llm_judge.models import JudgeBatch


class BatchLockingTests(APITestCase):
    def test_pause_and_resume_without_rubric(self):
        user = get_user_model().objects.create(username='judge')
        self.client.force_authenticate(user)
        batch = JudgeBatch.objects.create(created_by=user, total=1, scored=1)
        url = f'/api/llm-judge/batches/{batch.pk}/'
        for action, expected in [('pause', 'paused'), ('resume', 'completed')]:
            response = self.client.post(f'{url}{action}/')
            self.assertEqual(response.status_code, 200, response.data)
            batch.refresh_from_db()
            self.assertEqual(batch.status, expected)
