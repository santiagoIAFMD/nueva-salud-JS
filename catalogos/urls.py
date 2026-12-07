from django.urls import path

from . import views

urlpatterns = [
    path('medicamentos/', views.listado_medicamentos, name='listado_medicamentos'),
    path('medicamentos/nuevo/', views.registrar_medicamento, name='registrar_medicamento'),
    path('enfermedades/', views.listado_enfermedades, name='listado_enfermedades'),
    path('enfermedades/nueva/', views.registrar_enfermedad, name='registrar_enfermedad'),
]
