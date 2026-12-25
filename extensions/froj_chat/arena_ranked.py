"""Seasonal rankings and opt-in matchmaking; no additional services."""
from datetime import timedelta
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.http import JsonResponse
from . import arena
from .models import ArenaDuel, ArenaSeason, ArenaSeasonPlayer, ArenaQueue

PERIOD = timedelta(days=30)
TTL = timedelta(seconds=35)
BASE = 1000
RANKS = [(2400,'Grandmaster'),(2000,'Master'),(1700,'Diamond'),
         (1400,'Platinum'),(1200,'Gold'),(1000,'Silver'),(0,'Bronze')]


def rank(rating):
    return next(label for threshold,label in RANKS if rating>=threshold)


def enabled():
    return not arena.models()[-1].objects.filter(key='arena_ranked_enabled',value='off').exists()


def current_season(now=None):
    now = now or timezone.now()
    first = ArenaSeason.objects.get(number=1)
    number = max(1, (now-first.starts)//PERIOD+1)
    start = first.starts + (number-1)*PERIOD
    return ArenaSeason.objects.get_or_create(number=number,
        defaults={'starts':start,'ends':start+PERIOD})[0]


def ratings(season, ids):
    return dict(ArenaSeasonPlayer.objects.filter(season=season,user_id__in=ids)
                .values_list('user_id','rating'))


def stats(p):
    return dict(rating=p.rating,wins=p.wins,losses=p.losses,draws=p.draws,rank=rank(p.rating)) if p else dict(rating=BASE,wins=0,losses=0,draws=0,rank=rank(BASE))


def rate(d,winner):
    # Same sorted auth-user locks and transaction as lifetime rating.
    players={}
    for uid in sorted((d.challenger_id,d.opponent_id)):
        players[uid]=ArenaSeasonPlayer.objects.get_or_create(season_id=d.season_id,user_id=uid)[0]
    a,b=players[d.challenger_id],players[d.opponent_id]
    score=.5 if winner is None else float(winner==a.user_id)
    delta=max(-a.rating,min(b.rating,arena.elo_delta(a.rating,b.rating,score)))
    a.rating+=delta;b.rating-=delta
    if score==1:a.wins+=1;b.losses+=1
    elif score==0:b.wins+=1;a.losses+=1
    else:a.draws+=1;b.draws+=1
    for p in (a,b):p.save(update_fields=['rating','wins','losses','draws'])
    d.season_challenger_delta=delta;d.season_opponent_delta=-delta


def active(ids):
    return ArenaDuel.objects.filter(Q(challenger_id__in=ids)|Q(opponent_id__in=ids),status='active').exists()


def tolerance(q,now):
    return min(600,150+50*max(0,int((now-q.joined).total_seconds())//20))


def try_pair(uid,other,season):
    key='froj-arena-pair:%s:%s:%s'%(season.pk,min(uid,other),max(uid,other))
    if cache.get(key):return None
    with transaction.atomic():
        people=arena.locked_users(uid,other)
        now=timezone.now()
        qs=dict((q.user_id,q) for q in ArenaQueue.objects.select_for_update().filter(user_id__in=people))
        if len(qs)!=2:return None
        a,b=qs[uid],qs[other]
        if any(q.season_id!=season.pk or q.last_seen<=now-TTL for q in (a,b)):return None
        if a.duration!=b.duration or now+timedelta(seconds=arena.COUNTDOWN)>=season.ends:return None
        if active(people) or any(arena.unavailable(u) for u in people.values()):return None
        r=ratings(season,people)
        if abs(r.get(uid,BASE)-r.get(other,BASE))>min(tolerance(a,now),tolerance(b,now)):return None
        problem=arena.choose_problem(list(people))
        if not problem:
            cache.set(key,1,30)
            return None
        now=timezone.now()
        start=now+timedelta(seconds=arena.COUNTDOWN)
        if start>=season.ends or min(a.last_seen,b.last_seen)<=now-TTL:return None
        d=ArenaDuel.objects.create(challenger_id=uid,opponent_id=other,
            duration=a.duration,status='active',expires=now+timedelta(minutes=2),
            starts=start,ends=start+timedelta(minutes=a.duration),
            problem_id=problem.pk,problem_code=problem.code,problem_name=problem.name,
            season=season)
        ArenaQueue.objects.filter(user_id__in=people).delete()
        return d.pk


def match(uid,season):
    now=timezone.now()
    own=ArenaQueue.objects.filter(user_id=uid,season=season,last_seen__gt=now-TTL).first()
    if not own:return None
    candidates=list(ArenaQueue.objects.filter(season=season,duration=own.duration,last_seen__gt=now-TTL)
                    .exclude(user_id=uid).order_by('joined','pk')[:100])
    r=ratings(season,[uid]+[q.user_id for q in candidates])
    candidates.sort(key=lambda q:(abs(r.get(uid,BASE)-r.get(q.user_id,BASE)),q.joined,q.pk))
    for q in candidates[:10]:
        # Fast prefilter; all decisive checks are repeated under locks.
        if abs(r.get(uid,BASE)-r.get(q.user_id,BASE))>min(tolerance(own,now),tolerance(q,now)):continue
        result=try_pair(uid,q.user_id,season)
        if result:return result
    return None


def queue_action(u,op,data):
    if op=='queue_leave':
        with transaction.atomic():
            arena.User.objects.select_for_update().get(pk=u.pk)
            ArenaQueue.objects.filter(user=u).delete()
        return JsonResponse({'ok':True})
    if not enabled() or not arena.enabled():return arena.error('Xếp hạng đang tạm tắt.',403)
    if not cache.add('froj-arena-queue:'+str(u.pk),1,2):return arena.error('Chờ 2 giây nhé.',429)
    arena.settle_for_user(u.pk)
    now=timezone.now()
    season=current_season(now)
    with transaction.atomic():
        user=arena.User.objects.select_for_update().get(pk=u.pk)
        now=timezone.now()
        if arena.unavailable(user) or active([u.pk]):
            ArenaQueue.objects.filter(user=u).delete()
            if op=='queue_tick':return JsonResponse({'ok':True,'queued':False})
            return arena.error('Không thể vào hàng chờ khi đang có trận đấu.',409)
        q=ArenaQueue.objects.select_for_update().filter(user=u).first()
        if q and (q.season_id!=season.pk or q.last_seen<=now-TTL):
            q.delete();q=None
        if op=='queue_join':
            raw=data.get('duration','')
            if raw not in tuple(map(str,arena.DURATIONS)):return arena.error('Thời gian không hợp lệ.')
            if not q:
                q=ArenaQueue.objects.create(user=u,season=season,duration=int(raw),joined=now,last_seen=now)
            elif q.duration!=int(raw):
                return arena.error('Hãy hủy hàng chờ trước khi đổi thời gian.',409)
        elif not q:
            return JsonResponse({'ok':True,'queued':False})
        if now+timedelta(seconds=arena.COUNTDOWN)>=season.ends:
            q.delete()
            return arena.error('Mùa giải sắp kết thúc. Hãy thử lại sau.',409)
        q.last_seen=now;q.save(update_fields=['last_seen'])
    # Never acquire another user's lock while holding only our own.
    duel=match(u.pk,season)
    return JsonResponse({'ok':True,'id':duel,'queued':not bool(duel)})


def dashboard(request,u,now):
    season=current_season(now)
    options=list(ArenaSeason.objects.order_by('-number')[:12])
    selected=next((x for x in options if str(x.number)==request.GET.get('season')),season)
    own=ArenaSeasonPlayer.objects.filter(season=season,user=u).first()
    top=ArenaSeasonPlayer.objects.filter(season=selected,user__is_active=True).exclude(
        user__profile__display_rank='banned').select_related('user').order_by('-rating','-wins','user_id')[:30]
    available=enabled()
    q=ArenaQueue.objects.filter(user=u,season=season,last_seen__gt=now-TTL).first() if available else None
    return dict(ranked_enabled=available,season=dict(number=season.number,starts=arena.timestamp(season.starts),ends=arena.timestamp(season.ends)),
        season_player=stats(own),seasons=[x.number for x in options],selected_season=selected.number,
        season_leaderboard=[dict(**arena.public_player(p.user),**stats(p)) for p in top],
        queue=dict(duration=q.duration,joined=arena.timestamp(q.joined),tolerance=tolerance(q,now)) if q else None)
