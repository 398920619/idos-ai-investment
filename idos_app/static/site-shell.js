/* Shared navigation and safe update notices. Never discard an active analysis. */
(()=>{'use strict';
 const build=document.querySelector('meta[name="idos-build"]')?.content;
 const links=[['发现与估值','/'],['公司分析','/analysis'],['经济预测','/economy'],['全球政策','/policy'],['问题与建议','/studio#upgrades']];
 const nav=document.querySelector('[data-idos-nav]')||document.querySelector('header nav');
 if(nav){const extras=[...nav.querySelectorAll('a')].filter(a=>['#radar','#valuation','javascript:showPayment()'].includes(a.getAttribute('href')));nav.replaceChildren();nav.style.flexWrap='wrap';for(const [label,url] of links){const a=document.createElement('a');a.textContent=label;a.href=url;if(location.pathname===url)a.setAttribute('aria-current','page');nav.append(a);}nav.append(...extras);}
 let shown=false,revision=null;
 async function check(){try{const r=await fetch('/api/app-version',{cache:'no-store'});if(!r.ok)return;const current=await r.json();const changed=(build&&current.build!==build)||(revision&&current.revision!==revision);revision=current.revision;if(changed&&!shown){shown=true;const note=document.createElement('aside');note.setAttribute('role','status');note.style.cssText='position:fixed;bottom:20px;left:20px;right:20px;z-index:9000;background:#fff;padding:18px;border:1px solid #b7c7ec;border-radius:14px;box-shadow:0 5px 25px #24344b22;color:#24344b';const text=document.createElement('p');text.textContent='IDOS 有新版本。当前研究仍保留在本页；完成或导出后，可以打开新版。';const a=document.createElement('a');a.href=location.pathname+location.search+location.hash;a.target='_blank';a.rel='noopener';a.textContent='在新页面打开新版';note.append(text,a);document.body.append(note);}}catch{}}
 check();setInterval(check,120000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)check();});
})();
