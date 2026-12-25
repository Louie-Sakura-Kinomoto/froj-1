"""Invoked by manage.py shell, without writing any chat data."""
import django
from django.conf import settings
from django.urls import resolve
from django.template.loader import get_template
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.apps import apps
from judge.models import Profile, MiscConfig
from froj_chat.views import api, page, asset


def check():
    if django.VERSION[:2] != (4, 2) or settings.SETTINGS_MODULE != 'dmoj.settings':
        raise RuntimeError('Cần Django 4.2 và dmoj.settings')
    if not hasattr(settings, 'VNOJ_PROBLEM_GARBAGE_COLLECTOR_CRONTAB_KWARGS'):
        raise RuntimeError('Cấu hình lịch Celery chưa nạp đầy đủ')
    if not apps.is_installed('judge') or not apps.is_installed('froj_chat'):
        raise RuntimeError('Thiếu judge hoặc froj_chat')
    if not hasattr(Profile,'current_contest'):
        raise RuntimeError('Cần kiểm tra cách nhận diện người đang thi')
    if settings.FROJ_ORIGINAL_URLCONF == 'froj_chat.root':
        raise RuntimeError('URLconf lặp')
    for url, view in [('/chat/',page),('/froj-chat/api/',api),('/froj-chat/widget.js',asset)]:
        if resolve(url).func is not view:
            raise RuntimeError('URL chưa được đăng ký đúng '+url)
    get_template('base.html')
    executor = MigrationExecutor(connection)
    target = ('froj_chat','0001_initial')
    plan = executor.migration_plan([target])
    if any((migration.app_label,migration.name) != target or backward for migration,backward in plan):
        raise RuntimeError('Có migration khác ngoài chat. Dừng trước khi ghi DB.')
    expected = {m._meta.db_table for m in apps.get_app_config('froj_chat').get_models()}
    found = expected.intersection(connection.introspection.table_names())
    if (plan and found) or (not plan and found != expected):
        raise RuntimeError('Các bảng chat và lịch sử migration không khớp. Kiểm tra trước khi tiếp tục.')
    print('Preflight OK | Django',django.get_version(),'|',len(plan),'migration chat')
