"""FROJ Arena. Match state is isolated from judge and contest rating tables."""
import secrets
import zipfile
import yaml
from datetime import timedelta
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.views import redirect_to_login
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from .models import ArenaDuel, ArenaPlayer

User = get_user_model()
DURATIONS = (5, 10, 15, 30)
COUNTDOWN = 10
GRACE = timedelta(seconds=90)
PENDING = ('QU', 'P', 'G')
TERMINAL = ('finished', 'cancelled', 'declined', 'expired')
GAME = Path(__file__).with_name('arena.html')
MAIN_URL = 'https://froj.duckdns.org'


def models():
    return tuple(apps.get_model('judge', n) for n in
                 ('Problem','Submission','Judge','Profile','MiscConfig'))


def error(msg, status=400):
    return JsonResponse({'error':msg},status=status)


def duel_q(uid):
    return Q(challenger_id=uid)|Q(opponent_id=uid)


def enabled():
    return not models()[-1].objects.filter(key='arena_enabled',value='off').exists()


def unavailable(user):
    try:
        p = user.profile
        return (not user.is_active or p.display_rank == 'banned' or
                bool(p.current_contest and p.current_contest.live))
    except ObjectDoesNotExist:
        return True


def locked_users(a,b):
    users = list(User.objects.select_for_update().filter(pk__in=[a,b]).order_by('pk'))
    if len(users)!=2:
        raise User.DoesNotExist
    return {u.pk:u for u in users}


def valid_problems(ids):
    Problem, Submission, Judge, Profile, Config = models()
    # Explicitly exclude restricted, deleted, archived, upcoming/live contest problems.
    base = Problem.objects.filter(is_public=True, deleted_at__isnull=True,
        archived_at__isnull=True, organization__isnull=True,
        is_organization_private=False)
    ContestProblem = apps.get_model('judge', 'ContestProblem')

    contest_problems = ContestProblem.objects.filter(
        contest__end_time__gt=timezone.now()
    ).values('problem_id')

    base = base.exclude(pk__in=contest_problems)
    if ids:
        solved = Submission.objects.filter(user__user_id__in=ids, status='D',
            result='AC', is_pretested=False).values('problem_id')
        base = base.exclude(pk__in=solved)
        for relation in ('authors','curators','testers','banned_users'):
            model = Problem._meta.get_field(relation).related_model
            lookup = relation + ('__pk__in' if model == User else '__user_id__in')
            base = base.exclude(**{lookup:ids})
    supported = Judge.objects.filter(online=True,is_blocked=False,is_disabled=False)
    if not supported.exists():
        return base.none()
    # Runtime names supported by at least one online judge.
    lang_ids = supported.values_list('runtimes__id',flat=True)
    base = base.filter(allowed_languages__id__in=lang_ids,
                       allowed_languages__file_only=False)
    # Storage filtering is conservative: a configured storage must be mounted
    # on an online judge. Default (NULL) problems still need a local init.yml.
    available = set()

    for judge in supported:
        if isinstance(judge.storages, list):
            available.update(
                x for x in judge.storages
                if isinstance(x, str)
            )

    base = base.filter(storage__in=available)
    pool = Config.objects.filter(key='arena_pool').values_list('value',flat=True).first() or ''
    if pool.strip():
        base = base.filter(code__in=pool.replace(',',' ').split()[:5000])
    return base.distinct()


def has_data(problem):
    # Only direct local directories or explicitly identified storage namespaces.
    # Paths are never built from arbitrary request parameters.
    root = Path(getattr(settings,'FROJ_ARENA_PROBLEM_ROOT','/data/problems')).resolve()
    code = problem.code
    if not code or code in ('.','..') or '/' in code or '\\' in code:
        return False
    storage = getattr(problem,'storage',None)
    namespaces = []

    if isinstance(storage, str) and storage:
        if storage not in ('.', '..') and '/' not in storage:
            namespaces.append(storage)

    if storage:
        for attr in ('namespace','key','name'):
            val = getattr(storage,attr,None)
            if isinstance(val,str) and val and val not in ('.','..') and '/' not in val and '\\' not in val:
                namespaces.append(val)
    paths = [root/code/'init.yml'] + [root/x/code/'init.yml' for x in namespaces]
    def checked_path(folder,name):
        if not isinstance(name,str) or not name or Path(name).is_absolute():
            return None
        target=(folder/name).resolve()
        return target if target.is_relative_to(folder.resolve()) else None

    def check_init(p):
        if not p.resolve().is_relative_to(root) or not p.is_file() or not 0 < p.stat().st_size <= 2_000_000:
            return False
        data=yaml.safe_load(p.read_text(encoding='utf8'))
        if not isinstance(data,dict) or not isinstance(data.get('test_cases'),list):
            return False
        cases=[]
        for case in data['test_cases']:
            if isinstance(case,dict) and isinstance(case.get('batched'),list):
                cases.extend(case['batched'])
            else:
                cases.append(case)
        if not cases or len(cases)>10000:
            return False
        folder=p.parent
        archive_names=set()
        if data.get('archive'):
            archive=checked_path(folder,data['archive'])
            if archive is None or not archive.is_file():
                return False
            with zipfile.ZipFile(archive) as z:
                archive_names=set(z.namelist())
        for case in cases:
            if not isinstance(case,dict):
                return False
            for key in ('in','out'):
                name=case.get(key)
                path=checked_path(folder,name)
                if path is None or not (path.is_file() or name in archive_names):
                    return False
        return True

    for p in paths:
        try:
            if check_init(p):
                return True
        except (OSError,ValueError,KeyError,TypeError,UnicodeError,yaml.YAMLError,zipfile.BadZipFile):
            continue
    return False


def choose_problem(ids):
    # Sample candidates without ORDER BY RAND() or scanning test files.
    rows = list(valid_problems(ids).only(
        'id','code','name','storage')[:5000])
    secrets.SystemRandom().shuffle(rows)
    for p in rows:
        if has_data(p):
            return p
    return None


def eligible_submissions(d):
    _, Submission, _, _, _ = models()
    return Submission.objects.filter(problem_id=d.problem_id,
        user__user_id__in=[d.challenger_id,d.opponent_id],
        date__gte=d.starts,date__lt=d.ends,contest_object__isnull=True,
        is_pretested=False,rejudged_date__isnull=True)


def elo_delta(a,b,score):
    expected=1/(1+10**(max(-1600,min(1600,b-a))/400))
    return round(32*(score-expected))


def finalize(d, now, winner=None, submission=None, reason='timeout', rated=True):
    # Caller holds both user locks and duel row lock.
    if d.status!='active':
        return
    if rated:
        players = {}
        for uid in sorted([d.challenger_id,d.opponent_id]):
            p,_=ArenaPlayer.objects.get_or_create(user_id=uid)
            players[uid]=p
        a,b=players[d.challenger_id],players[d.opponent_id]
        score=0.5 if winner is None else float(winner==a.user_id)
        delta=elo_delta(a.rating,b.rating,score)
        # Bound rating at zero and conserve points between players.
        delta=max(-a.rating,min(b.rating,delta))
        a.rating+=delta; b.rating-=delta
        if score==1:
            a.wins+=1;b.losses+=1
        elif score==0:
            b.wins+=1;a.losses+=1
        else:
            a.draws+=1;b.draws+=1
        a.save(update_fields=['rating','wins','losses','draws'])
        b.save(update_fields=['rating','wins','losses','draws'])
        d.challenger_delta=delta; d.opponent_delta=-delta
        if d.season_id:
            from . import arena_ranked
            arena_ranked.rate(d,winner)
    d.status='finished' if rated else 'cancelled'
    d.winner_id=winner
    d.winning_submission=submission
    d.reason=reason
    d.finished=now
    d.save(update_fields=['status','winner','winning_submission','reason','finished',
                          'challenger_delta','opponent_delta','season_challenger_delta','season_opponent_delta'])


def settle(d, now):
    # No background worker is needed. Polls and challenge actions settle a row
    # idempotently under locks. Judge results are the only source of victories.
    if d.status=='pending' and now>=d.expires:
        d.status='expired';d.finished=now
        d.save(update_fields=['status','finished'])
    if d.status!='active' or now<d.starts:
        return
    Problem=models()[0]
    if not Problem.objects.filter(pk=d.problem_id,is_public=True,deleted_at__isnull=True,
                                  archived_at__isnull=True,is_organization_private=False,
                                  organization__isnull=True).exists():
        finalize(d,now,reason='problem_unavailable',rated=False)
        return
    qs=eligible_submissions(d)
    cutoff=d.ends+GRACE
    ac=qs.filter(status='D',result='AC',judged_date__isnull=False,
        judged_date__lte=cutoff).order_by('date','pk').values(
            'pk','date','user__user_id').first()
    not_resolved=qs.filter(Q(status__in=PENDING)|Q(judged_date__gt=cutoff)|
        Q(status='D',judged_date__isnull=True))
    if ac:
        earlier=not_resolved.filter(Q(date__lt=ac['date'])|
            Q(date=ac['date'],pk__lt=ac['pk'])).exists()
        if qs.filter(status='IE').filter(Q(date__lt=ac['date'])|Q(date=ac['date'],pk__lt=ac['pk'])).exists():
            finalize(d,now,reason='judge_error',rated=False)
        elif not earlier:
            finalize(d,now,ac['user__user_id'],ac['pk'],'accepted')
        elif now>=cutoff:
            finalize(d,now,reason='judge_timeout',rated=False)
    elif now>=d.ends:
        if not not_resolved.exists():
            # An IE is infrastructure failure, not a fair draw.
            if qs.filter(status='IE').exists():
                finalize(d,now,reason='judge_error',rated=False)
            else:
                finalize(d,now,reason='timeout')
        elif now>=cutoff:
            finalize(d,now,reason='judge_timeout',rated=False)


def refresh_duel(pk, uid):
    # Resolve identity first, then lock users in a consistent global order.
    ref=ArenaDuel.objects.filter(duel_q(uid),pk=pk).values(
        'challenger_id','opponent_id').first()
    if not ref:
        raise ArenaDuel.DoesNotExist
    with transaction.atomic():
        locked_users(ref['challenger_id'],ref['opponent_id'])
        d=ArenaDuel.objects.select_for_update().get(pk=pk)
        settle(d,timezone.now())
        return d


def settle_for_user(uid):
    ids=list(ArenaDuel.objects.filter(duel_q(uid),status__in=['active','pending'])
             .values_list('pk',flat=True)[:30])
    for pk in ids:
        try:
            refresh_duel(pk,uid)
        except ObjectDoesNotExist:
            pass


def public_player(user):
    from judge.jinja2.gravatar import gravatar
    from .badge_display import public_badge
    return {'id':user.pk,'name':user.username,'avatar':gravatar(user.email,size=80),'badge':public_badge(user.pk)}


def timestamp(x):
    return x.isoformat() if x else None


def serialize(d, uid, now, detail=True):
    from django.urls import reverse
    values=dict(id=d.pk,state=d.status,challenger=public_player(d.challenger),
        opponent=public_player(d.opponent),duration=d.duration,
        expires=timestamp(d.expires),starts=timestamp(d.starts),ends=timestamp(d.ends),
        winner=d.winner_id,reason=d.reason,finished=timestamp(d.finished),
        delta=d.challenger_delta if d.challenger_id==uid else d.opponent_delta,
        winning_submission=d.winning_submission, season=d.season.number if d.season_id else None,
        season_delta=d.season_challenger_delta if d.challenger_id==uid else d.season_opponent_delta)
    # Do not reveal the problem before the synchronized server start.
    if d.starts and now>=d.starts and d.problem_id:
        try:
            url=reverse('problem_detail',args=[d.problem_code])
        except Exception:
            url='/problem/'+d.problem_code
        values['problem']={'code':d.problem_code,'name':d.problem_name,'url':url}
        if detail and d.status=='active':
            qs=eligible_submissions(d)
            latest={}
            # Restrict output to result and timestamp, never source or private testcase data.
            for user_id in (d.challenger_id,d.opponent_id):
                row=qs.filter(user__user_id=user_id).order_by('-date','-pk').values(
                    'status','result','date').first()
                if row:
                    latest[str(user_id)]={'status':row['result'] or row['status'],
                        'date':timestamp(row['date'])}
            values['latest']=latest
            values['waiting']=now>=d.ends
    return values


def dashboard(request,u):
    settle_for_user(u.pk)
    now=timezone.now()
    qs=ArenaDuel.objects.filter(duel_q(u.pk)).select_related('challenger','opponent','season')
    live=qs.filter(status__in=['active','pending']).order_by('-pk')[:20]
    history=qs.filter(status__in=TERMINAL).order_by('-pk')[:20]
    own=ArenaPlayer.objects.filter(user=u).values('rating','wins','losses','draws').first()
    top=list(ArenaPlayer.objects.filter(user__is_active=True)
             .exclude(user__profile__display_rank='banned').select_related('user')
             .order_by('-rating','-wins','user_id')[:30])
    from . import arena_ranked
    return JsonResponse(dict(**arena_ranked.dashboard(request,u,now),me=public_player(u),token=get_token(request),
        now=timestamp(now),enabled=enabled(),player=own or dict(rating=1000,wins=0,losses=0,draws=0),
        matches=[serialize(d,u.pk,now) for d in live],
        history=[serialize(d,u.pk,now,False) for d in history],
        leaderboard=[dict(**public_player(p.user),rating=p.rating,wins=p.wins,
                          losses=p.losses,draws=p.draws) for p in top]))


def make_challenge(u,data):
    name=data.get('opponent','').strip()
    duration=data.get('duration','')
    if duration not in tuple(map(str,DURATIONS)) or not 1<=len(name)<=150:
        return error('Tên đối thủ hoặc thời gian không hợp lệ.')
    other=User.objects.get(username=name,is_active=True)
    if other.pk==u.pk:
        return error('Không thể tự thách đấu.')
    settle_for_user(u.pk);settle_for_user(other.pk)
    with transaction.atomic():
        people=locked_users(u.pk,other.pk)
        if any(unavailable(x) for x in people.values()):
            return error('Một người không thể tham gia Arena lúc này.')
        now=timezone.now()
        # Inactive pending rows are ignored even if another client's poll stops.
        busy=ArenaDuel.objects.filter(Q(challenger_id__in=people)|Q(opponent_id__in=people),
                                      status='active').exists()
        if busy:
            return error('Một người đang có trận đấu.',409)
        if ArenaDuel.objects.filter(challenger=u,status='pending',expires__gt=now).exists():
            return error('Anh còn một lời thách đấu chưa được xử lý.',409)
        if ArenaDuel.objects.filter(opponent=other,status='pending',expires__gt=now).count()>=5:
            return error('Đối thủ có quá nhiều lời mời.',409)
        d=ArenaDuel.objects.create(challenger=u,opponent=other,
            duration=int(duration),expires=now+timedelta(minutes=2))
        return JsonResponse({'ok':True,'id':d.pk})


def answer_challenge(u,op,data):
    raw=data.get('id','')
    if not raw.isascii() or not raw.isdigit() or len(raw)>18:
        return error('Trận đấu không hợp lệ.')
    ref=ArenaDuel.objects.filter(duel_q(u.pk),pk=int(raw)).values(
        'challenger_id','opponent_id').first()
    if not ref:
        return error('Không có quyền hoặc không tìm thấy.',404)
    for uid in (ref['challenger_id'],ref['opponent_id']):
        settle_for_user(uid)
    with transaction.atomic():
        people=locked_users(ref['challenger_id'],ref['opponent_id'])
        d=ArenaDuel.objects.select_for_update().get(pk=int(raw))
        now=timezone.now()
        settle(d,now)
        if d.status!='pending':
            return error('Lời thách đấu đã hết hiệu lực.',409)
        if op in ('accept','decline') and d.opponent_id!=u.pk or op=='cancel' and d.challenger_id!=u.pk:
            return error('Không có quyền.',403)
        if op!='accept':
            d.status='declined' if op=='decline' else 'cancelled'
            d.finished=now;d.reason='invitation'
            d.save(update_fields=['status','finished','reason'])
            return JsonResponse({'ok':True})
        if any(unavailable(p) for p in people.values()):
            return error('Một người không thể tham gia Arena lúc này.')
        if ArenaDuel.objects.filter(Q(challenger_id__in=people)|Q(opponent_id__in=people),
                                    status='active').exists():
            return error('Một người đang có trận đấu.',409)
        problem=choose_problem(list(people))
        if not problem:
            return error('Không tìm được bài hợp lệ chưa AC bởi cả hai. Hãy thử đối thủ khác.',409)
        start=timezone.now()+timedelta(seconds=COUNTDOWN)
        if start-timedelta(seconds=COUNTDOWN)>=d.expires:
            d.status='expired';d.finished=timezone.now()
            d.save(update_fields=['status','finished'])
            return error('Lời thách đấu đã hết hiệu lực.',409)
        d.problem_id=problem.pk;d.problem_code=problem.code;d.problem_name=problem.name
        d.starts=start;d.ends=start+timedelta(minutes=d.duration);d.status='active'
        d.save(update_fields=['problem_id','problem_code','problem_name','starts','ends','status'])
        from .models import ArenaQueue
        ArenaQueue.objects.filter(user_id__in=people).delete()
        # Leave unrelated pending invites untouched; accepting them will be
        # refused while either user is busy. No cross-pair row locking.
        return JsonResponse({'ok':True,'id':d.pk})


@never_cache
@csrf_protect
@require_http_methods(['GET','POST'])
def api(request):
    u=request.user
    if not u.is_authenticated or not u.is_active:
        return error('Hãy đăng nhập.',401)
    if getattr(settings,'VNOJ_OFFICIAL_CONTEST_MODE',False) or unavailable(u) or getattr(request,'in_contest',False):
        return error('Arena không khả dụng trong kỳ thi hoặc với tài khoản bị khóa.',403)
    try:
        if request.method=='GET':
            return dashboard(request,u)
        data=request.POST
        op=data.get('op','')
        if op in ('queue_join','queue_leave','queue_tick'):
            from . import arena_ranked
            return arena_ranked.queue_action(u,op,data)
        if op not in ('challenge','accept','decline','cancel'):
            return error('Thao tác không hợp lệ.')
        if not enabled():
            return error('Arena đang tắt.',403)
        if not cache.add('froj-arena-action:'+str(u.pk),1,2):
            return error('Chờ 2 giây nhé.',429)
        if op=='challenge':
            return make_challenge(u,data)
        return answer_challenge(u,op,data)
    except ObjectDoesNotExist:
        return error('Không có quyền hoặc không tìm thấy.',404)


@never_cache
@require_http_methods(['GET'])
def page(request):
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    return HttpResponse(GAME.read_text(encoding='utf8'),content_type='text/html; charset=utf-8',
        headers={'X-Robots-Tag':'noindex','Referrer-Policy':'same-origin',
                 'Content-Security-Policy':"default-src 'self'; img-src 'self' https://www.gravatar.com https://secure.gravatar.com data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})


@never_cache
@require_http_methods(['GET'])
def asset(request):
    name='arena.js'
    return HttpResponse(Path(__file__).with_name(name).read_bytes(),
        content_type='application/javascript; charset=utf-8')


def preflight():
    Problem,Submission,Judge,Profile,Config=models()
    print('Arena eligible problem candidates:',valid_problems([]).count())
    example=choose_problem([])
    if not example:
        raise RuntimeError('No public test-backed problem on an online judge. Inspect arena pool and storage.')
    print('Arena verified available test data:',example.code)
