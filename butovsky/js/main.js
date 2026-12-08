(function(){
  var root=document.documentElement,$=function(s){return document.querySelector(s)};
  var meta=$('meta[name=theme-color]');
  function sync(){meta.content=root.dataset.theme==='dark'?'#0b1020':'#f3f5fc'}
  sync();
  $('#themeBtn').addEventListener('click',function(){
    var t=root.dataset.theme==='dark'?'light':'dark';
    root.dataset.theme=t;sync();
    try{localStorage.setItem('theme',t)}catch(e){}
  });

  var burger=$('#burger'),menu=$('#menu');
  function closeMenu(){menu.classList.remove('open');burger.setAttribute('aria-expanded','false')}
  burger.addEventListener('click',function(){
    var o=menu.classList.toggle('open');burger.setAttribute('aria-expanded',o)
  });
  menu.addEventListener('click',function(e){if(e.target.tagName==='A')closeMenu()});

  var flag=$('#routeFlag'),name=$('#routeName');
  document.querySelectorAll('.chip').forEach(function(c){
    c.addEventListener('click',function(){
      document.querySelectorAll('.chip').forEach(function(x){x.classList.remove('on');x.setAttribute('aria-selected','false')});
      c.classList.add('on');c.setAttribute('aria-selected','true');
      flag.classList.add('swap');
      setTimeout(function(){flag.textContent=c.dataset.flag;name.textContent=c.dataset.name;flag.classList.remove('swap')},160);
    });
  });

  var toast=$('#toast'),tm;
  document.querySelectorAll('[data-plan]').forEach(function(b){
    b.addEventListener('click',function(e){
      e.preventDefault();
      toast.textContent='Тариф «'+b.dataset.plan+'»: подключите оплату в js/main.js';
      toast.classList.add('show');clearTimeout(tm);tm=setTimeout(function(){toast.classList.remove('show')},3200);
    });
  });
  $('#year').textContent=new Date().getFullYear();
})();
