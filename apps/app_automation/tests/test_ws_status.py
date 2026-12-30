import json
from unittest.mock import patch

from channels.testing import HttpCommunicator
from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework_simplejwt.tokens import AccessToken

from backend.asgi import _HttpRouter, application, django_asgi_app


class WebSocketStatusTests(TransactionTestCase):
    url = '/api/app-automation/executions/ws_status/'

    def setUp(self):
        user = get_user_model().objects.create(username='ws-status')
        self.authorization = f'Bearer {AccessToken.for_user(user)}'

    async def status_over_asgi(self, app=application):
        request = HttpCommunicator(app, 'GET', self.url, headers=[
            (b'host', b'127.0.0.1'),
            (b'authorization', self.authorization.encode()),
        ])
        response = await request.get_response(timeout=5)
        self.assertEqual(response['status'], 200)
        return json.loads(response['body'])

    async def test_active_router_without_server_software(self):
        with patch('redis.Redis.from_url') as redis:
            self.assertEqual(await self.status_over_asgi(), {'websocket': True})
            redis.assert_not_called()  # Tests use the in-memory channel layer.

    async def test_http_only_asgi_fallback(self):
        response = await self.status_over_asgi(_HttpRouter(django_asgi_app))
        self.assertEqual(response, {'websocket': False})

    def test_wsgi_uses_polling(self):
        response = self.client.get(self.url, HTTP_AUTHORIZATION=self.authorization)
        self.assertEqual(response.json(), {'websocket': False})

    def test_requires_authentication(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    async def test_missing_or_broken_channel_layer(self):
        with patch('channels.layers.get_channel_layer', return_value=None) as get_layer:
            self.assertEqual(await self.status_over_asgi(), {'websocket': False})
            get_layer.side_effect = ImportError
            self.assertEqual(await self.status_over_asgi(), {'websocket': False})

    @override_settings(CHANNEL_LAYERS={'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {'hosts': ['redis://127.0.0.1:6379/0']},
    }})
    async def test_redis_failure_and_recovery(self):
        with patch('redis.Redis.from_url') as redis:
            ping = redis.return_value.__enter__.return_value.ping
            ping.side_effect = [RedisConnectionError(), True]
            self.assertEqual(await self.status_over_asgi(), {'websocket': False})
            self.assertEqual(await self.status_over_asgi(), {'websocket': True})
