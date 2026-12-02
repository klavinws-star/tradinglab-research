'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
class Element{
 constructor(tag='div',id=''){this.tag=tag;this.id=id;this.children=[];this.style={};this.dataset={};this.value='';this.checked=false;this.hidden=false;this.handlers={};this.attrs={};this.classList={toggle:(n,on)=>{this.selected=on}};}
 append(...nodes){this.children.push(...nodes)} replaceChildren(...nodes){this.children=nodes}
 addEventListener(name,fn){this.handlers[name]=fn} setAttribute(k,v){this.attrs[k]=v} removeAttribute(k){delete this.attrs[k]}
}
const ids={};for(const id of ['fee','ret','dd','trades','ratio','fee-chart','period-chart','sort','negative','strategy-table','table-count','gates','page-title','page-subtitle','overview','compare','validation'])ids[id]=new Element('div',id);
ids.fee.value='0';ids.sort.value='name';
const views=['overview','compare','validation'].map(x=>ids[x]);const buttons=views.map(v=>{const b=new Element('button');b.dataset.tab=v.id;return b});
global.document={getElementById:id=>ids[id],createElement:tag=>new Element(tag),querySelectorAll:s=>s==='.view'?views:buttons};
global.window={addEventListener(){}};global.location={hash:''};
const d=require('./dashboard.js');
assert.equal(ids.ret.textContent,d.signed(10.52));assert.equal(ids.trades.textContent,65);assert.equal(ids['fee-chart'].children.length,3);assert.equal(ids['period-chart'].children.length,5);
ids.fee.value='2';ids.fee.handlers.change();assert.equal(ids.ret.textContent,d.signed(1.02));assert.equal(ids.dd.textContent,'6,69%');assert.equal(ids.trades.textContent,57);
assert.equal(ids['strategy-table'].children.length,10);
ids.negative.checked=true;ids.negative.handlers.change();assert.equal(ids['strategy-table'].children.length,3);
ids.negative.checked=false;ids.sort.value='recent';ids.sort.handlers.change();assert.equal(ids['strategy-table'].children[0].children[0].textContent,'hlhb');
buttons[1].handlers.click();assert.equal(ids.compare.hidden,false);assert.equal(ids.overview.hidden,true);assert.equal(buttons[1].attrs['aria-current'],'page');
buttons[2].handlers.click();assert.equal(ids.validation.hidden,false);assert.equal(ids.gates.children.length,5);
const csv=fs.readFileSync(path.join(__dirname,'results.csv'),'utf8').trim().split(/\r?\n/).slice(1).map(l=>l.split(','));
assert.deepEqual(csv.map(r=>[+r[3],+r[5],+r[6],+r[7]]),d.fees.map(r=>[r.fee,r.trades,r.ret,r.dd]));
assert.equal(d.strategies.filter(r=>r[1]>0&&r[2]>0).length,0);
console.log('PASS: fee selection, chart rows, filters, sorting, navigation, validation gates, CSV parity. DOM stub test; not a visual browser test.');
