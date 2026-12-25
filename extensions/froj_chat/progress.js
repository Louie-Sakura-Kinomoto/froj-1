(() => {
  'use strict';
  const $=id=>document.getElementById(id),achievements=location.pathname.startsWith('/achievements');
  let state=null,offset=0,filter='all',busy=false,last=0,selecting=false;
  const glyphs={spark:'✦',code:'‹/›',star:'★',crown:'♛',calendar:'▦',flame:'♨',trophy:'🏆',shield:'◆'};
  function add(parent,tag,text='',cls=''){
    const el=document.createElement(tag);el.className=cls;el.textContent=text;parent.append(el);return el;
  }
  function userName(p,tag,user,cls='name'){
    const e=add(p,tag,user.name,cls);
    if(user.badge?.mini){const img=add(e,'img');img.src=user.badge.mini;img.alt=user.badge.name;img.title=user.badge.name;img.style.cssText='width:1.15em;height:1.15em;vertical-align:-.18em;margin-left:.28em';}
    return e;
  }
  function avatar(parent,user){
    const img=add(parent,'img','','avatar');img.alt='';img.referrerPolicy='no-referrer';
    const fallback=()=>{const el=document.createElement('span');el.className='avatar';el.textContent=(user.name||'?').slice(0,2).toUpperCase();img.replaceWith(el)};
    img.addEventListener('error',fallback,{once:true});if(user.avatar)img.src=user.avatar;else fallback();
  }
  function link(p,label,href,cls='button'){const a=add(p,'a',label,cls);a.href=href;return a}
  function formatDuration(ms){const s=Math.max(0,Math.ceil(ms/1000));return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(x=>String(x).padStart(2,'0')).join(':')}
  function fmtDate(s){return new Date(s+'T12:00:00+07:00').toLocaleDateString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',weekday:'long',day:'numeric',month:'numeric',year:'numeric'})}
  function fmtTime(s){return new Date(s).toLocaleTimeString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false})}
  function bar(p,ratio){const wrap=add(p,'div','','bar'),inner=add(wrap,'span');inner.style.width=Math.max(0,Math.min(100,ratio*100))+'%';return wrap}
  function badge(p,b){
    const selected=state?.display?.selected===b.key;
    const c=add(p,'article','','badge-card'+(b.earned?' earned':'')+(selected?' selected':''));
    const row=add(c,'div','','badge-top'),medal=add(row,'div','','medal '+b.tier);
    if(b.earned&&b.mini){const img=add(medal,'img');img.src=b.mini;img.alt='';}else medal.textContent=glyphs[b.icon]||'✦';
    add(row,'span',selected?'✓ Đang hiển thị':b.earned?'✓ Đã mở':'Chưa mở',b.earned?'earned-mark':'locked-mark');
    const title=add(c,'div','','badge-title');add(title,'h3',b.title);add(title,'div',b.description,'badge-description');
    bar(c,b.earned?1:b.value/b.target);
    const detail=add(c,'div','','badge-progress');add(detail,'span',b.earned?'Hoàn thành':Math.min(b.value,b.target)+' / '+b.target);
    if(b.unlocked)add(detail,'span',new Date(b.unlocked).toLocaleDateString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'}));
    if(achievements&&b.earned){
      const btn=add(c,'button',selected?'Đang trưng bày':'Trưng bày','button secondary badge-select');
      btn.type='button';btn.disabled=selected||selecting;btn.onclick=()=>selectBadge(b.key);
    }
  }
  function renderDaily(s){
    $('date').textContent=fmtDate(s.day);
    const card=$('challenge');card.replaceChildren();
    const head=add(card,'div','','daily-head');
    add(head,'span',s.challenge?.complete?'✓ Đã hoàn thành':s.enabled?'Thử thách hôm nay':'Tạm dừng','tag');
    const timer=add(head,'span','','clock');timer.id='countdown';
    const d=s.challenge;
    if(!s.enabled||!d||d.unavailable){
      add(card,'h2',!s.enabled?'Thử thách đang tạm dừng':d?.unavailable?'Bài hôm nay không còn khả dụng':'Chưa tìm được bài phù hợp','daily-title');
      add(card,'div','Hãy quay lại sau ít phút.','muted');
    }else{
      add(card,'h2',d.name,'daily-title');add(card,'div',d.code+' · Mở lúc '+fmtTime(d.published),'muted small');
      const actions=add(card,'div','','daily-actions');
      if(d.url.startsWith('/'))link(actions,d.complete?'Xem lại bài':'Mở đề & nộp bài →',d.url,d.complete?'button secondary':'button');
      if(d.complete)add(actions,'span','AC lúc '+fmtTime(d.completed_at),'score');
      else add(actions,'span','AC để hoàn thành ngày hôm nay.','muted small');
    }
    const metrics=$('metrics');metrics.replaceChildren();
    for(const [key,label] of [['streak','Hiện tại'],['best','Kỷ lục'],['daily','Tổng ngày']]){
      const c=add(metrics,'div','','metric');add(c,'strong',String(s.stats[key]));add(c,'span',label,'small muted');
    }
    const cal=$('calendar');cal.replaceChildren();
    for(const h of s.history){
      const c=add(cal,'div','',(h.complete?'day done':h.published?'day':'day unpublished')+(h.day===s.day?' today':''));
      add(c,'span',h.day.slice(8)+'/'+h.day.slice(5,7),'muted small');add(c,'div',h.complete?'✓':h.published?'·':'—','day-box');
      c.title=h.day+(h.complete?' — Hoàn thành':h.published?' — Chưa hoàn thành':' — Không có thử thách');
    }
    const board=$('leaderboard');board.replaceChildren();
    if(!s.leaderboard.length)add(board,'div','Chưa có lượt AC hợp lệ hôm nay.','empty');
    s.leaderboard.forEach((u,i)=>{
      const r=add(board,'div','','row'),left=add(r,'div','','row-left');add(left,'span',String(i+1),'number');avatar(left,u);userName(left,'span',u);add(r,'span',fmtTime(u.submitted),'score small');
    });
    const recent=$('recent');recent.replaceChildren();
    const earned=s.badges.filter(b=>b.earned).sort((a,b)=>Date.parse(b.unlocked)-Date.parse(a.unlocked));
    if(!earned.length)add(recent,'div','Hãy AC bài đầu tiên để mở khóa huy hiệu.','empty');
    else earned.slice(0,2).forEach(b=>badge(recent,b));
  }
  function renderAchievements(s){
    const current=$('display-current');current.replaceChildren();
    if(s.display?.mini){const img=add(current,'img');img.src=s.display.mini;img.alt='';}
    add(current,'span',s.display?.name?'Đang hiển thị: '+s.display.name:'Chưa chọn huy hiệu','small muted');
    if(s.display?.selected){const hide=add(current,'button','Ẩn huy hiệu','button secondary');hide.disabled=selecting;hide.onclick=()=>selectBadge('none');}
    const earned=s.badges.filter(b=>b.earned).length;
    const summary=$('badge-summary');summary.replaceChildren();
    add(summary,'strong',earned+' / '+s.badges.length);bar(summary,earned/s.badges.length);
    $('achievement-stats').textContent=s.stats.solved+' bài AC · '+s.stats.daily+' ngày hoàn thành · '+s.stats.wins+' trận Arena thắng';
    const parent=$('badges');parent.replaceChildren();
    const list=s.badges.filter(b=>filter==='all'||(filter==='earned')===b.earned);
    list.forEach(b=>badge(parent,b));if(!list.length)add(parent,'div','Chưa có huy hiệu trong danh sách này.','empty');
  }
  function tick(){if(!state)return;const clock=$('countdown');if(clock)clock.textContent=formatDuration(Date.parse(state.ends)-Date.now()-offset);if(Date.now()+offset>=Date.parse(state.ends)&&Date.now()-last>1000)refresh()}
  function render(s){
    $('loading').hidden=true;$('daily-view').hidden=achievements;$('achievements-view').hidden=!achievements;
    const account=$('account');account.replaceChildren();avatar(account,s.me);userName(account,'span',s.me);
    if(achievements)renderAchievements(s);else renderDaily(s);tick();
  }
  async function selectBadge(key){
    if(selecting||!state)return;
    selecting=true;renderAchievements(state);
    try{
      const res=await fetch('/daily/badge/',{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':state.token},body:new URLSearchParams({key})});
      const data=await res.json();if(!res.ok)throw new Error(data.error||'Không thể chọn huy hiệu.');
      state.display=data.display;await refresh();
    }catch(e){$('notice').textContent=e.message;$('notice').hidden=false}
    finally{selecting=false;if(state)renderAchievements(state)}
  }
  async function refresh(){
    if(busy||document.hidden)return;busy=true;last=Date.now();
    try{
      const res=await fetch('/daily/api/',{cache:'no-store',credentials:'same-origin'});
      if(!res.headers.get('content-type')?.includes('application/json'))throw new Error('Hãy đăng nhập lại.');
      const data=await res.json();if(!res.ok)throw new Error(data.error||'Không thể cập nhật.');
      state=data;offset=Date.parse(data.now)-Date.now();$('notice').hidden=true;render(data);
    }catch(e){$('notice').textContent=e.message;$('notice').hidden=false}
    finally{busy=false}
  }
  $(achievements?'nav-achievements':'nav-daily').setAttribute('aria-current','page');
  $('filters').querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{
    filter=b.dataset.filter;$('filters').querySelectorAll('button').forEach(x=>x.classList.toggle('active',x===b));if(state)renderAchievements(state);
  }));
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
  setInterval(()=>{tick();if(Date.now()-last>=15000)refresh()},1000);
  refresh();
})();
