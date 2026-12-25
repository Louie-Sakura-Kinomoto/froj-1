"""Bridge Progress achievements into the native VNOJ Profile.badges catalog."""
from functools import wraps
from django.apps import apps
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST
from .models import AchievementUnlock

PREFIX='/static/froj-achievements/'
CACHE_SECONDS=30
TIER={'bronze':1,'silver':2,'gold':3,'purple':4}

def schema():
    Profile=apps.get_model('judge','Profile')
    Badge=Profile._meta.get_field('display_badge').related_model
    assert Profile._meta.get_field('badges').related_model==Badge
    fields={f.name for f in Badge._meta.fields}
    assert {'id','name','mini','full_size'}<=fields
    return Profile,Badge

def catalog():
    from .progress import BADGES
    return {k:dict(title=title,tier=tier,target=target,mini=PREFIX+k+'-mini.png',
                   full=PREFIX+k+'.png') for k,title,_,_,target,_,tier in BADGES}

def native_map():
    _,Badge=schema()
    paths={v['mini']:k for k,v in catalog().items()}
    out={}
    for b in Badge.objects.filter(mini__in=paths).only('id','name','mini'):
        key=paths[b.mini]
        if key in out:raise RuntimeError('Duplicate managed badge path: '+b.mini)
        out[key]=b
    return out

def bootstrap():
    _,Badge=schema()
    name_max=Badge._meta.get_field('name').max_length
    mini_max=Badge._meta.get_field('mini').max_length
    full_max=Badge._meta.get_field('full_size').max_length
    specs=catalog()
    for v in specs.values():
        assert len(v['mini'])<=mini_max and len(v['full'])<=full_max
    with transaction.atomic():
        count=0
        for key,v in specs.items():
            row,created=Badge.objects.get_or_create(mini=v['mini'],defaults={
                'name':v['title'][:name_max],'full_size':v['full']})
            if row.full_size!=v['full']:
                raise RuntimeError('Badge URL collision: '+v['mini'])
            count+=int(created)
    print('Native achievements registered:',len(specs),'new:',count)

def badge_cache_key(pk):return 'froj-namebadge-v1:'+str(pk)
def user_badge_key(uid):return 'froj-ui-badge-v1:'+str(uid)
def invalidate(profile):
    cache.delete_many([badge_cache_key(profile.pk),user_badge_key(profile.user_id)])

def public_badge(uid):
    if not apps.is_installed('judge'):return None
    key=user_badge_key(uid);hit=cache.get(key)
    if hit is None:
        Profile,_=schema()
        data=Profile.objects.filter(user_id=uid).values_list('display_badge__mini','display_badge__name').first()
        hit=dict(mini=data[0],name=data[1]) if data and data[0] and data[0].startswith(PREFIX) else {}
        cache.set(key,hit,CACHE_SECONDS)
    return hit or None


def display_data(profile):
    """Respect selected native badge and cached FK; don't fetch deferred fields every render."""
    if 'display_badge_id' in profile.__dict__ and profile.display_badge_id is None:return None
    field=profile._meta.get_field('display_badge')
    if field.is_cached(profile):
        badge=field.get_cached_value(profile)
        return (badge.mini,badge.name) if badge else None
    key=badge_cache_key(profile.pk)
    hit=cache.get(key)
    if hit is not None:
        # A loaded ID can detect stale cached selections even after native profile edit.
        bid,mini,name=hit
        if 'display_badge_id' not in profile.__dict__ or bid==profile.display_badge_id:
            return (mini,name) if bid else None
    Profile,_=schema()
    selected=Profile.objects.filter(pk=profile.pk).values_list(
        'display_badge_id','display_badge__mini','display_badge__name').first() or (None,None,None)
    cache.set(key,selected,CACHE_SECONDS)
    return (selected[1],selected[2]) if selected[0] else None

def install_name_renderer():
    """Register a wrapper around the existing VNOJ helper (no template replacement)."""
    from judge.jinja2 import reference
    from judge.jinja2 import registry
    original=reference.link_user
    if getattr(original,'froj_achievement_wrapper',False):return original
    Profile,_=schema()
    @wraps(original)
    def wrapped(user):
        rendered=original(user)
        # If upstream already rendered its own badge, preserve it and do not duplicate it.
        if '<img' in str(rendered).lower():return rendered
        profile=user if isinstance(user,Profile) else user.profile
        data=display_data(profile)
        if not data or not data[0]:return rendered
        img=format_html('<img src="{}" title="{}" alt="{}" decoding="async" style="height:1.15em;width:1.15em;object-fit:contain;vertical-align:-0.18em;margin-left:0.28em;" />',data[0],data[1],data[1])
        result=str(rendered)
        if result.endswith('</span>'):return mark_safe(result[:-7]+str(img)+'</span>')
        return mark_safe(result+str(img))
    wrapped.froj_achievement_wrapper=True
    # Registry decorator is the normal VNOJ integration. Check the active Jinja
    # environment in preflight; fail staging rather than touching the live source.
    try:
        registry.function('link_user')(wrapped)
    except (ValueError,KeyError,AssertionError):
        # Some registries reject an existing name. Replace only the specific
        # known mapping when its current value is the original function.
        functions=getattr(registry,'functions',None)
        if not isinstance(functions,dict) or functions.get('link_user') is not original:raise
        functions['link_user']=wrapped
    reference.link_user=wrapped

    from django.template import engines

    for engine in engines.all():
        env = getattr(engine, "env", None)
        if env is not None and "link_user" in env.globals:
            env.globals["link_user"] = wrapped

    return wrapped

def check_renderer():
    from django.template import engines
    fn=install_name_renderer()
    active=[e for e in engines.all() if hasattr(e,'env') and 'link_user' in e.env.globals]
    assert active,'Jinja link_user registry not found'
    assert all(e.env.globals['link_user'] is fn for e in active),'Jinja did not register patched link_user'
    print('Native Jinja username badge renderer: OK')

def sync_native(user,earned_keys):
    Profile,_=schema()
    specs=catalog();managed=native_map()
    if len(managed)!=len(specs):raise RuntimeError('Native catalog is incomplete; run bootstrap.')
    earned={key:managed[key] for key in earned_keys if key in managed}
    all_ids=[b.pk for b in managed.values()]
    # Lock one Profile row while granting native badges and selecting the first.
    with transaction.atomic():
        p=Profile.objects.select_for_update().get(user=user)
        owned=set(p.badges.filter(pk__in=all_ids).values_list('pk',flat=True))
        new=[b.pk for b in earned.values() if b.pk not in owned]
        if new:
            p.badges.add(*new)
            # Only auto-display on the first achievement grant, and never replace
            # existing custom/admin badges or an intentionally cleared later choice.
            if not owned and p.display_badge_id is None:
                best=max(earned,key=lambda k:(TIER[specs[k]['tier']],specs[k]['target'],k))
                p.display_badge_id=earned[best].pk
                p.save(update_fields=['display_badge'])
                invalidate(p)
        selected=p.display_badge_id
        selected_key=next((k for k,b in managed.items() if b.pk==selected),None)
        name=p.display_badge.name if selected else None
    return {'selected':selected_key,'name':name,'mini':specs[selected_key]['mini'] if selected_key else None}

@never_cache
@csrf_protect
@require_POST
def select(request):
    from . import progress,arena
    if not request.user.is_authenticated:return arena.error('Hãy đăng nhập.',401)
    if progress.restricted(request):return arena.error('Không khả dụng.',403)
    u=request.user;key=request.POST.get('key','')
    if key!='none' and key not in catalog():return arena.error('Huy hiệu không hợp lệ.')
    if not cache.add('froj-badge-select:'+str(u.pk),1,1):return arena.error('Vui lòng thử lại.',429)
    earned=set(AchievementUnlock.objects.filter(user=u).values_list('key',flat=True))
    if key!='none' and key not in earned:return arena.error('Chưa mở khóa huy hiệu này.',403)
    sync_native(u,earned)
    Profile,_=schema();managed=native_map()
    with transaction.atomic():
        p=Profile.objects.select_for_update().get(user=u)
        if key=='none':
            # Do not remove an existing manually selected native admin/custom badge.
            if p.display_badge_id not in {b.pk for b in managed.values()}:
                return arena.error('Hãy đổi huy hiệu gốc trong trang chỉnh hồ sơ.',409)
            p.display_badge_id=None
        else:
            b=managed[key]
            if not p.badges.filter(pk=b.pk).exists():return arena.error('Chưa sở hữu huy hiệu.',403)
            p.display_badge_id=b.pk
        p.save(update_fields=['display_badge'])
        invalidate(p)
    return JsonResponse({'ok':True,'display':{'selected':None,'name':None,'mini':None} if key=='none' else {'selected':key,'name':b.name,'mini':b.mini}})

def backfill():
    from django.contrib.auth import get_user_model
    ids=list(AchievementUnlock.objects.order_by().values_list('user_id',flat=True).distinct())
    User=get_user_model()
    for u in User.objects.filter(pk__in=ids,is_active=True).iterator(chunk_size=100):
        keys=AchievementUnlock.objects.filter(user=u).values_list('key',flat=True)
        sync_native(u,keys)
    print('Existing achievement owners synchronized:',len(ids))

def preflight():
    _,Badge=schema()
    for v in catalog().values():
        assert len(v['mini'])<=Badge._meta.get_field('mini').max_length
        assert len(v['full'])<=Badge._meta.get_field('full_size').max_length
    native_map()
    check_renderer()
