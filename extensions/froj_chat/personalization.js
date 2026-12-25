(async()=>{try{const r=await fetch('/personalization/state/',{cache:'no-store',credentials:'same-origin'});if(!r.ok)return;const d=await r.json();if(!d.authenticated)return;const a=document.createElement('a');a.href='/personalization/';a.textContent='🎨';a.title='Personalization';a.setAttribute('aria-label','Personalization');a.style.cssText='position:fixed;right:12px;bottom:12px;z-index:1000;background:#24364a;color:white;padding:10px;border-radius:50%;text-decoration:none';document.body.append(a);if(!d.image)return;
document.documentElement.classList.add('froj-glass');

const glass = document.createElement('style');
glass.id = 'froj-glass-v11';
glass.textContent = `
html.froj-glass {
    --glass: rgba(255,255,255,.48);
    --glass-alt: rgba(255,255,255,.30);
    --glass-head: rgba(255,255,255,.65);
}

html.froj-glass:has(body[data-theme="dark"]),
html.froj-glass:has(body.dark),
html.froj-glass:has(body .brand-mark),
html.froj-glass:has(body .arena-match) {
    --glass: rgba(15,20,30,.48);
    --glass-alt: rgba(15,20,30,.30);
    --glass-head: rgba(15,20,30,.65);
}

html.froj-glass body,
html.froj-glass #page-container,
html.froj-glass #content,
html.froj-glass #content-body,
html.froj-glass main,
html.froj-glass #chat-app {
    background: transparent !important;
}

html.froj-glass :is(
    .panel, .card, .badge-card,
    .content-description, .problem-description,
    .sidebox, .sidebox-content,
    .table, table, .comment,
    .daily-card, .queue-panel,
    .arena-match, .problem-card,
    .metric, .tabs
) {
    background: var(--glass) !important;
}

html.froj-glass :is(
    header, nav, #navigation,
    .nav, .sidebox h3,
    thead, th
) {
    background: var(--glass-head) !important;
    backdrop-filter: blur(8px);
}

html.froj-glass table :is(tbody,tr,td) {
    background: transparent !important;
}

html.froj-glass tbody tr:nth-child(even) {
    background: var(--glass-alt) !important;
}

html.froj-glass tbody tr:hover {
    background: var(--glass-head) !important;
}
`;
document.head.append(glass);
const layer=document.createElement('div');layer.style.cssText='position:fixed;inset:-24px;pointer-events:none;z-index:-1;background-position:center;background-size:cover';document.body.style.setProperty('isolation','isolate');document.body.style.setProperty('background','transparent','important');layer.style.backgroundImage=`linear-gradient(rgba(0,0,0,${d.dark/100}),rgba(0,0,0,${d.dark/100})),url(/personalization/image/)`;layer.style.filter=`blur(${d.blur}px)`;document.body.prepend(layer);}catch(e){console.warn('FROJ personalization unavailable');}})();
