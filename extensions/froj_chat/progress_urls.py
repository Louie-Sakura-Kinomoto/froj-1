from django.urls import path
from . import progress,badge_display
urlpatterns=[
    path('',progress.page,name='froj_daily'),
    path('api/',progress.api,name='froj_progress_api'),
    path('badge/',badge_display.select,name='froj_badge_select'),
    path('progress.js',progress.asset,name='froj_progress_js'),
]
