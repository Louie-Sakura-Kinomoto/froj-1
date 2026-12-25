from django.urls import include, path
from django.conf import settings
from importlib import import_module

from .views import page

original = import_module(settings.FROJ_ORIGINAL_URLCONF)
urlpatterns = [path("personalization/", include("froj_chat.personalization")), path('daily/', include('froj_chat.progress_urls')), path('achievements/', include('froj_chat.achievement_urls')), path('arena/', include('froj_chat.arena_urls')), path('chat/', page, name='froj_chat_page'), path('froj-chat/', include('froj_chat.urls')), *original.urlpatterns]
for name in ('handler400','handler403','handler404','handler500'):
    if hasattr(original, name):
        globals()[name] = getattr(original, name)
