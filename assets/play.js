(function(){
  /* theme switch: the head script already set data-theme before first paint; this syncs the buttons and handles clicks */
  var root=document.documentElement,KEY='play-theme',T=['light','dark','noir'],
      C={light:'#fbfcfe',dark:'#0c1118',noir:'#0a0810'},
      dq=window.matchMedia&&matchMedia('(prefers-color-scheme:dark)'),
      rm=window.matchMedia&&matchMedia('(prefers-reduced-motion:reduce)'),
      btns=document.querySelectorAll('.themesw [data-theme-set]');
  function saved(){try{var v=localStorage.getItem(KEY);return T.indexOf(v)>=0?v:''}catch(e){return ''}}
  function paint(t){
    root.setAttribute('data-theme',t);
    var m=document.querySelectorAll('meta[name=theme-color]');for(var i=0;i<m.length;i++)m[i].content=C[t];
    for(var j=0;j<btns.length;j++)btns[j].setAttribute('aria-pressed',String(btns[j].getAttribute('data-theme-set')===t));
  }
  function system(){return dq&&dq.matches?'dark':'light'}
  paint(root.getAttribute('data-theme')||saved()||system());
  for(var k=0;k<btns.length;k++)btns[k].addEventListener('click',function(){
    var t=this.getAttribute('data-theme-set');
    if(!(rm&&rm.matches)){root.classList.add('theme-anim');setTimeout(function(){root.classList.remove('theme-anim')},250)}
    paint(t);try{localStorage.setItem(KEY,t)}catch(e){}
  });
  if(dq&&dq.addEventListener)dq.addEventListener('change',function(){if(!saved())paint(system())});
})();

(function(){
  var filters=document.querySelector('[data-filters]'),list=document.getElementById('game-list');
  if(!filters||!list)return;
  var buttons=filters.querySelectorAll('button[data-filter]'),cards=list.querySelectorAll('.game[data-category]'),
      result=document.querySelector('[data-filter-results]');
  function update(category){
    var shown=0;
    for(var i=0;i<cards.length;i++){
      var show=category==='all'||cards[i].getAttribute('data-category')===category;
      cards[i].hidden=!show;if(show)shown++;
    }
    for(var j=0;j<buttons.length;j++)buttons[j].setAttribute('aria-pressed',String(buttons[j].getAttribute('data-filter')===category));
    if(result)result.textContent=result.getAttribute('data-template').replace('{n}',String(shown));
  }
  for(var k=0;k<buttons.length;k++)buttons[k].addEventListener('click',function(){update(this.getAttribute('data-filter'))});
  /* one filter is chosen at a time: arrow keys only move focus between the chips, they do not change the filter;
     Enter/Space on the focused chip (native button) applies it, and the chips are also reachable with Tab */
  filters.addEventListener('keydown',function(e){
    var keys=['ArrowLeft','ArrowRight','Home','End'];if(keys.indexOf(e.key)<0)return;
    var current=-1;for(var i=0;i<buttons.length;i++)if(buttons[i]===e.target)current=i;
    if(current<0)return;
    e.preventDefault();
    var next=e.key==='Home'?0:e.key==='End'?buttons.length-1:(current+(e.key==='ArrowRight'?1:-1)+buttons.length)%buttons.length;
    buttons[next].focus();
  });
  document.addEventListener('click',function(e){
    var a=e.target.closest&&e.target.closest('a[href^="#"]');if(!a)return;
    var target=document.getElementById(a.getAttribute('href').slice(1));
    if(target&&list.contains(target)&&target.hidden)update('all');
  });
  update('all');filters.hidden=false;if(result)result.hidden=false;
})();
