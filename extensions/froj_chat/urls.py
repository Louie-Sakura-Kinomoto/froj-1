from django.urls import path
from .views import api, asset

urlpatterns = [path('api/', api), path('widget.js', asset)]
