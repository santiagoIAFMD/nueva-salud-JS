from django.urls import path
from django.views.generic import RedirectView
from . import views, views_medicos

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='login', permanent=False)),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Dashboards por rol (sin usar la palabra "admin" al inicio)
    path('panel/administrador/', views.dashboard_admin, name='dashboard_admin'),
    path('panel/medico/', views.dashboard_medico, name='dashboard_medico'),
    path('panel/recepcion/', views.dashboard_recepcion, name='dashboard_recepcion'),

    # Módulo de administración: gestión de médicos (RF-21 a RF-24)
    path('panel/administrador/medicos/', views_medicos.consultar_medicos, name='consultar_medicos'),
    path('panel/administrador/medicos/nuevo/', views_medicos.registrar_medico, name='registrar_medico'),
    path('panel/administrador/medicos/<int:pk>/', views_medicos.detalle_medico, name='detalle_medico'),
    path('panel/administrador/medicos/<int:pk>/actualizar/', views_medicos.actualizar_medico, name='actualizar_medico'),
    path('panel/administrador/medicos/<int:pk>/inactivar/', views_medicos.inactivar_medico, name='inactivar_medico'),
    path('panel/administrador/medicos/<int:pk>/reactivar/', views_medicos.reactivar_medico, name='reactivar_medico'),
]
