'use strict';
// Aggregate historical results transcribed from the published research report.
const fees=[{fee:.15,ret:10.52,dd:1.70,trades:65},{fee:.30,ret:6.01,dd:3.39,trades:61},{fee:.60,ret:1.02,dd:6.69,trades:57}];
const periods=[['15.01–01.07.25',8.89,1.54],['01.07.25–01.01.26',3.28,1.05],['01.01–01.06.26',.70,.32],['01.06–01.09.26',3.70,1.70],['01.09–29.11.26',6.15,1.18]];
const strategies=[['hlhb',1.04,-.11,7,10],['mabStra',3.07,-12.64,45,37],['MultiMa',6.78,-6.40,26,17],['Bandtastic',-8.34,-17.33,451,422],['SwingHighToSky',.70,-7.93,36,79],['Strategy001',-1.87,-12.04,103,94],['Strategy002',.69,-3.15,16,25],['Strategy003',.46,-1.16,39,42],['Strategy004',.04,-7.12,68,64],['Strategy005',-2.58,-9.61,52,47]];
const gates=[['Автоматические тесты','27 тестов при первой публикации','Пройдено','pass'],['Стресс-тест комиссий','Три исторических сценария','Измерено',''],['Lookahead-analysis','1 вход, 3 выхода из 7 проверенных сигналов','Блокировка','blocked'],['Forward-validation','Независимая выборка не подтверждена','Не завершено',''],['Допуск к торговле','Нет подтверждения надёжности','Закрыт','blocked']];
const fmt=n=>n.toLocaleString('ru-RU',{minimumFractionDigits:2,maximumFractionDigits:2});
const signed=n=>(n>0?'+':n<0?'−':'')+fmt(Math.abs(n))+'%';
const $=id=>document.getElementById(id);
function el(tag,cls,value){const x=document.createElement(tag);if(cls)x.className=cls;if(value!==undefined)x.textContent=value;return x;}
function chartRow(label,ret,dd,max,active=false,period=false){
  const row=el('div','chartrow'+(active?' active':'')+(period?' periodrow':''));
  row.append(el('div','rowlabel',label));
  const bars=el('div','bars');
  for(const [n,cls,title] of [[ret,'bar','Результат'],[dd,'bar risk','Просадка']]){
    const track=el('div','track');const bar=el('div',cls);bar.style.width=Math.max(0,Math.min(100,n/max*100))+'%';track.title=title+': '+fmt(n)+'%';track.append(bar);bars.append(track);
  }
  row.append(bars);const num=el('div','numbers',signed(ret));num.append(el('span','',fmt(dd)+'%'));row.append(num);return row;
}
function renderFees(){
 const i=Number($('fee').value);const r=fees[i]||fees[0];
 $('ret').textContent=signed(r.ret);$('dd').textContent=fmt(r.dd)+'%';$('trades').textContent=r.trades;$('ratio').textContent=fmt(r.ret/r.dd)+'×';
 $('fee-chart').replaceChildren(...fees.map((v,j)=>chartRow(fmt(v.fee)+'%',v.ret,v.dd,11,j===i)));
}
function renderStrategies(){
 let rows=strategies.filter(r=>!$('negative').checked||(r[1]<0&&r[2]<0));
 const s=$('sort').value;
 if(s==='recent')rows.sort((a,b)=>b[2]-a[2]);else if(s==='worst')rows.sort((a,b)=>Math.min(b[1],b[2])-Math.min(a[1],a[2]));else rows.sort((a,b)=>a[0].localeCompare(b[0]));
 $('strategy-table').replaceChildren(...rows.map(r=>{const tr=el('tr');tr.append(el('td','',r[0]),el('td',r[1]>=0?'positive':'negative',signed(r[1])),el('td',r[2]>=0?'positive':'negative',signed(r[2])),el('td','',r[3]+' / '+r[4]));return tr;}));
 $('table-count').textContent='Показано '+rows.length+' из '+strategies.length+' стратегий.';
}
const titles={overview:['Результаты исследования','NFI X8 Risk8 · Bybit spot · 40 пар'],compare:['Сравнение стратегий','Каталог Freqtrade · исторические тесты'],validation:['Валидация и риски','Исследовательские критерии · без допуска к live']};
function tab(name){if(!Object.hasOwn(titles,name))name='overview';
 document.querySelectorAll('.view').forEach(v=>v.hidden=v.id!==name);
 document.querySelectorAll('[data-tab]').forEach(b=>{const on=b.dataset.tab===name;b.classList.toggle('selected',on);if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
 $('page-title').textContent=titles[name][0];$('page-subtitle').textContent=titles[name][1];
}
function start(){renderFees();renderStrategies();$('period-chart').replaceChildren(...periods.map(r=>chartRow(r[0],r[1],r[2],10,false,true)));
 $('gates').replaceChildren(...gates.map(g=>{const d=el('div','gate');const l=el('div','',g[0]);l.append(el('small','',g[1]));d.append(l,el('span','state '+g[3],g[2]));return d;}));
 $('fee').addEventListener('change',renderFees);$('sort').addEventListener('change',renderStrategies);$('negative').addEventListener('change',renderStrategies);
 document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>{location.hash=b.dataset.tab;tab(b.dataset.tab);}));
 window.addEventListener('hashchange',()=>tab(location.hash.slice(1)));tab(location.hash.slice(1));
}
if(typeof document!=='undefined')start();
if(typeof module!=='undefined')module.exports={fees,periods,strategies,gates,signed};
