/* Marked 17.0.5 + KaTeX 0.18.7, locally vendored. Raw HTML is displayed as text. */
(() => {
  const escape=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const math=(text,display)=>`<span class="idos-math" data-display="${display}" data-math="${escape(encodeURIComponent(text))}"></span>`;
  const parser=new marked.Marked({gfm:true,breaks:true,renderer:{html:token=>escape(token.text),image:token=>escape(token.text||'图片')}});
  parser.use({extensions:[
    {name:'chatMathBlock',level:'block',start:src=>src.search(/\\\[|\$\$/),tokenizer(src){const m=src.match(/^\\\[([\s\S]*?)\\\](?:\n|$)/)||src.match(/^\$\$([\s\S]*?)\$\$(?:\n|$)/);if(m)return{type:'chatMathBlock',raw:m[0],text:m[1]};},renderer:t=>math(t.text,true)},
    {name:'chatMathInline',level:'inline',start:src=>src.indexOf('\\('),tokenizer(src){const m=src.match(/^\\\(([\s\S]*?)\\\)/);if(m)return{type:'chatMathInline',raw:m[0],text:m[1]};},renderer:t=>math(t.text,false)}
  ]});
  const allowed=new Set('P BR STRONG EM DEL CODE PRE BLOCKQUOTE UL OL LI H1 H2 H3 H4 H5 H6 HR TABLE THEAD TBODY TR TH TD A SPAN'.split(' '));
  window.renderChatMarkdown=(root,text)=>{
    const parsed=new DOMParser().parseFromString(parser.parse(String(text??'')), 'text/html');
    function clean(source){
      if(source.nodeType===3)return document.createTextNode(source.textContent);
      if(source.nodeType!==1)return document.createTextNode('');
      if(!allowed.has(source.tagName))return document.createTextNode(source.textContent);
      const out=document.createElement(source.tagName.toLowerCase());
      if(source.tagName==='A'){
        const href=source.getAttribute('href')||'';
        if(/^https?:\/\//i.test(href)){out.href=href;out.target='_blank';out.rel='noopener noreferrer';}
      }
      if(['TH','TD'].includes(source.tagName)&&['left','right','center'].includes(source.style.textAlign))out.style.textAlign=source.style.textAlign;
      if(source.tagName==='SPAN'&&source.className==='idos-math'){
        const rawMath=decodeURIComponent(source.getAttribute('data-math')||'');
        try{if(typeof katex==='undefined')throw new Error('katex unavailable');katex.render(rawMath,out,{displayMode:source.getAttribute('data-display')==='true',throwOnError:false,trust:false,maxExpand:1000,maxSize:20,strict:'ignore'});}catch(_){out.textContent=rawMath?'公式：'+rawMath:'公式';}
      }else for(const child of source.childNodes)out.append(clean(child));
      return out;
    }
    const fragment=document.createDocumentFragment();for(const child of parsed.body.childNodes)fragment.append(clean(child));root.replaceChildren(fragment);
  };
})();
