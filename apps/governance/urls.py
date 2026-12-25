from django.urls import path
from . import views

urlpatterns = [
    path('access/', views.access),
    path('projects/<str:module>/<int:pk>/members/', views.members),
    path('audit/archive/', views.archive_status),
    path('audit/', views.events),
]
