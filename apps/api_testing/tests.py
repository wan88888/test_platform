from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from .models import ApiCollection, ApiProject, ApiRequest, RequestHistory


class ClearRequestHistoryTests(APITestCase):
    url = '/api/api-testing/histories/clear/'

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username='history-owner')
        cls.other = get_user_model().objects.create_user(username='history-other')
        cls.owned = ApiProject.objects.create(name='Owned', owner=cls.user)
        cls.shared = ApiProject.objects.create(name='Shared', owner=cls.other)
        cls.shared.members.add(cls.user)
        cls.private = ApiProject.objects.create(name='Private', owner=cls.other)
        # Include multiple members to exercise the distinct permission queryset.
        cls.owned.members.add(cls.user, cls.other)
        cls.history_ids = {}
        for project in (cls.owned, cls.shared, cls.private):
            collection = ApiCollection.objects.create(name='Requests', project=project)
            cls.history_ids[project.pk] = []
            for request_type in ('HTTP', 'WEBSOCKET'):
                api_request = ApiRequest.objects.create(
                    name=request_type, collection=collection, request_type=request_type,
                    url='https://example.com', created_by=project.owner,
                )
                for _ in range(12):
                    history = RequestHistory.objects.create(
                        request=api_request, request_data={}, executed_by=project.owner,
                    )
                    cls.history_ids[project.pk].append(history.pk)

    def test_clears_owned_projects_across_pages_and_types(self):
        self.client.force_authenticate(self.user)
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['deleted_count'], 24)
        self.assertCountEqual(
            RequestHistory.objects.values_list('pk', flat=True),
            self.history_ids[self.private.pk] + self.history_ids[self.shared.pk],
        )
        self.assertEqual(ApiRequest.objects.count(), 6)
        self.assertEqual(self.client.post(self.url).data['deleted_count'], 0)

    def test_user_without_project_access_cannot_clear_other_users_history(self):
        outsider = get_user_model().objects.create_user(username='history-outsider')
        self.client.force_authenticate(outsider)
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(RequestHistory.objects.count(), 72)

    def test_requires_authentication(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(RequestHistory.objects.count(), 72)

    def test_get_does_not_delete_history(self):
        self.client.force_authenticate(self.user)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
        self.assertEqual(RequestHistory.objects.count(), 72)

    def test_member_cannot_bypass_clear_with_batch_or_single_delete(self):
        self.client.force_authenticate(self.user)
        owned = self.history_ids[self.owned.pk][0]
        shared = self.history_ids[self.shared.pk][0]
        base = '/api/api-testing/histories/'
        response = self.client.post(base + 'batch-delete/', {'ids': [owned, shared]}, format='json')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.delete(f'{base}{shared}/').status_code, 403)
        self.assertEqual(RequestHistory.objects.count(), 72)
        self.assertEqual(self.client.delete(f'{base}{owned}/').status_code, 204)

    def test_real_execution_retains_only_redacted_diagnostics(self):
        from unittest.mock import patch
        import requests
        import json
        self.client.force_authenticate(self.user)
        req = self.owned.collections.first().requests.first()
        secret = 'test-credential-abc123'
        remote = requests.Response()
        remote.status_code = 200
        remote.headers.update({'Set-Cookie': 'sid=' + secret, 'Content-Type': 'application/json'})
        remote._content = json.dumps({'access_token': secret, 'message': 'hello'}).encode()
        with patch('apps.api_testing.views.requests.request', return_value=remote) as send:
            result = self.client.post(f'/api/api-testing/requests/{req.pk}/execute/', {
                'url': 'https://example.test/?api_key=' + secret,
                'extract_rules': [
                    {'source': 'body', 'path': 'access_token', 'name': 'alias'},
                    {'source': 'body', 'path': 'message', 'name': 'message'},
                ],
                'headers': [{'key': 'Authorization', 'value': 'Bearer ' + secret}],
            }, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(send.call_args.kwargs['headers']['Authorization'], 'Bearer ' + secret)
        self.assertNotIn(secret, result.content.decode())
        history = RequestHistory.objects.get(pk=result.data['id'])
        self.assertNotIn(secret, json.dumps([history.request_data, history.response_data]))
        self.assertEqual(history.response_data['json']['message'], 'hello')
        self.assertEqual([item['value'] for item in history.extract_results], ['******', 'hello'])
        self.assertEqual(result.data['extract_results'], history.extract_results)
        # Simulate an older DB row and a live request definition containing raw secrets.
        RequestHistory.objects.filter(pk=history.pk).update(request_data={'headers': {'COOKIE': secret}})
        req.headers = [{'key': 'X-API-Key', 'value': secret}]
        req.save()
        detail = self.client.get(f'/api/api-testing/histories/{history.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn(secret, detail.content.decode())

    def test_legacy_cleanup_preview_apply_and_repeat(self):
        from django.core.management import call_command
        from io import StringIO
        history = RequestHistory.objects.first()
        rows = RequestHistory.objects.filter(pk=history.pk)
        rows.update(response_data={'headers': {'sEt-CoOkIe': 'private-cookie'}})
        preview = StringIO()
        call_command('redact_api_history', stdout=preview)
        self.assertNotIn('private-cookie', preview.getvalue())
        self.assertEqual(rows.get().response_data['headers']['sEt-CoOkIe'], 'private-cookie')
        call_command('redact_api_history', '--apply', stdout=StringIO())
        self.assertEqual(rows.get().response_data['headers']['sEt-CoOkIe'], '******')
        repeat = StringIO()
        call_command('redact_api_history', '--apply', stdout=repeat)
        self.assertIn('RequestHistory: 已处理 0', repeat.getvalue())

    def test_ai_documentation_only_receives_visible_redacted_request(self):
        from unittest.mock import patch, Mock
        from .models import AIServiceConfig
        self.client.force_authenticate(self.user)
        url = '/api/api-testing/ai-service-configs/extract_documentation/'
        private_req = self.private.collections.first().requests.first()
        self.assertEqual(self.client.post(url, {'request_id': private_req.pk}).status_code, 404)
        req = self.owned.collections.first().requests.first()
        req.headers = {'Authorization': 'private-request-secret'}
        req.save()
        AIServiceConfig.objects.create(role='doc_extractor', is_active=True, created_by=self.user,
                                       api_key='provider-secret')
        response = Mock(status_code=200)
        response.json.return_value = {'choices': [{'message': {'content': 'ok'}}]}
        with patch('apps.api_testing.views.post_with_endpoint_fallback', return_value=('url', response)) as send:
            self.client.post(url, {'request_id': req.pk})
        self.assertNotIn('private-request-secret', str(send.call_args.args[1]))
        self.assertEqual(send.call_args.args[2]['Authorization'], 'Bearer provider-secret')

    def test_member_cannot_erase_history_by_deleting_or_moving_parent(self):
        self.client.force_authenticate(self.user)
        source = self.shared.collections.first()
        req = source.requests.first()
        base = '/api/api-testing/'
        for url in (f'projects/{self.shared.pk}/', f'collections/{source.pk}/', f'requests/{req.pk}/'):
            self.assertEqual(self.client.delete(base + url).status_code, 403)
        move = self.client.patch(base + f'requests/{req.pk}/', {'collection': self.owned.collections.first().pk})
        self.assertEqual(move.status_code, 400)
        self.assertEqual(RequestHistory.objects.count(), 72)
