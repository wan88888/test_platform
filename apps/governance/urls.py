from django.urls import path
from . import views, workspace, center, diagnostics

urlpatterns = [
    path('center/', center.tasks),
    path('center/<str:kind>/<int:pk>/', center.detail),
    path('inbox/', center.inbox),
    path('preflight/<str:kind>/<int:pk>/', diagnostics.preflight),
    path('workspace/', workspace.workspace),
    path('search/', workspace.search),
    path('access/', views.access),
    path('projects/<str:module>/<int:pk>/members/', views.members),
    path('audit/archive/', views.archive_status),
    path('audit/', views.events),
]
