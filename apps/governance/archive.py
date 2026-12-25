"""Deliver immutable audit snapshots after commit. Failed deliveries remain pending."""
import logging
import os
import secrets
import re
from datetime import timezone as utc
from pathlib import Path
from urllib.parse import urlsplit

import portalocker
import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .ledger import IntegrityError, Ledger, canonical, fingerprint
from .models import AuditEvent

logger = logging.getLogger(__name__)
BATCH = 100


def local_ledger():
    directory = Path(settings.AUDIT_STORE_LOCAL)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    ledger_key = directory / 'signing.key'
    with portalocker.Lock(str(directory / 'init.lock'), timeout=5):
        if not ledger_key.exists() and not (directory / 'events.sqlite3').exists():
            with os.fdopen(os.open(ledger_key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
                f.write(secrets.token_bytes(32))
            Ledger(directory, ledger_key.read_bytes()).initialize()
        return Ledger(directory, ledger_key.read_bytes())


def remote_configured():
    try:
        url = urlsplit(settings.AUDIT_STORE_URL)
    except ValueError:
        return False
    token = settings.AUDIT_STORE_TOKEN
    return bool(url.scheme == 'https' and url.hostname and not (url.username or url.query or url.fragment)
                and len(token) >= 32 and token != settings.SECRET_KEY)


def call(operation, payload):
    if settings.AUDIT_STORE_LOCAL:
        return getattr(local_ledger(), operation)(payload)
    url, token = settings.AUDIT_STORE_URL, settings.AUDIT_STORE_TOKEN
    if not remote_configured():
        raise RuntimeError('Independent audit service requires HTTPS and a dedicated token')
    response = requests.post(f'{url}/{operation}', data=canonical(payload).encode(),
                             headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'},
                             timeout=(2, 15 if operation == 'verify' else 5), allow_redirects=False)
    if response.status_code == 409:
        raise IntegrityError('Archive integrity check failed')
    if response.status_code != 200:
        raise RuntimeError('Audit collector unavailable')
    result = response.json()
    if operation in ('append', 'verify'):
        count, head = result.get('count'), result.get('head')
        minimum = len(payload) if operation == 'append' else 0
        if (type(count) is not int or count < minimum or not isinstance(head, str)
                or (count == 0 and head) or (count and not re.fullmatch('[0-9a-f]{64}', head))):
            raise RuntimeError('Invalid audit receipt')
    if operation == 'compare' and result.get('matched') != len(payload):
        raise IntegrityError('Incomplete archive comparison')
    return result


def snapshot(row):
    return dict(archive_id=str(row.archive_id), created_at=row.created_at.astimezone(utc.utc).isoformat(),
                actor_id=row.actor_id, actor=row.actor, module=row.module, project_id=row.project_id,
                resource=row.resource, resource_id=row.resource_id, action=row.action, method=row.method,
                status=row.status, details=row.details)


def deliver(batch):
    call('append', batch)
    AuditEvent.objects.filter(archive_id__in=[event['archive_id'] for event in batch],
                              archived_at=None).update(archived_at=timezone.now())


def record(events):
    with transaction.atomic():
        AuditEvent.objects.bulk_create(events)
        snapshots = [snapshot(row) for row in events]

        def forward():
            try:
                for start in range(0, len(snapshots), BATCH):
                    deliver(snapshots[start:start+BATCH])
            except Exception as exc:
                logger.error('Audit delivery pending (%s), run sync_audit_archive', type(exc).__name__)

        transaction.on_commit(forward)


def retry_pending(limit=None):
    total = 0
    while limit is None or total < limit:
        rows = list(AuditEvent.objects.filter(archived_at=None).order_by('pk')[:BATCH])
        if not rows:
            return total
        deliver([snapshot(row) for row in rows])
        total += len(rows)
    return total


def verify(checkpoint=None):
    if AuditEvent.objects.filter(archived_at=None).exists():
        raise IntegrityError('Pending events must be synchronized before verification')
    # Pin the local high water mark so an ordinary concurrent append cannot mask a missing record.
    last = AuditEvent.objects.order_by('-pk').values_list('pk', flat=True).first() or 0
    result = call('verify', checkpoint or {})
    count = 0
    cursor = 0
    while cursor < last:
        batch = list(AuditEvent.objects.filter(pk__gt=cursor, pk__lte=last).order_by('pk')[:BATCH])
        if not batch:
            raise IntegrityError('Missing audit index entries')
        call('compare', {str(row.archive_id): fingerprint(snapshot(row)) for row in batch})
        count += len(batch)
        cursor = batch[-1].pk
    if count != result['count']:
        raise IntegrityError('Audit index count differs from archive. Retry while writes are paused.')
    return result
