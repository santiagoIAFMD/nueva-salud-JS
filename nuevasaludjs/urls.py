from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('usuarios.urls')),
    path('pacientes/', include('pacientes.urls')),
    path('historia/', include('historia.urls')),
    path('facturacion/', include('facturacion.urls')),
    path('catalogos/', include('catalogos.urls')),
]