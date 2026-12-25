"""Only allowlisted metadata. Never store a raw path, query, body or headers."""
from .archive import record
from .models import AuditEvent


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        match = request.resolver_match
        if not match or not request.path.startswith(('/api/', '/media/', '/app-automation-templates/')) or request.method == 'OPTIONS':
            return response
        cls = getattr(match.func, 'cls', match.func)
        share = getattr(request, 'audit_shared_report', False)
        resource = cls.__name__
        action = getattr(match.func, 'actions', {}).get(request.method.lower(), request.method.lower())
        if (request.method in ('GET', 'HEAD') and response.status_code < 400 and
                not action.startswith(('export', 'download', 'report', 'ai_analysis', 'generate_report', 'discover')) and
                resource not in ('download', 'serve_report_file', 'TestCaseImportFailureReportDownloadView')):
            return response
        actor = getattr(request, 'user', None)
        if not share and not getattr(actor, 'is_authenticated', False):
            return response
        module = getattr(request, 'audit_module', cls.__module__.split('.')[1] if '.' in cls.__module__ else 'system')
        # An unverified batch must not create audit rows in unrelated tenants.
        ids = getattr(request, 'audit_projects', None) or {None}
        if response.status_code >= 400 and len(ids) > 1:
            ids = {None}
        pk = match.kwargs.get('pk', match.kwargs.get('execution_id'))
        payload = getattr(response, 'data', None)
        if pk is None and response.status_code < 300 and isinstance(payload, dict):
            pk = payload.get('id')
        if not str(pk).isdigit() or len(str(pk)) > 18:
            pk = ''
        if not getattr(request, 'audit_projects', None) and (resource.endswith('ProjectViewSet') or resource == 'ProjectListCreateView') and pk and response.status_code < 300:
            ids = {int(pk)}
        details = getattr(request, 'audit_details', {})
        if isinstance(payload, dict) and type(payload.get('deleted_count')) is int and len(ids) == 1:
            details = dict(details, deleted_count=payload['deleted_count'])
        record([
            AuditEvent(actor_id=None if share else actor.pk, actor='分享链接' if share else actor.username[:150], module=module,
                       project_id=pid, resource=resource, resource_id=str(pk), action=action,
                       method=request.method, status=response.status_code,
                       details=details)
            for pid in ids
        ])
        return response
