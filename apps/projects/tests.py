from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.governance.access import PROJECTS, project_model


class ProjectOptionTests(APITestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create(username='owner')
        self.other = get_user_model().objects.create(username='other')
        self.client.force_authenticate(self.owner)

    def test_options_are_scoped_and_not_paginated(self):
        for module in PROJECTS:
            with self.subTest(module=module):
                model = project_model(module)
                model.objects.create(owner=self.other, name='private')
                shared = model.objects.create(owner=self.other, name='shared')
                shared.members.add(self.owner)
                model.objects.bulk_create([model(owner=self.owner, name=f'{module}-{i}') for i in range(24)])
                params = {} if module == 'projects' else {'module': module}
                response = self.client.get('/api/projects/list/', params)
                self.assertEqual(response.status_code, 200)
                options = response.data['results']
                self.assertEqual(len(options), 25)
                self.assertEqual({p['name'] for p in options}, {'shared'} | {f'{module}-{i}' for i in range(24)})
                expected_fields = {'id', 'name', 'status'}
                if module == 'api':
                    expected_fields.add('project_type')
                self.assertEqual(set(options[0]), expected_fields)

    def test_unknown_module_is_rejected(self):
        response = self.client.get('/api/projects/list/', {'module': 'other'})
        self.assertEqual(response.status_code, 400)
