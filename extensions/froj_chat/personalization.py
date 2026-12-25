import io, warnings
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import JsonResponse, HttpResponse, FileResponse
from django.shortcuts import redirect
from django.middleware.csrf import get_token
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods
from django.urls import path
from django.db import transaction
from judge.models import Profile, MiscConfig
from PIL import Image, ImageOps
import json

def key(user): return 'frojbg_%s' % user.pk

def config(user):
    try:
        d=json.loads(MiscConfig.objects.get(key=key(user)).value)
        return {'dark':max(0,min(90,int(d['dark']))),'blur':max(0,min(20,int(d['blur']))),'image':bool(d['image'])}
    except (MiscConfig.DoesNotExist,ValueError,KeyError,TypeError): return {'dark':25,'blur':0,'image':False}

def filename(user): return 'personalization/%s.webp' % user.pk

@never_cache
@require_GET
def state(request):
    return JsonResponse(dict(config(request.user),authenticated=True) if request.user.is_authenticated else {'authenticated':False})

@login_required
@never_cache
@require_GET
def image(request):
    if not config(request.user)['image']: return HttpResponse(status=404)
    try: f=default_storage.open(filename(request.user),'rb')
    except FileNotFoundError: return HttpResponse(status=404)
    response=FileResponse(f,content_type='image/webp'); response['X-Content-Type-Options']='nosniff'; return response

@login_required
@never_cache
@require_http_methods(['GET','POST'])
def page(request):
    d=config(request.user); error=''
    if request.method=='POST':
        try:
            reset=request.POST.get('action')=='reset'
            dark=max(0,min(90,int(request.POST.get('dark',25))))
            blur=max(0,min(20,int(request.POST.get('blur',0))))
            upload=request.FILES.get('image'); data=None
            if upload and not reset:
                if upload.size>5*1024*1024: raise ValueError('Maximum upload: 5 MB')
                with warnings.catch_warnings():
                    warnings.simplefilter('error',Image.DecompressionBombWarning)
                    with Image.open(upload) as im:
                        if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>16000000: raise ValueError('Invalid format or image too large')
                        im=ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((1920,1080)); out=io.BytesIO(); im.save(out,'WEBP',quality=82); data=out.getvalue()
            with transaction.atomic():
                Profile.objects.select_for_update().get(user=request.user)
                d=config(request.user)
                if reset or data is not None:
                    default_storage.delete(filename(request.user))
                if data is not None:
                    saved=default_storage.save(filename(request.user),ContentFile(data))
                    if saved!=filename(request.user): default_storage.delete(saved); raise ValueError('Storage name conflict')
                d={'dark':dark,'blur':blur,'image':False if reset else bool(data is not None or d['image'])}
                MiscConfig.objects.update_or_create(key=key(request.user),defaults={'value':json.dumps(d)})
            return redirect('/personalization/')
        except (ValueError,OSError,Image.DecompressionBombError,Image.DecompressionBombWarning) as exc: error=str(exc)
    return HttpResponse(format_html('''<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FROJ Personalization</title><style>body{{font:16px system-ui;background:#101827;color:#eee;margin:24px}}main{{max-width:650px;margin:auto;background:#182436;padding:24px;border-radius:16px}}label{{display:block;margin:20px 0}}input[type=range]{{width:100%}}button{{padding:12px;margin:8px}}a{{color:#8df}}</style><script defer src="/personalization/client.js"></script><main><a href="/">FROJ</a><h1>Personalization</h1><p>{}</p><form method="post" enctype="multipart/form-data"><input type="hidden" name="csrfmiddlewaretoken" value="{}"><label>Ảnh nền (JPG, PNG, WebP; 5 MB)<input type="file" name="image" accept="image/jpeg,image/png,image/webp"></label><label>Độ tối: <output id="darkout">{}</output>%<input type="range" name="dark" min="0" max="90" value="{}" oninput="darkout.value=this.value"></label><label>Độ mờ: <output id="blurout">{}</output>px<input type="range" name="blur" min="0" max="20" value="{}" oninput="blurout.value=this.value"></label><button>Lưu</button><button name="action" value="reset">Khôi phục mặc định</button></form></main></html>''',error,get_token(request),d['dark'],d['dark'],d['blur'],d['blur']))

@require_GET
def client(request):
    from pathlib import Path
    return HttpResponse(Path(__file__).with_name('personalization.js').read_text(),content_type='application/javascript')

urlpatterns=[path('',page),path('state/',state),path('image/',image),path('client.js',client)]
