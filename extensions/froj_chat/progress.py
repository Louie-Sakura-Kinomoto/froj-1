"""Daily challenges and permanent achievements derived exclusively from FROJ records."""
from datetime import datetime,time,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import secrets

from django.apps import apps
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.cache import cache
from django.db import transaction
from django.db.models import Min, Max
from django.http import HttpResponse,JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import arena
from .models import DailyChallenge,DailyCompletion,AchievementUnlock,ArenaPlayer

VN=ZoneInfo('Asia/Ho_Chi_Minh')
PAGE=Path(__file__).with_name('progress.html')

# Stable keys; display titles may change without losing earned achievements.
BADGES=[
    ('first_ac','Khởi đầu','AC 1 bài khác nhau','solved',1,'spark','bronze'),
    ('ac_10','Tân binh','AC 10 bài khác nhau','solved',10,'code','bronze'),
    ('ac_50','Lập trình viên','AC 50 bài khác nhau','solved',50,'code','silver'),
    ('ac_100','Centurion','AC 100 bài khác nhau','solved',100,'star','gold'),
    ('ac_250','Bậc thầy thuật toán','AC 250 bài khác nhau','solved',250,'star','purple'),
    ('ac_500','Huyền thoại FROJ','AC 500 bài khác nhau','solved',500,'crown','gold'),
    ('daily_1','Một ngày năng suất','Hoàn thành 1 thử thách ngày','daily',1,'calendar','bronze'),
    ('daily_7','Nhà sưu tập','Hoàn thành 7 thử thách ngày','daily',7,'calendar','silver'),
    ('daily_30','Thói quen thép','Hoàn thành 30 thử thách ngày','daily',30,'calendar','gold'),
    ('daily_100','100 ngày chinh phục','Hoàn thành 100 thử thách ngày','daily',100,'crown','purple'),
    ('streak_3','Ngọn lửa nhỏ','Streak 3 ngày liên tiếp','best',3,'flame','bronze'),
    ('streak_7','Một tuần không nghỉ','Streak 7 ngày liên tiếp','best',7,'flame','silver'),
    ('streak_30','Bất khuất','Streak 30 ngày liên tiếp','best',30,'flame','gold'),
    ('arena_1','Đấu sĩ','Thắng 1 trận Arena','wins',1,'trophy','bronze'),
    ('arena_10','Kẻ thách thức','Thắng 10 trận Arena','wins',10,'trophy','silver'),
    ('arena_50','Nhà vô địch','Thắng 50 trận Arena','wins',50,'trophy','gold'),
    ('arena_1400','Bạch kim','Đạt Elo Arena 1400','elo',1400,'shield','silver'),
    ('arena_2000','Grand Duelist','Đạt Elo Arena 2000','elo',2000,'shield','purple'),
]

def today(now=None):
    return (now or timezone.now()).astimezone(VN).date()

def bounds(day):
    start=datetime.combine(day,time.min,VN)
    return start,start+timedelta(days=1)

def allowed():
    return not arena.models()[-1].objects.filter(key='daily_enabled',value='off').exists()

def public_pool():
    # Do not disclose problems newly hidden, archived or reserved for contests.
    Problem=arena.models()[0]
    qs=Problem.objects.filter(is_public=True,deleted_at__isnull=True,archived_at__isnull=True,
        organization__isnull=True,is_organization_private=False)
    try:
        CP=apps.get_model('judge','ContestProblem')
    except LookupError:
        return qs.exclude(contests__end_time__gt=timezone.now())
    return qs.exclude(pk__in=CP.objects.filter(contest__end_time__gt=timezone.now()).values('problem_id'))

def get_challenge(now=None):
    now=now or timezone.now();day=today(now)
    existing=DailyChallenge.objects.filter(day=day).first()
    if existing:return existing
    if not allowed():return None
    negative='froj-daily-no-problem:'+day.isoformat()
    if cache.get(negative):return None
    # One published choice per local day; don't repeat codes from the past 30 days if possible.
    # Reuse Arena's deployed, tested judge/storage eligibility and data checks.
    recent=list(DailyChallenge.objects.filter(day__gte=day-timedelta(days=30),day__lt=day)
        .values_list('problem_id',flat=True))
    pool=arena.valid_problems([]).filter(pk__in=public_pool().values('pk'))
    codes=arena.models()[-1].objects.filter(key='daily_pool').values_list('value',flat=True).first() or ''
    if codes.strip():pool=pool.filter(code__in=codes.replace(',',' ').split()[:5000])
    preferred=pool.exclude(pk__in=recent)
    # .only works with VNOJ CharField and the test model's foreign key.
    for qs in (preferred,pool):
        candidates=list(qs.only('id','code','name','storage')[:5000])
        secrets.SystemRandom().shuffle(candidates)
        for p in candidates:
            if arena.has_data(p):
                published=timezone.now()
                if today(published)!=day:return None
                # The unique date constraint handles concurrent publication.
                return DailyChallenge.objects.get_or_create(day=day,defaults={
                    'problem_id':p.pk,'published':published})[0]
    cache.set(negative,1,60)
    return None

def accepted(u):
    return arena.models()[1].objects.filter(user__user_id=u.pk,status='D',result='AC',
        is_pretested=False,judged_date__isnull=False)

def daily_submissions(challenge):
    start,end=bounds(challenge.day)
    return arena.models()[1].objects.filter(problem_id=challenge.problem_id,
        date__gte=max(start,challenge.published),date__lt=end,status='D',result='AC',
        judged_date__isnull=False,is_pretested=False,contest_object__isnull=True,
        rejudged_date__isnull=True)

def sync_daily(u,now):
    # Previously completed challenge rows remain authoritative. Find new qualifying
    # ACs even when the user returns several days later (or judge finishes after midnight).
    done=set(DailyCompletion.objects.filter(user=u).values_list('challenge_id',flat=True))
    missing=list(DailyChallenge.objects.exclude(pk__in=done).filter(day__lte=today(now))
        .order_by('day').values('pk','day','problem_id','published'))
    if not missing:return
    by_day={d['day']:d for d in missing}
    first=missing[0]['published']
    qs=accepted(u).filter(contest_object__isnull=True,rejudged_date__isnull=True,
        problem_id__in={d['problem_id'] for d in missing},date__gte=first,date__lte=now)
    found={}
    for row in qs.order_by('date','pk').values('pk','problem_id','date').iterator(chunk_size=500):
        day=today(row['date']);entry=by_day.get(day)
        if not entry or row['problem_id']!=entry['problem_id'] or row['date']<entry['published']:continue
        if entry['pk'] not in found:found[entry['pk']]=row
    for cid,row in found.items():
        DailyCompletion.objects.get_or_create(challenge_id=cid,user=u,defaults={
            'submission_id':row['pk'],'submitted':row['date']})

def streaks(days,day):
    days=sorted(set(days));best=run=0;prev=None
    for d in days:
        run=run+1 if prev and d==prev+timedelta(days=1) else 1
        best=max(best,run);prev=d
    return (run if prev and prev in (day,day-timedelta(days=1)) else 0,best)

def progress(u,now):
    # Throttle repeated expensive progress scans across browser refreshes.
    key='froj-progress-stats-v1:'+str(u.pk)
    cached=cache.get(key)
    if cached is not None:return cached
    sync_daily(u,now)
    days=list(DailyCompletion.objects.filter(user=u).values_list('challenge__day',flat=True))
    current,best=streaks(days,today(now))
    p=ArenaPlayer.objects.filter(user=u).first()
    values={'solved':accepted(u).order_by().values('problem_id').distinct().count(),
        'daily':len(days),'streak':current,'best':best,'wins':p.wins if p else 0,
        'elo':p.rating if p else 1000}
    unlocked=set(AchievementUnlock.objects.filter(user=u).values_list('key',flat=True))
    for key_,_,_,metric,target,_,_ in BADGES:
        if key_ not in unlocked and values[metric]>=target:
            AchievementUnlock.objects.get_or_create(user=u,key=key_)
    cache.set(key,values,12)
    return values

def challenge_info(challenge,u):
    if not challenge:return None
    p=public_pool().filter(pk=challenge.problem_id).first()
    if not p:return {'unavailable':True}
    # Do not leak a restricted problem to a banned/organization-private user.
    relation=type(p)._meta.get_field('banned_users').related_model
    lookup='pk' if relation==arena.User else 'user_id'
    if p.banned_users.filter(**{lookup:u.pk}).exists():return {'unavailable':True}
    # Author/tester/curator users may practice, but don't show a dishonest claim of prior-unseen.
    done=DailyCompletion.objects.filter(challenge=challenge,user=u).first()
    row=daily_submissions(challenge).filter(user__user_id=u.pk,date__lte=timezone.now()).order_by('date','pk').first()
    if row and not done:
        # Current day's completion doesn't wait for throttled history backfill.
        done,created=DailyCompletion.objects.get_or_create(challenge=challenge,user=u,
            defaults={'submission_id':row.pk,'submitted':row.date})
        if created:cache.delete('froj-progress-stats-v1:'+str(u.pk))
    return {'code':p.code,'name':p.name,'url':reverse('problem_detail',args=[p.code]),
        'published':challenge.published.isoformat(),'complete':bool(done),
        'completed_at':done.submitted.isoformat() if done else None}

def board(challenge):
    if not challenge:return []
    # Direct judge results, not only participants who opened the progress page.
    rows=list(daily_submissions(challenge).filter(user__user__is_active=True)
        .exclude(user__display_rank='banned').values('user__user_id')
        .annotate(first=Min('date')).order_by('first','user__user_id')[:20])
    users=arena.User.objects.in_bulk([r['user__user_id'] for r in rows])
    return [dict(**arena.public_player(users[r['user__user_id']]),submitted=r['first'].isoformat())
            for r in rows if r['user__user_id'] in users]

def restricted(request):
    return (not request.user.is_authenticated or arena.unavailable(request.user)
        or getattr(settings,'VNOJ_OFFICIAL_CONTEST_MODE',False) or getattr(request,'in_contest',False))

@never_cache
@require_GET
def page(request):
    if not request.user.is_authenticated:return redirect_to_login(request.get_full_path())
    if restricted(request):return HttpResponse('Không khả dụng trong kỳ thi hoặc với tài khoản bị khóa.',status=403)
    return HttpResponse(PAGE.read_text(encoding='utf8'),content_type='text/html; charset=utf-8',
        headers={'Referrer-Policy':'same-origin','X-Robots-Tag':'noindex',
        'Content-Security-Policy':"default-src 'self'; img-src 'self' https://www.gravatar.com https://secure.gravatar.com data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})

@never_cache
@require_GET
def asset(request):
    return HttpResponse(Path(__file__).with_name('progress.js').read_bytes(),content_type='application/javascript; charset=utf-8')

@never_cache
@require_GET
def api(request):
    if not request.user.is_authenticated:return arena.error('Hãy đăng nhập.',401)
    if restricted(request):return arena.error('Không khả dụng trong kỳ thi hoặc với tài khoản bị khóa.',403)
    u=request.user;now=timezone.now();day=today(now);active=allowed()
    challenge=get_challenge(now) if active else None
    info=challenge_info(challenge,u)
    values=progress(u,now)
    keys=dict(AchievementUnlock.objects.filter(user=u).values_list('key','unlocked'))
    from .badge_display import sync_native,catalog
    from django.middleware.csrf import get_token
    display=sync_native(u,keys)
    icons=catalog()
    badges=[dict(key=key,title=title,description=description,metric=metric,target=target,
        icon=icon,tier=tier,value=values[metric],earned=key in keys,mini=icons[key]['mini'],
        unlocked=keys[key].isoformat() if key in keys else None)
        for key,title,description,metric,target,icon,tier in BADGES]
    completed=set(DailyCompletion.objects.filter(user=u,challenge__day__gte=day-timedelta(days=13))
        .values_list('challenge__day',flat=True))
    published=set(DailyChallenge.objects.filter(day__gte=day-timedelta(days=13),day__lte=day).values_list('day',flat=True))
    history=[dict(day=d.isoformat(),complete=d in completed,published=d in published)
             for d in (day-timedelta(days=n) for n in range(13,-1,-1))]
    return JsonResponse(dict(me=arena.public_player(u),now=now.isoformat(),day=day.isoformat(),
        ends=bounds(day)[1].isoformat(),enabled=active,challenge=info,
        stats=values,badges=badges,history=history,display=display,token=get_token(request),leaderboard=board(challenge) if info and not info.get('unavailable') else []))

def preflight():
    print('Problem candidates:',arena.valid_problems([]).count())
    print('Daily timezone:',VN)
    print('Achievement definitions:',len(BADGES))
    if not arena.choose_problem([]):raise RuntimeError('No eligible problem with tests; check online judge and Arena pool.')


MENU_KEY='froj_day'
MENU_PATH='/daily/'
MENU_LABEL='Thử thách'
MENU_REGEX=r'^/daily(?:/|$)|^/achievements(?:/|$)'

def install_menu():
    # Optional, conservative navigation insertion. Existing entries are never edited.
    try:Nav=apps.get_model('judge','NavigationBar')
    except LookupError:return 'MENU_SKIPPED: NavigationBar unavailable'
    fields={f.name for f in Nav._meta.get_fields()}
    if not {'key','label','path','regex','order','parent'}<=fields:return 'MENU_SKIPPED: schema differs'
    with transaction.atomic():
        if Nav.objects.filter(path=MENU_PATH).exists():return 'MENU_EXISTS'
        if Nav.objects.filter(key=MENU_KEY).exists():return 'MENU_SKIPPED: reserved key in use'
        last=Nav.objects.filter(parent__isnull=True).aggregate(m=Max('order'))['m'] or 0
        _,created=Nav.objects.get_or_create(key=MENU_KEY,defaults=dict(
            path=MENU_PATH,label=MENU_LABEL,regex=MENU_REGEX,order=last+1,parent=None))
        return 'MENU_CREATED' if created else 'MENU_EXISTS'

def remove_menu():
    try:Nav=apps.get_model('judge','NavigationBar')
    except LookupError:return
    row=Nav.objects.filter(key=MENU_KEY,path=MENU_PATH,label=MENU_LABEL,regex=MENU_REGEX,parent__isnull=True).first()
    if row and not row.get_children().exists():row.delete()
