import uuid

from django.db import models


class MemberRole(models.Model):
    """An override belongs to the through row, never to a user across re-joins."""
    module = models.CharField(max_length=24)
    membership_id = models.PositiveBigIntegerField()
    project_id = models.PositiveBigIntegerField()
    user_id = models.PositiveBigIntegerField()
    role = models.CharField(max_length=16)

    class Meta:
        unique_together = ('module', 'membership_id', 'project_id', 'user_id')


class AuditEvent(models.Model):
    # Keep snapshots even when the actor or the resource is later removed.
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    archive_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    archived_at = models.DateTimeField(null=True, db_index=True, editable=False)
    actor_id = models.PositiveBigIntegerField(null=True)
    actor = models.CharField(max_length=150)
    module = models.CharField(max_length=48)
    project_id = models.PositiveBigIntegerField(null=True)
    resource = models.CharField(max_length=96)
    resource_id = models.CharField(max_length=96, blank=True)
    action = models.CharField(max_length=72)
    method = models.CharField(max_length=12)
    status = models.PositiveSmallIntegerField()
    details = models.JSONField(default=dict)

    class Meta:
        ordering = ['-id']
        indexes = [models.Index(fields=['module', 'project_id', '-id'])]


class CenterSettings(models.Model):
    user_id = models.PositiveBigIntegerField(unique=True)
    options = models.JSONField(default=dict)
    seen = models.JSONField(default=list)
