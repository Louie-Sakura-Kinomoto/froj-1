/* FROJ_CHAT_V140 */
(() => {
  if (document.getElementById('fc-launch')) return;
  const root = document.createElement('div');
  document.getElementById("chat-app").append(root);
  root.id = 'fc-root';
  root.innerHTML = `
<style>
#fc-root{--bg:#fff;--ink:#192d41;--line:#dde5ef;--soft:#f2f6fb;--accent:#2857cd;position:relative;font:14px/1.45 system-ui;color:var(--ink);text-align:left}
body[data-theme=dark] #fc-root{--bg:#171c27;--ink:#e5eaf5;--line:#343d50;--soft:#242c3d;--accent:#93bbff}
@media(prefers-color-scheme:dark){body:not([data-theme=light]) #fc-root{--bg:#171c27;--ink:#e5eaf5;--line:#343d50;--soft:#242c3d;--accent:#93bbff}}
#fc-root *{box-sizing:border-box}
#fc-root [hidden]{display:none!important}
#fc-root button{cursor:pointer;border:0;padding:6px 9px;border-radius:9px;background:transparent;color:inherit;font:inherit;min-height:29px;box-shadow:none}
#fc-root button:hover,#fc-root button.selected{background:var(--soft);color:var(--accent)}
#fc-root button.primary{background:#2857cd;color:white;font-weight:600;padding:10px 15px}
#fc-root #fc-launch{border-radius:24px;box-shadow:0 4px 20px #16315a38}
#fc-panel{display:flex;flex-direction:column;background:var(--bg);border:1px solid var(--line);width:100%;height:calc(100dvh - 110px);min-height:360px;border-radius:18px;overflow:hidden;box-shadow:0 12px 56px #07193644}
#fc-panel .fc-bar{display:flex;align-items:center;gap:5px;padding:9px 12px;border-bottom:1px solid var(--line);flex-shrink:0}
#fc-panel strong{flex:1;font-size:16px}
#fc-tabs{overflow:auto;display:flex;flex-direction:column;gap:8px;padding:16px;border-right:1px solid var(--line);width:250px;flex-shrink:0}
#fc-tabs button{text-align:left;padding:12px;overflow-wrap:anywhere}
.fc-layout{display:flex;flex:1;min-height:0}.fc-conversation{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0}
#fc-root #fc-launch,#fc-close{display:none!important}
@media(max-width:600px){#fc-tabs{width:105px;padding:5px}#fc-tabs button{padding:6px}#fc-panel .fc-bar{flex-wrap:wrap}}
#fc-feed{flex:1;overflow:auto;padding:12px;overscroll-behavior:contain}
/* FROJ_AVATAR_V12 */
#fc-root .fc-avatar{
 width:36px;height:36px;
 border-radius:50%;object-fit:cover;
 vertical-align:middle;
 margin-right:8px;
 background:var(--soft);
}
#fc-tabs .fc-avatar{
 width:28px;height:28px;
}
/* FROJ_WS_V12 */
#fc-status{
 font-size:11px;
 opacity:.85;
 white-space:nowrap;
}
#fc-status[data-live="yes"]{color:#16a34a}
#fc-status[data-live="no"]{color:#d97706}
/* FROJ_CHAT_V130 */
#fc-root .fc-dot{display:inline-block;width:9px;height:9px;border-radius:50%;
 background:#9299a6;margin-right:5px;vertical-align:middle}
#fc-root .fc-dot.online{background:#20b66f;box-shadow:0 0 0 2px #20b66f33}
#fc-typing{padding:2px 12px;min-height:23px;font-size:12px;color:var(--accent)}
#fc-root .fc-count{display:inline-block;background:#2857cd;color:white;
 border-radius:12px;padding:1px 7px;font-size:11px;float:right}
#fc-feed article{padding:6px 0 10px;overflow-wrap:anywhere}
#fc-feed time{opacity:.72;font-size:11px;margin-left:8px}
#fc-feed .bubble{white-space:pre-wrap;background:var(--soft);padding:8px 12px;border-radius:3px 14px 14px 14px;width:fit-content;max-width:95%;margin:4px 0}
#fc-feed .own{text-align:right}
#fc-feed .own .bubble{margin-left:auto;background:#2857cd;color:white;border-radius:14px 3px 14px 14px;text-align:left}
#fc-feed button{font-size:12px;padding:2px 6px;min-height:23px}
#fc-feed .author{font-weight:700;font-size:14px;padding:0}
#fc-feed small,#fc-note{color:var(--accent)}
#fc-note{padding:0 12px;overflow-wrap:anywhere}
#fc-compose textarea{background:var(--soft);color:inherit;font:inherit;flex:1;resize:none;min-width:0;border:1px solid var(--line);border-radius:10px;padding:8px;margin:0}
#fc-compose{border-top:1px solid var(--line)}
#fc-reply{white-space:nowrap;text-overflow:ellipsis;overflow:hidden;text-align:left}
#fc-room-head{display:flex;gap:10px;align-items:center;padding:10px 16px;border-bottom:1px solid var(--line);min-height:44px}
#fc-room-head strong{font-size:14px}
#fc-root .fc-tab-title{font-size:11px;font-weight:600;opacity:.65;margin:12px 4px 0}
#fc-feed .fc-quote{padding:6px 10px;border-left:3px solid var(--accent);font-size:12px;color:var(--ink);opacity:.82;white-space:pre-wrap}
#fc-feed .fc-meta{display:inline-block;font-size:11px;opacity:.75;margin:0 6px}
#fc-feed .fc-mention{font-weight:bold;text-decoration:underline;text-underline-offset:2px}
#fc-root dialog{color:var(--ink);background:var(--bg);border:1px solid var(--line);border-radius:16px;width:min(460px,92vw);max-height:85vh;padding:20px;box-shadow:0 18px 60px #0005}
#fc-root dialog::backdrop{background:#0f172a88}
#fc-root dialog h2{margin:0 0 14px;font-size:18px}
#fc-root dialog label{display:block;font-size:12px;margin-top:12px}
#fc-root dialog input{width:100%;background:var(--soft);color:inherit;border:1px solid var(--line);padding:10px;border-radius:8px;font:inherit}
#fc-root dialog .fc-actions{display:flex;justify-content:flex-end;gap:6px;margin-top:14px;flex-wrap:wrap}
#fc-root .fc-member{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid var(--line);padding:6px 0}
#fc-root .fc-alert{display:block;width:100%;text-align:left;border-bottom:1px solid var(--line);padding:9px 5px;overflow-wrap:anywhere}
#fc-root .fc-alert small{display:block;opacity:.7}
#fc-root .fc-dialog-error{font-size:12px;color:#d97706;margin-top:6px}
#fc-root .fc-seen{color:var(--accent);font-size:11px}
#fc-root .fc-editing{font-weight:600;color:var(--accent)}
@media(max-width:600px){#fc-room-head{padding:6px 8px}#fc-root .fc-bar strong{font-size:14px}}

</style>
<button id="fc-launch" class="primary" hidden>Chat</button>
<section id="fc-panel" aria-label="FROJ Chat" hidden>
<div class="fc-bar"><strong>FROJ Chat</strong>
<span id="fc-status" data-live="no">Polling</span><button id="fc-dm">＋ Tin riêng</button><button id="fc-newgroup">＋ Nhóm</button><button id="fc-mentions" title="Thông báo nhắc tên">@</button><button id="fc-admin" hidden>Quản lý</button><button id="fc-close" aria-label="Đóng">✕</button></div>
<div class="fc-layout"><aside id="fc-tabs"></aside><main class="fc-conversation">
<div id="fc-room-head"><strong id="fc-room-name"># Chung</strong><button id="fc-groupinfo" hidden>Thành viên</button></div><div id="fc-feed"></div><div id="fc-typing" aria-live="polite"></div><div id="fc-note" role="status"></div>
<button id="fc-reply" hidden></button>
<form class="fc-bar" id="fc-compose"><textarea rows="2" maxlength="1000" placeholder="Viết tin nhắn…" aria-label="Nội dung"></textarea><button class="primary">Gửi</button></form>
</main></div></section><dialog id="fc-dialog"></dialog>`;
  const el = id => root.querySelector('#fc-'+id);
  const panel=el('panel'), launch=el('launch'), feed=el('feed'), input=root.querySelector('textarea');
  let state, peer='', group=0, before=0, reply=0, editId=0, epoch=0, signature='', seen=0, sending=false;
  const target=()=>({peer,group});
  function note(s){el('note').textContent=s}
  function add(parent,tag,str,cls=''){
    const x=document.createElement(tag);x.className=cls;x.textContent=str;parent.append(x);return x;
  }
  function btn(parent,label,fn,cls=''){
    const b=add(parent,'button',label,cls);b.type='button';b.onclick=fn;return b;
  }
  async function api(data,write=false){
    const q=new URLSearchParams(data);
    const r=await fetch('/froj-chat/api/'+(write?'':'?'+q),write?{method:'POST',body:q,headers:{'X-CSRFToken':state.token}}:{cache:'no-store'});
    if(r.status===403 || r.status===401){
      if(!write){feed.replaceChildren();input.value='';epoch++;
        canPulse=false;activeIds.clear();paintPresence();el('typing').textContent='';
        document.title=baseTitle;
      }
    }
    if(!r.headers.get('content-type')?.includes('application/json')) throw Error('Hãy tải lại trang.');
    const json=await r.json();if(!r.ok)throw Error(json.error);return json;
  }
  let socket=null;
  let reconnectTimer=null;
  let refreshTimer=null;
  let live=false;
  let retry=1000;

  function connectionStatus(value){
    live=value;
    el('status').dataset.live=value?'yes':'no';
    el('status').textContent=value?'● Realtime':'● Polling';
  }

  function scheduleRefresh(){
    if(document.hidden || refreshTimer)return;
    refreshTimer=setTimeout(()=>{
      refreshTimer=null;
      refresh(true).catch(e=>note(e.message));
    },250);
  }

  function connectWS(){
    if(!state?.enabled || !state.ws_url || !state.ws_channel)return;
    if(socket && socket.readyState<2)return;

    clearTimeout(reconnectTimer);

    try{
      const ws=new WebSocket(state.ws_url);
      socket=ws;

      ws.onopen=()=>{
        if(socket!==ws)return;

        ws.send(JSON.stringify({
          command:'start-msg',
          start:Date.now()-10000
        }));

        ws.send(JSON.stringify({
          command:'set-filter',
          filter:['froj-chat-global',state.ws_channel]
        }));

        retry=1000;
        connectionStatus(true);
        scheduleRefresh();
      };

      ws.onmessage=e=>{
        if(socket!==ws)return;
        try{
          const data=JSON.parse(e.data);
          if(data.status==='error'){
            ws.close();
            return;
          }

          if(data.channel==='froj-chat-global' ||
             data.channel===state.ws_channel){
            scheduleRefresh();
          }
        }catch(_){}
      };

      ws.onerror=()=>ws.close();

      ws.onclose=()=>{
        if(socket!==ws)return;
        socket=null;
        connectionStatus(false);
        reconnectTimer=setTimeout(connectWS,retry);
        retry=Math.min(retry*2,30000);
      };
    }catch(_){
      connectionStatus(false);
      reconnectTimer=setTimeout(connectWS,retry);
      retry=Math.min(retry*2,30000);
    }
  }

  document.addEventListener('visibilitychange',()=>{
    if(!document.hidden){
      connectWS();
      scheduleRefresh();
    }
  });

  window.addEventListener('pagehide',()=>{
    clearTimeout(reconnectTimer);
    clearTimeout(refreshTimer);
    const ws=socket;
    socket=null;
    if(ws)ws.close();
  });

  const baseTitle=document.title;
  let activeIds=new Set(), typedAt=0, pulseAt=0, pulsing=false, canPulse=false;
  function paintPresence(){
    root.querySelectorAll('[data-fc-uid]').forEach(dot=>{
      const on=activeIds.has(Number(dot.dataset.fcUid));
      dot.classList.toggle('online',on);
      dot.title=on?'Đang hoạt động trong chat':'Không hoạt động trong chat';
    });
  }
  function presenceDot(parent,uid){
    if(!uid)return;
    const d=add(parent,'span','','fc-dot');
    d.dataset.fcUid=uid;
    d.classList.toggle('online',activeIds.has(Number(uid)));
    d.title=d.classList.contains('online')?'Đang hoạt động trong chat':'Không hoạt động trong chat';
  }
  async function pulse(force=false){
    if(!state?.enabled || !canPulse || document.hidden || pulsing)return;
    const now=Date.now();
    if(now-pulseAt < (force?1200:2500))return;
    pulseAt=now;pulsing=true;
    const rev=epoch;
    const ids=[...new Set([...root.querySelectorAll('[data-fc-uid]')].map(d=>d.dataset.fcUid))].slice(0,150);
    try{
      const s=await api({op:'presence',...target(),ids:ids.join(','),
        typing:!sending && !editId && input.value.trim() && Date.now()-typedAt<6000?'1':'0'},true);
      if(rev!==epoch||!canPulse)return;
      activeIds=new Set(s.online||[]);
      paintPresence();
      /* FROJ_TYPING_FIX */
      const names=peer?(s.typing?[peer]:[]):(s.typing_names||[]);
      el('typing').textContent=names.length?names.join(', ')+' đang nhập tin nhắn…':'';
    }catch(_){
      if(rev===epoch){activeIds.clear();paintPresence();el('typing').textContent=''}
    }finally{pulsing=false}
  }
  input.addEventListener('input',()=>{typedAt=Date.now();pulse(true)});
  setInterval(()=>pulse(),1000);
  document.addEventListener('visibilitychange',()=>{
    if(!document.hidden){pulseAt=0;pulse(true)}
    else el('typing').textContent='';
  });

  async function summary(rev,requestSeq){
    const s=await api({op:'summary'});
    if(rev!==epoch||requestSeq!==seq)return;
    if(state && state.me!==s.me){root.remove();clearInterval(timer);return}
    state=s;launch.hidden=!panel.hidden;
    canPulse=!!s.enabled;
    const n=s.unread_total||0;
    document.title=n?'('+(n>99?'99+':n)+') '+baseTitle:baseTitle;
    if(s.enabled){
      connectWS();
    }else{
      clearTimeout(reconnectTimer);
      const ws=socket;
      socket=null;
      if(ws)ws.close();
      connectionStatus(false);
    }
    launch.textContent='Chat'+(s.lobby||s.peers.some(p=>p.unread)?' ●':'');
    el('admin').hidden=!s.admin;
    const tabs=el('tabs'),left=tabs.scrollLeft;tabs.replaceChildren();
    function tab(name,unread){const b=btn(tabs,(name||'# Chung'),()=>select(name),!group&&peer===name?'selected':'');
      const p=s.peers.find(x=>x.name===name);
      if(p){avatar(b,p.avatar,name);nameBadge(b,p.badge);presenceDot(b,p.uid)}
      if(unread)add(b,'span',unread>99?'99+':String(unread),'fc-count');
    }
    tab('',s.lobby_count||0);
    add(tabs,'div','TIN NHẮN RIÊNG','fc-tab-title');
    if(peer)tab(peer,s.peers.find(p=>p.name===peer)?.unread||0);
    s.peers.filter(p=>p.name!==peer).forEach(p=>tab(p.name,p.unread));
    add(tabs,'div','NHÓM','fc-tab-title');
    for(const g of s.groups||[]){
      const b=btn(tabs,'# '+g.name,()=>select('',0,g.id),group===g.id?'selected':'');
      if(g.unread)add(b,'span',g.unread>99?'99+':String(g.unread),'fc-count');
    }
    if(group && !(s.groups||[]).some(g=>g.id===group)){
      // Membership can be revoked remotely.
      select('');
      return;
    }
    el('room-name').textContent=group?(s.groups||[]).find(g=>g.id===group)?.name||'Nhóm':peer||'# Chung';
    el('groupinfo').hidden=!group;
    el('newgroup').hidden=!s.enabled;
    el('mentions').hidden=!s.enabled;
    el('mentions').textContent=s.mention_count?'@ '+s.mention_count:'@';

    tabs.scrollLeft=left;
    if(!s.enabled)note('Chat đang tắt. Bấm Quản lý để bật.');
  }
  function cancel(){if(editId)input.value='';reply=0;editId=0;el('reply').hidden=true;el('compose').querySelector('button').textContent='Gửi'}
  function select(name,older=0,gid=0){
    if(name!==peer||gid!==group){input.value='';cancel();typedAt=0;el('typing').textContent='';pulseAt=0}
    peer=name;group=gid;before=older;epoch++;signature='';seen=0;feed.replaceChildren();note('');
    refresh(true).catch(e=>note(e.message));
  }
  async function act(data){
    const rev=epoch;
    try{await api({...data,...target()},true);if(rev===epoch){note('');await refresh()}}
    catch(e){note(e.message)}
  }
  function nameBadge(parent,badge){
    if(!badge?.mini)return;
    const img=document.createElement('img');img.src=badge.mini;img.alt=badge.name;img.title=badge.name;
    img.style.cssText='width:1.15em;height:1.15em;object-fit:contain;vertical-align:-.18em;margin-left:.28em';
    parent.append(img);
  }
  function avatar(parent,url,name){
    if(!url)return;
    const img=document.createElement('img');
    img.className='fc-avatar';
    img.src=url;
    img.alt=name;
    img.loading='lazy';
    img.referrerPolicy='no-referrer';
    parent.prepend(img);
  }
  function draw(m){
    const row=add(feed,'article','',m.uid===state.me?'own':'');
    const tag=add(row,'span','',m.rank||'');
    const who=add(tag,'a',m.name,'author');who.href='/user/'+encodeURIComponent(m.name);
    avatar(who,m.avatar,m.name);nameBadge(who,m.badge);presenceDot(who,m.uid);
    add(row,'time',new Date(m.time).toLocaleString('vi-VN',{dateStyle:'short',timeStyle:'short'}));
    if(m.hidden){add(row,'div','Tin nhắn đã ẩn','bubble');return}
    if(m.reply){
      const quote=add(row,'div','↳ '+(m.reply_name?m.reply_name+': ':'')+m.reply,'fc-quote');
      if(m.reply_id)quote.title='Tin nhắn #'+m.reply_id;
    }
    const bubble=add(row,'div','','bubble');
    // No innerHTML for user-generated content.
    for(const part of m.body.split(/(@[\p{L}\p{N}_.+-]+)/u)){
      if(part.startsWith('@'))add(bubble,'span',part,'fc-mention');
      else bubble.append(document.createTextNode(part));
    }
    if(m.edited)add(row,'span','đã chỉnh sửa','fc-meta');
    if(m.uid===state.me&&m.receipt_total){
      add(row,'span',m.receipt?(group?'✓✓ Đã xem '+m.receipt+'/'+m.receipt_total:'✓✓ Đã xem'):'✓ Đã gửi','fc-seen');
    }
    for(const [emoji,n] of Object.entries(m.votes))btn(row,emoji+' '+n,()=>act({op:'react',id:m.id,emoji}),m.mine===emoji?'selected':'');
    const picker=add(row,'div','');picker.hidden=true;
    btn(row,'☺',()=>picker.hidden=!picker.hidden);
    for(const emoji of state.emojis)btn(picker,emoji,()=>{picker.hidden=true;act({op:'react',id:m.id,emoji})});
    btn(row,'Trả lời',()=>{cancel();reply=m.id;el('reply').hidden=false;el('reply').textContent='✕  '+m.name+' · '+m.body.slice(0,45);input.focus()});
    if(m.uid===state.me)btn(row,'Sửa',()=>{
      cancel();editId=m.id;input.value=m.body;el('reply').hidden=false;
      el('reply').textContent='✕  Đang chỉnh sửa tin nhắn';
      el('compose').querySelector('button').textContent='Lưu';input.focus();
    });
    if(!peer && m.uid!==state.me)btn(row,'Nhắn riêng',()=>select(m.name));
    if(state.admin&&!peer&&!group)btn(row,'⋯',()=>{
      const op=prompt(m.name+' · ID '+m.uid+'\n1 Ẩn tin · 2 Cấm gửi 30 phút · 3 Khóa chat · 4 Mở khóa');
      const cmd=({1:'hide',2:'mute',3:'ban',4:'allow'})[op];
      if(cmd&&confirm(cmd+' · '+m.name+'?'))act({op:cmd,id:cmd==='hide'?m.id:m.uid});
    });
  }
  let seq=0;
  async function refresh(withSummary=false){
    const rev=epoch, n=++seq;
    if(withSummary)await summary(rev,n);
    if(panel.hidden||!state.enabled||rev!==epoch||n!==seq)return;
    const result=await api({op:'list',...target(),before});
    if(rev!==epoch||panel.hidden||n!==seq)return;
    const rows=result.messages,key=JSON.stringify(result);
    const bottom=feed.scrollHeight-feed.scrollTop-feed.clientHeight<45;
    if(key!==signature){
      const pos=feed.scrollTop;feed.replaceChildren();
      if(result.more)btn(feed,'↑ Tin cũ hơn',()=>select(peer,rows[0].id,group));
      if(!rows.length)add(feed,'small','Chưa có tin nhắn. Gửi lời chào đầu tiên nhé!');
      rows.forEach(draw);
      if(before)btn(feed,'↓ Về tin mới nhất',()=>select(peer,0,group));
      feed.scrollTop=bottom||!signature?feed.scrollHeight:pos;signature=key;
    }
    pulse();
    const id=rows.at(-1)?.id;
    if(id&&!before&&document.hasFocus()&&seen!==id&&feed.scrollHeight-feed.scrollTop-feed.clientHeight<45){
      await api({op:'seen',...target(),id},true);if(rev===epoch){seen=id;scheduleRefresh()}
    }
  }
  const dialog=el('dialog');
  function openDialog(title){
    dialog.replaceChildren();
    add(dialog,'h2',title);
    const content=add(dialog,'div','');
    const err=add(dialog,'div','','fc-dialog-error');
    err.setAttribute('role','alert');
    const buttons=add(dialog,'div','','fc-actions');
    btn(buttons,'Đóng',()=>dialog.close());
    if(!dialog.open)dialog.showModal();
    return {content,err,buttons};
  }
  function field(parent,label,value,placeholder,maxLength){
    const l=add(parent,'label',label);
    const i=document.createElement('input');
    i.value=value||'';i.placeholder=placeholder||'';i.maxLength=maxLength;
    l.append(i);return i;
  }
  async function dialogAction(button,err,op,params,done){
    button.disabled=true;err.textContent='';
    try{const r=await api({op,...params},true);done(r);}
    catch(e){err.textContent=e.message;}
    finally{button.disabled=false;}
  }
  el('newgroup').onclick=()=>{
    const {content,err,buttons}=openDialog('Tạo nhóm riêng');
    const name=field(content,'Tên nhóm','','VD: Luyện thuật toán',70);
    const members=field(content,'Username thành viên (cách nhau bằng dấu phẩy)','','louie, tester',5000);
    const create=btn(buttons,'Tạo nhóm',()=>dialogAction(create,err,'group_create',
      {name:name.value,members:members.value},r=>{dialog.close();select('',0,r.group)}),'primary');
  };
  async function groupInfo(){
    const gid=group;
    try{
      const g=await api({op:'group_info',group:gid});
      if(gid!==group)return;
      const {content,err,buttons}=openDialog(g.name);
      const owner=state.me===g.owner;
      add(content,'small',g.members.length+' thành viên');
      for(const m of g.members){
        const row=add(content,'div','','fc-member');
        add(row,'span',m.name+(m.id===g.owner?' · Chủ nhóm':''));
        if(owner&&m.id!==state.me){
          const b=btn(row,'Xóa',()=>{if(confirm('Xóa '+m.name+' khỏi nhóm?'))
            dialogAction(b,err,'group_remove',{group:gid,id:m.id},()=>{groupInfo();scheduleRefresh()})});
        }
      }
      if(owner){
        const name=field(content,'Đổi tên nhóm',g.name,'',70);
        const rename=btn(content,'Lưu tên',()=>dialogAction(rename,err,'group_rename',
          {group:gid,name:name.value},()=>{groupInfo();scheduleRefresh()}));
        const members=field(content,'Thêm thành viên','','username1, username2',5000);
        const invite=btn(content,'Thêm',()=>dialogAction(invite,err,'group_add',
          {group:gid,members:members.value},()=>{groupInfo();scheduleRefresh()}));
      }
      const leave=btn(buttons,'Rời nhóm',()=>{if(confirm('Rời nhóm này?'))
        dialogAction(leave,err,'group_leave',{group:gid},()=>{dialog.close();select('')})});
    }catch(e){note(e.message)}
  }
  el('groupinfo').onclick=groupInfo;
  el('mentions').onclick=()=>{
    const {content}=openDialog('Nhắc tên chưa đọc');
    const list=state.mentions||[];
    if(!list.length)add(content,'small','Không có thông báo mới.');
    for(const m of list){
      const b=btn(content,m.name+': '+m.body,()=>{
        dialog.close();select(m.peer||'',0,m.group||0);
      },'fc-alert');
      add(b,'small',m.title);
    }
  };
  el('reply').onclick=cancel;
  el('dm').onclick=()=>{const name=prompt('Username trên FROJ')?.trim();if(name)select(name)};
  el('admin').onclick=()=>{
    const v=prompt('Nhập on / off để bật hoặc tắt chat toàn site, hoặc nhập ID tài khoản cần mở khóa.');
    if(v==='on'||v==='off')act({op:'switch',value:v}).then(()=>location.reload());
    else if(v&&/^\d+$/.test(v))act({op:'allow',id:v});
  };
  launch.onclick=()=>{launch.hidden=true;panel.hidden=false;select(peer)};
  el('close').onclick=()=>{panel.hidden=true;launch.hidden=false;epoch++;feed.replaceChildren()};
  el('compose').onsubmit=async e=>{
    e.preventDefault();if(sending||!input.value.trim())return;
    const rev=epoch,body=input.value;sending=true;
    try{
      await api({op:editId?'edit':'send',...target(),body,id:editId||reply},true);
      if(rev===epoch){if(input.value===body)input.value='';cancel();select(peer,0,group)}
    }catch(err){note(err.message)}finally{sending=false}
  };
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();el('compose').requestSubmit()}};
  let lastPoll=0;
  const timer=setInterval(()=>{
    if(document.hidden)return;

    const now=Date.now();
    const interval=live?30000:4000;

    if(now-lastPoll<interval)return;
    lastPoll=now;

    refresh(true).catch(e=>note(e.message));
  },1000);
  panel.hidden=false; select('');
})();
