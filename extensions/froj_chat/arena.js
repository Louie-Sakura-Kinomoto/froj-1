(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  let state=null, offset=0, inFlight=false, busy=false, lastPoll=0, displayedMatch='', clock=null;
  let boardSeason='',queueBusy=false,lastQueue=0;
  const notice=msg=>{$('notice').textContent=msg;$('notice').classList.toggle('show',!!msg)};
  function add(p,tag,text='',cls=''){
    const e=document.createElement(tag);e.className=cls;e.textContent=text;p.append(e);return e;
  }
  function name(p,tag,user,cls='name'){
    const e=add(p,tag,user.name,cls);
    if(user.badge?.mini){const img=add(e,'img','','name-badge');img.src=user.badge.mini;img.title=user.badge.name;img.alt=user.badge.name;}
    return e;
  }
  function avatar(p,user){
    const img=document.createElement('img');img.className='avatar';img.alt='';
    const fallback=()=>{const span=document.createElement('span');span.className='avatar fallback';span.textContent=(user.name||'?').slice(0,2).toUpperCase();img.replaceWith(span)};
    img.referrerPolicy='no-referrer';p.append(img);img.addEventListener('error',fallback,{once:true});
    if(user.avatar)img.src=user.avatar;else fallback();
  }
  function button(p,s,fn,cls='secondary'){
    const b=add(p,'button',s,cls);b.type='button';b.onclick=fn;b.disabled=busy;return b;
  }
  function link(p,text,href,cls='button'){
    const a=add(p,'a',text,cls);a.href=href;return a;
  }
  function empty(p,s){p.replaceChildren();add(p,'div',s,'empty')}
  function fmtTime(ms){
    const s=Math.max(0,Math.ceil(ms/1000));
    return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
  }
  async function api(data=null){
    const response=await fetch('/arena/api/'+(!data&&boardSeason&&boardSeason!=='all'?'?season='+encodeURIComponent(boardSeason):''),data?{
      method:'POST',body:new URLSearchParams(data),headers:{'X-CSRFToken':state.token},
      credentials:'same-origin'
    }:{cache:'no-store',credentials:'same-origin'});
    if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Hãy đăng nhập hoặc tải lại Arena.');
    const r=await response.json();if(!response.ok)throw Error(r.error||'Không thể kết nối.');
    return r;
  }
  async function action(data){
    if(busy||queueBusy||!state)return;
    busy=true;notice('');
    if(data.op==='queue_join')lastQueue=Date.now();
    $('send').disabled=true;
    try{await api(data);await refresh(true)}
    catch(e){notice(e.message)}
    finally{busy=false;if(state)render(state);}
  }
  function showProfile(s){
    const p=$('profile');p.replaceChildren();add(p,'h2','Hồ sơ Arena');
    const row=add(p,'div','','profile');avatar(row,s.me);name(row,'span',s.me);
    add(p,'div',String(s.player.rating),'rating');add(p,'small','Elo toàn thời gian','muted');
    const stats=add(p,'div','','stats');
    for(const [k,label] of [['wins','Thắng'],['draws','Hòa'],['losses','Thua']]){
      const item=add(stats,'div');add(item,'strong',String(s.player[k]));add(item,'small',label);
    }
    $('account').textContent=s.me.name;
  }
  function showSeason(s){
    const p=$('season-profile'),sp=s.season_player;
    p.replaceChildren();
    const head=add(p,'div','','season-head');add(head,'h2','Season '+s.season.number);
    add(head,'span',sp.rank,'rank-label rank-'+sp.rank);
    add(p,'div',String(sp.rating),'rating');add(p,'small','Elo xếp hạng mùa này','muted');
    const meta=add(p,'div','','season-meta');
    const days=Math.max(0,Math.ceil((Date.parse(s.season.ends)-Date.now()-offset)/86400000));
    add(meta,'span','Còn '+days+' ngày','small muted');
    add(meta,'span',new Date(s.season.ends).toLocaleDateString('vi-VN'),'small muted');
    const stats=add(p,'div','','stats');
    for(const [k,label] of [['wins','Thắng'],['draws','Hòa'],['losses','Thua']]){
      const item=add(stats,'div');add(item,'strong',String(sp[k]));add(item,'small',label);
    }
  }
  function showQueue(s){
    const q=s.queue,active=s.matches.some(m=>m.state==='active');
    $('queue-state').textContent=q?'Đang tìm đối thủ':active?'Đang thi đấu':'Sẵn sàng';
    $('queue-state').classList.toggle('queue-searching',!!q);
    $('queue-join').hidden=!!q;$('queue-leave').hidden=!q;
    $('queue-duration').disabled=!!q||busy||active||!s.enabled||!s.ranked_enabled;
    if(q)$('queue-duration').value=String(q.duration);
    $('queue-join').disabled=busy||active||queueBusy||!s.enabled||!s.ranked_enabled;
    $('queue-leave').disabled=busy||queueBusy;
    $('queue-info').textContent=q?'Đang tìm · '+fmtTime(Date.now()+offset-Date.parse(q.joined))+' · Elo ±'+q.tolerance:
      !s.ranked_enabled?'Xếp hạng đang tạm tắt.':'Đấu cùng người có Elo tương đương, tích điểm theo mùa.';
  }
  function deltaLabel(d){
    const val=d.season ? d.season_delta : d.delta;
    return (val>0?'+':'')+String(val??0)+(d.season?' Elo mùa':' Elo');
  }
  function opponent(d){return d.challenger.id===state.me.id?d.opponent:d.challenger}
  function showInvites(s){
    const p=$('invites');p.replaceChildren();
    const list=s.matches.filter(m=>m.state==='pending');
    if(!list.length){empty(p,'Không có lời mời nào.');return}
    for(const d of list){
      const inc=d.opponent.id===s.me.id,other=opponent(d);
      const row=add(p,'div','','row'),left=add(row,'div','','row-left');
      avatar(left,other);const col=add(left,'div');
      name(col,'div',other);add(col,'div',(inc?'Thách đấu anh':'Đang chờ phản hồi')+' · '+d.duration+' phút','small muted');
      const controls=add(row,'div','','row-buttons');
      if(inc){
        button(controls,'Chấp nhận',()=>action({op:'accept',id:d.id}),'');
        button(controls,'Từ chối',()=>action({op:'decline',id:d.id}));
      }else button(controls,'Hủy',()=>action({op:'cancel',id:d.id}));
    }
  }
  function status(d){
    if(d.state==='finished'){
      if(!d.winner)return ['Hòa',''];
      return d.winner===state.me.id?['Chiến thắng','win']:['Thất bại','loss'];
    }
    const text=d.reason==='judge_timeout'?'Hủy · judge quá hạn':d.reason==='judge_error'?'Hủy · lỗi máy chấm':d.reason==='problem_unavailable'?'Hủy · bài không khả dụng':
      d.state==='declined'?'Đã từ chối':d.state==='expired'?'Hết hạn':'Đã hủy';
    return [text,''];
  }
  function showHistory(s){
    const p=$('history');p.replaceChildren();
    if(!s.history.length){empty(p,'Chưa có trận đấu nào.');return}
    for(const d of s.history){
      const row=add(p,'div','','row'),left=add(row,'div','','row-left'),other=opponent(d);
      avatar(left,other);const col=add(left,'div','','history-line');
      name(col,'div',other);add(col,'div',(d.problem?.name||'Lời mời')+' · '+d.duration+' phút'+(d.season?' · S'+d.season:''),'small muted clamp');
      const right=add(row,'div');const [label,cls]=status(d);
      add(right,'div',label,'history-status '+cls);
      if(d.state==='finished')add(right,'div',deltaLabel(d),'small muted');
    }
  }
  function showLeaderboard(s){
    const select=$('board-season');
    const selected=boardSeason==='all'?'all':String(s.selected_season);
    select.replaceChildren();
    for(const n of s.seasons){
      const o=add(select,'option','Season '+n);o.value=String(n);
    }
    const all=add(select,'option','Mọi thời gian');all.value='all';select.value=selected;
    const p=$('leaderboard');p.replaceChildren();
    const list=selected==='all'?s.leaderboard:s.season_leaderboard;
    if(!list.length){empty(p,'Chưa có xếp hạng.');return}
    list.forEach((u,i)=>{
      const row=add(p,'div','','row'),left=add(row,'div','','row-left');
      add(left,'span',String(i+1),'ranknum');avatar(left,u);
      const info=add(left,'div');name(info,'span',u);
      if(u.rank)add(info,'div',u.rank,'small rank-'+u.rank);
      add(row,'span',String(u.rating),'rankscore');
    });
  }
  function showMatch(s){
    const p=$('match'), d=s.matches.find(m=>m.state==='active');
    if(!d){
      clock=null;const result=s.history.find(m=>m.finished&&Date.now()+offset-Date.parse(m.finished)<90000&&m.starts);
      if(!result){p.hidden=true;displayedMatch='';return}
      p.hidden=false;
      const key='result'+JSON.stringify(result);if(key===displayedMatch)return;
      displayedMatch=key;p.replaceChildren();
      add(p,'span','TRẬN #'+result.id+' · KẾT THÚC','status');
      const [label,cls]=status(result);const headline=add(p,'h1',label,'history-status '+cls);
      add(p,'div',result.problem?.name||'Arena','muted');
      if(result.state==='finished')add(p,'div',deltaLabel(result),'rating');
      return;
    }
    p.hidden=false;const key=JSON.stringify(d);
    if(key===displayedMatch)return;
    displayedMatch=key;p.replaceChildren();
    const top=add(p,'div','','match-top');add(top,'span','TRẬN #'+d.id+(d.season?' · RANKED S'+d.season:' · GIAO HỮU'),'status');add(top,'span',d.duration+' phút','muted small');
    const v=add(p,'div','','versus');
    const fighter=(u,enemy)=>{
      const c=add(v,'div','','fighter'+(enemy?' enemy':''));
      avatar(c,u);name(c,'div',u);add(c,'small',enemy?'Đối thủ':'Bạn');
      const verdict=d.latest?.[String(u.id)]?.status;
      if(verdict)add(c,'div',verdict,'substatus'+(verdict==='AC'?' ac':''));
    };
    fighter(d.challenger.id===s.me.id?d.challenger:d.opponent,false);
    const center=add(v,'div');add(center,'div','VS','vs');clock=add(center,'div','--:--','clock');fighter(opponent(d),true);
    const card=add(p,'div','','problem-card'),desc=add(card,'div');
    if(d.problem){
      add(desc,'div',d.problem.code,'small muted');add(desc,'h3',d.problem.name);
      // The existing FROJ problem page is used for submissions; same authenticated
      // origin on Arena. The filename/code is generated by Django reverse.
      if(!d.waiting&&d.problem.url.startsWith('/'))link(card,'Mở đề & nộp bài',d.problem.url);
      else add(card,'div','Đang đợi máy chấm','status');
    }else{
      add(desc,'h3','Chuẩn bị bắt đầu');add(desc,'div','Đề được mở đồng thời khi đồng hồ về 0.','small muted');
    }
    tick();
  }
  function tick(){
    if(state?.queue){const q=state.queue;$('queue-info').textContent='Đang tìm · '+fmtTime(Date.now()+offset-Date.parse(q.joined))+' · Elo ±'+q.tolerance;}
    if(!clock||!state)return;
    const d=state.matches.find(m=>m.state==='active');if(!d)return;
    const t=Date.now()+offset,start=Date.parse(d.starts),end=Date.parse(d.ends);
    clock.textContent=t<start?fmtTime(start-t):t<end?fmtTime(end-t):'00:00';
    if(t>=start&&!d.problem&&!inFlight&&Date.now()-lastPoll>700)refresh();
  }
  function render(s){
    showSeason(s);showQueue(s);showProfile(s);showInvites(s);showMatch(s);showHistory(s);showLeaderboard(s);
    const active=s.matches.some(m=>m.state==='active');$('send').disabled=busy||active||!s.enabled;
    if(!s.enabled)notice('Arena đang tạm tắt. Các trận cũ vẫn có thể kết thúc.');
  }
  async function refresh(force=false){
    if(inFlight||(!force&&document.hidden))return;
    inFlight=true;lastPoll=Date.now();
    try{
      const s=await api();offset=Date.parse(s.now)-Date.now();state=s;
      $('sync').textContent='Đồng bộ máy chấm';render(s);
    }catch(e){$('sync').textContent='Chưa kết nối';notice(e.message)}
    finally{inFlight=false}
  }
  async function queueTick(){
    if(!state?.queue||queueBusy||busy||document.hidden||inFlight||!state.enabled||!state.ranked_enabled)return;
    queueBusy=true;lastQueue=Date.now();
    try{await api({op:'queue_tick'});await refresh(true)}
    catch(e){notice(e.message);await refresh(true)}
    finally{queueBusy=false;if(state)showQueue(state)}
  }
  $('queue-form').onsubmit=e=>{e.preventDefault();action({op:'queue_join',duration:$('queue-duration').value})};
  $('queue-leave').onclick=()=>action({op:'queue_leave'});
  $('board-season').onchange=()=>{boardSeason=$('board-season').value;if(boardSeason==='all')showLeaderboard(state);else refresh(true)};
  $('challenge').onsubmit=e=>{e.preventDefault();action({op:'challenge',opponent:$('opponent').value.trim(),duration:$('duration').value})};
  setInterval(()=>{
    tick();if(document.hidden)return;
    if(state?.queue){if(Date.now()-lastQueue>=3000)queueTick();return;}
    const delay=state?.matches.some(m=>m.state==='active')?2000:state?.matches.length?3500:7000;
    if(Date.now()-lastPoll>=delay)refresh();
  },250);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh(true)});
  refresh(true);
})();
