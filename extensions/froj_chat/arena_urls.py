from django.urls import path
from . import arena
urlpatterns=[
    path('',arena.page,name='froj_arena'),
    path('api/',arena.api,name='froj_arena_api'),
    path('arena.js',arena.asset,name='froj_arena_js'),
]
