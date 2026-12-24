from django.urls import path

from . import views

app_name = 'devices'

urlpatterns = [
    path('', views.device_list, name='list'),
    path('new/', views.device_form, name='new'),
    path('import/', views.device_import, name='import'),
    path('import/format/', views.device_format, name='format'),
    path('import/connector-format/', views.connector_format, name='connector_format'),
    path('<int:pk>/', views.device, name='device'),
    path('<int:pk>/edit/', views.device_form, name='edit'),
    path('<int:pk>/delete/', views.device_delete, name='delete'),
    path('<int:pk>/connectors/new/', views.connector_form, name='connector_new'),
    path('<int:pk>/connectors/copy/', views.connectors_copy, name='connectors_copy'),
    path('<int:pk>/connectors/import/', views.connectors_import, name='connectors_import'),
    path('<int:pk>/connectors/<int:connector>/', views.connector_form, name='connector_edit'),
    path('<int:pk>/connectors/<int:connector>/brief/', views.connector_brief, name='connector_brief'),
    path('<int:pk>/connectors/<int:connector>/delete/', views.connector_delete, name='connector_delete'),
    path('<int:pk>/connectors/<int:connector>/duplicate/', views.connector_duplicate, name='connector_duplicate'),
    path('<int:pk>/connectors/<int:connector>/unlink/', views.connector_unlink, name='connector_unlink'),
    path('<int:pk>/connectors/<int:connector>/pins/', views.pins, name='pins'),
    path('<int:pk>/versions/', views.save_version, name='save_version'),
    path('<int:pk>/versions/<int:number>/', views.version, name='version'),
    path('<int:pk>/versions/<int:number>/restore/', views.restore, name='restore'),
]
