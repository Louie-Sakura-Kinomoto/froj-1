from collections import Counter
import json
import logging
import re
from django.utils.crypto import salted_hmac

logger = logging.getLogger(__name__)

from judge.jinja2.gravatar import gravatar
from .badge_display import public_badge
from datetime import timedelta
from pathlib import Path
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Count, F, OuterRef, Subquery
from django.http import JsonResponse, HttpResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from .models import Action, Message, Reaction, Restriction, Seat, GroupRoom, Mention

User = get_user_model()
EMOJI = ['❤️','👍','😂','🔥','😮','😢']
SCRIPT = Path(__file__).with_name('widget.js').read_bytes()


def chat_channel(uid):
    return 'fc-' + salted_hmac(
        'froj-chat-v12',
        str(uid),
        algorithm='sha256'
    ).hexdigest()


def chat_notify(uid, peer_id=None, recipients=None):
    def publish():
        conn = None
        try:
            if not settings.EVENT_DAEMON_USE:
                return

            from websocket import create_connection

            conn = create_connection(
                settings.EVENT_DAEMON_POST,
                timeout=1
            )

            key = getattr(settings, 'EVENT_DAEMON_KEY', None)
            if key is not None:
                conn.send(json.dumps({
                    'command': 'auth', 'key': key
                }))
                if json.loads(conn.recv()).get('status') != 'success':
                    return

            channels = (
                [chat_channel(i) for i in recipients]
                if recipients is not None else
                [chat_channel(uid), chat_channel(peer_id)]
                if peer_id else ['froj-chat-global']
            )

            for channel in set(channels):
                conn.send(json.dumps({
                    'command': 'post',
                    'channel': channel,
                    'message': 'refresh'
                }))
                conn.recv()

        except Exception:
            logger.warning('FROJ Chat event unavailable')
        finally:
            if conn is not None:
                try:
                    conn.close(timeout=0)
                except Exception:
                    pass

    transaction.on_commit(publish)


@never_cache
def asset(request):
    return HttpResponse(SCRIPT, content_type='application/javascript; charset=utf-8')


def error(msg, code=400):
    return JsonResponse({'error': msg}, status=code)


def blocked(request):
    if getattr(request, 'official_contest_mode', False) or getattr(request, 'in_contest', False):
        return True
    if getattr(settings, 'VNOJ_OFFICIAL_CONTEST_MODE', False):
        return True
    if apps.is_installed('judge'):
        participation = request.user.profile.current_contest
        return bool(participation and participation.live)
    return False




def enabled():
    if not apps.is_installed('judge'):
        return True
    config = apps.get_model('judge','MiscConfig')
    return not config.objects.filter(key='froj_chat', value='off').exists()


def number(value):
    s = str(value)
    return int(s) if s.isascii() and s.isdigit() and len(s) <= 18 else 0


@never_cache
@require_http_methods(['GET','POST'])
@csrf_protect
def api(request):
    u = request.user
    if not u.is_authenticated or not u.is_active:
        return error('Hãy đăng nhập.', 401)
    try:
        return handle(request, u)
    except ObjectDoesNotExist:
        return error('Không tìm thấy hoặc không có quyền.', 404)


# FROJ_CHAT_V130
# FROJ_TYPING_FIX
def lobby_typing(u, writing, room="all", members=None):
    from time import time
    from django_redis import get_redis_connection
    redis = get_redis_connection('default')
    key = cache.make_key('fc131:lobby-typing' if room == 'all' else 'fc140:typing:'+room)
    now = time()
    with redis.pipeline() as pipe:
        pipe.zremrangebyscore(key, '-inf', now)
        if writing:
            pipe.zadd(key, {str(u.pk):now+8})
        else:
            pipe.zrem(key, str(u.pk))
        pipe.expire(key, 20)
        pipe.zrevrange(key, 0, 5)
        raw = pipe.execute()[-1]
    ids = [int(x) for x in raw if int(x)!=u.pk and (members is None or int(x) in members)][:5]
    return list(User.objects.filter(pk__in=ids,is_active=True)
                .values_list('username',flat=True)) if ids else []

def presence(u, peer, data, rule, room="all", members=None):
    if not cache.add('fc130:rate:'+str(u.pk), 1, 1):
        return error('Chờ một chút.',429)
    cache.set('fc130:online:'+str(u.pk), 1, 45)
    muted = bool((rule and rule.until and rule.until>timezone.now())
                 or getattr(getattr(u,'profile',None),'mute',False))
    typing = False
    typing_names = []
    if not peer:
        typing_names = lobby_typing(u, not muted and data.get('typing')=='1', room, members)
    if peer:
        own = f'fc130:typing:{u.pk}:{peer.pk}'
        if not muted and data.get('typing')=='1':
            cache.set(own,1,7)
        else:
            cache.delete(own)
        typing = cache.get(f'fc130:typing:{peer.pk}:{u.pk}') == 1
    ids = {number(x) for x in data.get('ids','')[:3500].split(',')[:150]}
    ids.discard(0)
    if members is not None:
        ids.intersection_update(members)
    keys = ['fc130:online:'+str(i) for i in ids]
    online = cache.get_many(keys)
    return JsonResponse({'online':[i for i in ids if online.get('fc130:online:'+str(i))==1],
                         'typing':typing,'typing_names':typing_names})

MAX_MEMBERS = 30
MAX_GROUPS = 50
MENTION_RE = re.compile(r'(?<![\w.@+-])@([\w.+-]{1,150})')


def group_room(g):
    return 'group-' + str(g.pk)


def group_members(room):
    return list(Seat.objects.filter(room=room, user__is_active=True)
                .values_list('user_id', flat=True))


def muted_user(u, rule):
    return bool((rule and rule.until and rule.until > timezone.now()) or
                getattr(getattr(u, 'profile', None), 'mute', False))


def parse_members(raw):
    names = list(dict.fromkeys(x.strip() for x in raw.split(',') if x.strip()))
    if len(names) > MAX_MEMBERS or any(len(n) > 150 for n in names):
        raise ValueError('Tối đa 30 thành viên.')
    users = list(User.objects.filter(username__in=names, is_active=True))
    if {x.username for x in users} != set(names):
        raise ValueError('Có username không tồn tại hoặc không hoạt động.')
    return users


def mention_users(msg, allowed=None):
    tokens = list(dict.fromkeys(MENTION_RE.findall(msg.body)))[:15]
    names = set(tokens) | {n.rstrip('.') for n in tokens if n.endswith('.')}
    users = User.objects.filter(username__in=names, is_active=True)
    if allowed is not None:
        users = users.filter(pk__in=allowed)
    lookup = {x.username.casefold():x.pk for x in users}
    ids = {lookup.get(n.casefold()) or lookup.get(n.rstrip('.').casefold()) for n in tokens}
    ids.discard(None)
    ids.discard(msg.author_id)
    Mention.objects.bulk_create([Mention(message=msg,user_id=i) for i in ids])


def group_action(u, op, data, g=None):
    # Caller holds a group row lock on existing groups.
    if op == 'group_create':
        name = data.get('name','').strip()
        if not 1 <= len(name) <= 70 or '\0' in name:
            return error('Tên nhóm phải từ 1 đến 70 ký tự.')
        try:
            users = parse_members(data.get('members','')[:5000])
        except ValueError as exc:
            return error(str(exc))
        ids = {u.pk, *(x.pk for x in users)}
        if len(ids) > MAX_MEMBERS:
            return error('Tối đa 30 thành viên.')
        # Serialize membership changes using user row locks, ordered by id.
        list(User.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
        if Seat.objects.filter(room__startswith='group-',user_id__in=ids).values('user_id').annotate(n=Count('pk')).filter(n__gte=MAX_GROUPS).exists():
            return error('Một thành viên đã đạt giới hạn 50 nhóm.')
        g = GroupRoom.objects.create(name=name,owner=u)
        Seat.objects.bulk_create([Seat(user_id=i,room=group_room(g)) for i in ids])
        chat_notify(u.pk,recipients=ids)
        return JsonResponse({'ok':True,'group':g.pk})
    room = group_room(g)
    seats = Seat.objects.filter(room=room)
    prev = group_members(room)
    if op == 'group_leave':
        seats.filter(user=u).delete()
        if g.owner_id == u.pk:
            g.owner_id = seats.filter(user__is_active=True).order_by('user_id').values_list('user_id',flat=True).first()
            g.save(update_fields=['owner'])
        chat_notify(u.pk,recipients=prev)
        return JsonResponse({'ok':True})
    if g.owner_id != u.pk:
        return error('Chỉ chủ nhóm được quản lý thành viên.',403)
    if op == 'group_rename':
        name = data.get('name','').strip()
        if not 1 <= len(name) <= 70 or '\0' in name:
            return error('Tên nhóm phải từ 1 đến 70 ký tự.')
        g.name = name
        g.save(update_fields=['name'])
    elif op == 'group_remove':
        uid = number(data.get('id'))
        if uid == u.pk:
            return error('Hãy dùng Rời nhóm.')
        seats.filter(user_id=uid).delete()
    elif op == 'group_add':
        try:
            users = parse_members(data.get('members','')[:5000])
        except ValueError as exc:
            return error(str(exc))
        current = set(seats.values_list('user_id',flat=True))
        ids = {x.pk for x in users} - current
        if len(current | ids) > MAX_MEMBERS:
            return error('Tối đa 30 thành viên.')
        list(User.objects.select_for_update().filter(pk__in=ids).order_by('pk'))
        if Seat.objects.filter(room__startswith='group-',user_id__in=ids).values('user_id').annotate(n=Count('pk')).filter(n__gte=MAX_GROUPS).exists():
            return error('Một thành viên đã đạt giới hạn 50 nhóm.')
        latest = Message.objects.filter(room=room).order_by('-pk').values_list('pk',flat=True).first() or 0
        Seat.objects.bulk_create([Seat(user_id=i,room=room,seen=latest,latest=latest,joined_after=latest) for i in ids])
    else:
        return error('Thao tác không hợp lệ.')
    chat_notify(u.pk,recipients=set(prev)|set(group_members(room)))
    return JsonResponse({'ok':True})


def handle(request, u):
    write = request.method == 'POST'
    data = request.POST if write else request.GET
    op = data.get('op', 'list')
    admin = u.is_superuser
    if blocked(request):
        return error('Chat tạm khóa trong kỳ thi.',403)
    active = enabled()
    if not active and not (admin and op in ('switch','summary')):
        return error('Chat đang tắt.',403)
    rule = Restriction.objects.filter(user=u).first()
    if rule and rule.banned:
        return error('Tài khoản bị khóa chat.',403)
    if write and op in ('switch','mute','ban','allow','hide'):
        if not admin:
            return error('Thiếu quyền.',403)
        with transaction.atomic():
            target = number(data.get('id'))
            if op == 'switch':
                value = data.get('value')
                if value not in ('on','off'):
                    return error('Giá trị không hợp lệ.')
                apps.get_model('judge','MiscConfig').objects.update_or_create(
                    key='froj_chat', defaults={'value':value})
                op = 'switch-' + value
            elif op == 'hide':
                Message.objects.filter(room='all',pk=target).update(hidden=True)
            else:
                who = User.objects.get(pk=target,is_superuser=False)
                Restriction.objects.update_or_create(user=who, defaults={
                    'banned': op=='ban',
                    'until': timezone.now()+timedelta(minutes=30) if op=='mute' else None})
            Action.objects.create(moderator=u,event=op,target=target)
            chat_notify(u.pk)
        return JsonResponse({'ok':True})
    if not write and op == 'summary' and not active:
        return JsonResponse(dict(admin=True, me=u.pk, token=get_token(request), emojis=EMOJI,
            enabled=False, lobby=False, peers=[]))
    if write and op == 'group_create':
        if muted_user(u,rule):
            return error('Bạn đang bị hạn chế gửi tin.',403)
        if not cache.add('fc140:groups:'+str(u.pk),1,3):
            return error('Chờ 3 giây nhé.',429)
        with transaction.atomic():
            return group_action(u,op,data)
    if not write and op == 'summary':
        seats = list(Seat.objects.filter(user=u,peer__isnull=False).select_related('peer').order_by('-latest')[:100])
        seen = Seat.objects.filter(user=u,room='all').values_list('seen',flat=True).first() or 0
        groups = list(Seat.objects.filter(user=u,room__startswith='group-').order_by('-latest')[:MAX_GROUPS])
        group_map = GroupRoom.objects.in_bulk([number(x.room[6:]) for x in groups])
        groups = [s for s in groups if number(s.room[6:]) in group_map]
        from django.db.models import Q
        seats_all = Seat.objects.filter(user=u).filter(
            Q(peer__isnull=False,peer__is_active=True) |
            Q(room__in=[s.room for s in groups]))

        cursors = seats_all.filter(room=OuterRef('room')).values('seen')[:1]
        counts = dict(Message.objects.filter(room__in=seats_all.values('room'),hidden=False)
                      .exclude(author_id=u.pk).annotate(cursor=Subquery(cursors))
                      .filter(pk__gt=F('cursor')).order_by().values('room')
                      .annotate(n=Count('pk')).values_list('room','n'))
        lobby_count = Message.objects.filter(room='all',pk__gt=seen,hidden=False).exclude(author=u).count()
        unread_mentions = Mention.objects.filter(user=u,message__hidden=False).filter(
            Q(message__room='all', message_id__gt=seen) |
            Q(message__room__in=seats_all.values('room'),message_id__gt=Subquery(
                seats_all.filter(room=OuterRef('message__room')).values('seen')[:1])))
        mention_rows = []
        mention_items = list(unread_mentions.select_related('message__author').order_by('-message_id')[:20])
        mention_seats = {x.room:x for x in seats_all.filter(room__in=[m.message.room for m in mention_items]).select_related('peer')}
        for m in mention_items:
            msg = m.message
            target = mention_seats.get(msg.room) if msg.room.startswith('dm-') else None
            gid = number(msg.room[6:]) if msg.room.startswith('group-') else 0
            if msg.room != 'all' and not gid and target is None:
                continue
            mention_rows.append(dict(id=msg.pk, name=msg.author.username, body=msg.body[:100],
                peer=target.peer.username if target else '',group=gid,
                title=group_map[gid].name if gid else target.peer.username if target else '# Chung'))
        return JsonResponse(dict(admin=admin, me=u.pk, token=get_token(request), emojis=EMOJI,
            mentions=mention_rows, mention_count=unread_mentions.count(),
            groups=[dict(id=group_map[number(s.room[6:])].pk,
                name=group_map[number(s.room[6:])].name, unread=counts.get(s.room,0))
                for s in groups],
            unread_total=lobby_count+sum(counts.values()), lobby_count=lobby_count,
            ws_url=settings.EVENT_DAEMON_GET,
            ws_channel=chat_channel(u.pk),
            enabled=active, lobby=bool(lobby_count),
            peers=[dict(name=s.peer.username,uid=s.peer_id,
                avatar=gravatar(s.peer.email, size=80),badge=public_badge(s.peer_id),
                unread=counts.get(s.room,0)) for s in seats if s.peer.is_active]))
    # Every group operation, including read and presence, verifies membership.
    gid = number(data.get('group'))
    if data.get('group') not in (None,'','0') and not gid:
        return error('Nhóm không hợp lệ.')
    if gid and data.get('peer'):
        return error('Chọn một cuộc trò chuyện.')
    if gid:
        with transaction.atomic():
            g = (GroupRoom.objects.select_for_update() if write and op != 'presence' else GroupRoom.objects).get(pk=gid)
            room = group_room(g)
            if not Seat.objects.filter(user=u,room=room).exists():
                return error('Không tìm thấy hoặc không có quyền.',404)
            if write and op.startswith('group_'):
                if op != 'group_leave' and muted_user(u,rule):
                    return error('Bạn đang bị hạn chế gửi tin.',403)
                if not cache.add('fc140:groups:'+str(u.pk),1,3):
                    return error('Chờ 3 giây nhé.',429)
                return group_action(u,op,data,g)
            if not write and op == 'group_info':
                members = list(User.objects.filter(pk__in=group_members(room)).order_by('username'))
                return JsonResponse(dict(id=g.pk,name=g.name,owner=g.owner_id,
                    members=[dict(id=x.pk,name=x.username) for x in members]))
            return room_action(request,u,data,op,write,rule,room,None,g)
    peer = None
    room = 'all'
    name = data.get('peer','').strip()
    if name:
        peer = User.objects.get(username=name,is_active=True)
        if peer.pk == u.pk:
            return error('Chọn một người khác.')
        room = 'dm-%s-%s' % tuple(sorted([u.pk,peer.pk]))
    return room_action(request,u,data,op,write,rule,room,peer)


def room_action(request,u,data,op,write,rule,room,peer,g=None):
    members = group_members(room) if g else None
    if write and op == 'presence':
        return presence(u,peer,data,rule,room,members)
    qs = Message.objects.filter(room=room)
    mid = number(data.get('id'))
    if write:
        if op == 'seen':
            if mid and qs.filter(pk=mid).exists():
                seat,_ = Seat.objects.get_or_create(user=u,room=room,defaults={'peer':peer})
                changed = Seat.objects.filter(pk=seat.pk,seen__lt=mid).update(seen=mid)
                if changed and (peer or g):
                    chat_notify(u.pk, peer.pk if peer else None, members)
            return JsonResponse({'ok':True})
        if op not in ('send','react','edit'):
            return error('Thao tác không hợp lệ.')
        if (rule and rule.until and rule.until>timezone.now()) or getattr(getattr(u,'profile',None),'mute',False):
            return error('Bạn đang bị hạn chế gửi tin.',403)
        if not cache.add('froj-chat:%d'%u.pk,1,2):
            return error('Chờ 2 giây nhé.',429)
        with transaction.atomic():
            if op == 'react':
                emoji = data.get('emoji')
                if emoji not in EMOJI:
                    return error('Biểu cảm không hợp lệ.')
                msg = qs.select_for_update().get(pk=mid,hidden=False)
                if not Reaction.objects.filter(message=msg,user=u,emoji=emoji).delete()[0]:
                    Reaction.objects.update_or_create(message=msg,user=u,defaults={'emoji':emoji})
            elif op == 'edit':
                body = data.get('body','').strip()
                if not 1 <= len(body) <= 1000 or '\0' in body:
                    return error('Tin nhắn cần từ 1 đến 1000 ký tự.')
                msg = qs.select_for_update().get(pk=mid,hidden=False,author=u)
                if msg.body != body:
                    msg.body = body
                    msg.edited = timezone.now()
                    msg.save(update_fields=['body','edited'])
            else:
                body = data.get('body','').strip()
                if not 1 <= len(body) <= 1000 or '\0' in body:
                    return error('Tin nhắn cần từ 1 đến 1000 ký tự.')
                parent = qs.get(pk=mid,hidden=False) if mid else None
                msg = Message.objects.create(room=room,author=u,body=body,reply=parent)
                if peer:
                    for a,b in sorted([(u,peer),(peer,u)],key=lambda pair:pair[0].pk):
                        s,_ = Seat.objects.get_or_create(user=a,room=room,defaults={'peer':b})
                        Seat.objects.filter(pk=s.pk,latest__lt=msg.pk).update(latest=msg.pk)
                elif g:
                    Seat.objects.filter(room=room,latest__lt=msg.pk).update(latest=msg.pk)
                mention_users(msg, members if g else [u.pk,peer.pk] if peer else None)
            chat_notify(u.pk, peer.pk if peer else None, members)
        return JsonResponse({'ok':True})
    if op != 'list':
        return error('Thao tác không hợp lệ.')
    before = number(data.get('before'))
    if before:
        qs = qs.filter(pk__lt=before)
    related = ['author','reply','reply__author']
    if hasattr(User,'profile'):
        related.append('author__profile')
    rows = list(qs.select_related(*related).prefetch_related('reaction_set').order_by('-pk')[:41])
    messages = []
    # Never expose receipts from public lobby. Only own messages get read counts.
    readers = list(Seat.objects.filter(room=room,user__is_active=True)
                   .exclude(user=u).values_list('seen','joined_after')) if peer or g else []
    for m in reversed(rows[:40]):
        profile = getattr(m.author,'profile',None)
        votes = [] if m.hidden else list(m.reaction_set.all())
        messages.append(dict(id=m.pk,uid=m.author_id,name=m.author.username,
            rank=getattr(profile,'css_class',''),
            avatar=gravatar(m.author.email, size=80),badge=public_badge(m.author_id),
            time=m.sent.isoformat(),
            body='' if m.hidden else m.body, hidden=m.hidden,
            edited=m.edited.isoformat() if m.edited and not m.hidden else None,
            receipt=sum((joined or 0)<m.pk<=cursor for cursor,joined in readers) if m.author_id==u.pk and not m.hidden else 0,
            receipt_total=(sum((joined or 0)<m.pk for _,joined in readers) if g else 1 if peer else 0),
            reply_id=m.reply_id if not m.hidden and m.reply and not m.reply.hidden and m.reply.room==room else None,
            reply_name=m.reply.author.username if not m.hidden and m.reply and not m.reply.hidden and m.reply.room==room else '',
            reply=m.reply.body[:90] if not m.hidden and m.reply and not m.reply.hidden and m.reply.room==room else '',
            votes=Counter(v.emoji for v in votes),mine=next((v.emoji for v in votes if v.user_id==u.pk),'')))
    return JsonResponse(dict(messages=messages,more=len(rows)>40))


@never_cache
def page(request):
    from django.contrib.auth.views import redirect_to_login
    from django.shortcuts import render
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    if blocked(request):
        return HttpResponse('Chat is unavailable during contests.', status=403)
    return HttpResponse(Path(__file__).with_name('page.html').read_text(), content_type='text/html; charset=utf-8')
