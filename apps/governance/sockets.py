from channels.db import database_sync_to_async
from django.apps import apps

from .access import scoped


@database_sync_to_async
def can_subscribe(scope, model):
    user = scope.get('user')
    if not user or not user.is_authenticated:
        return False
    pk = scope['url_route']['kwargs']['execution_id']
    return scoped(apps.get_model(model).objects.filter(pk=pk), user).exists()
