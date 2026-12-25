from django.urls import path
from . import progress
urlpatterns=[path('',progress.page,name='froj_achievements')]
