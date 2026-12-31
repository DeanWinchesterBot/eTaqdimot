// Runs the real dashboard code with an offline DOM and fake Telegram/API.
// No production requests, bot credentials, or real users.
const fs = require("node:fs");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const path = require("node:path");
const html = fs.readFileSync(path.join(__dirname,"../docs/stats.html"),"utf8");
const source = html.split("<script>").pop().split("</script>")[0].replace(/\}\)\(\);\s*$/, "globalThis.test={refreshLive,openDetail,loadUsers,U,SH};})();");
const trusted="https://etaqdimot.fadehost.app";
const dash={e:"20261230",n:Array(90).fill(1),s:Array(90).fill(2),a:Array(90).fill(1),ap:[5,5,5],t:52,b:4,c:119,r:1,ts:105,nt:1,sd:1,ad:1,z:"1730",fb:[1,1,0,0,0,0,1]};
const noop=()=>{};
const ctx2d=new Proxy({createLinearGradient:()=>({addColorStop:noop}),measureText:()=>({width:10})},{get:(o,k)=>o[k]||noop});
function el(){
 const e={hidden:false,textContent:"",children:[],style:{},dataset:{},classList:{toggle:noop,add:noop,remove:noop},clientWidth:350,addEventListener:noop,appendChild(x){this.children.push(x)},getContext:()=>ctx2d};
 Object.defineProperty(e,"innerHTML",{set(v){this.children=[];this.textContent=v},get(){return this.textContent}});
 return e;
}
async function instance(initData,api,state){
 const elements=new Map();const requests=[];
 const document={getElementById(id){if(!elements.has(id))elements.set(id,el());return elements.get(id)},querySelectorAll(){return []},createElement:el,documentElement:{},body:el()};
 const get=id=>document.getElementById(id);
 const c={document,URL,URLSearchParams,AbortController,Promise,console,
 location:{search:"?e=20261230&n=1,1,1,1,1,1,1&s=1,1,1,1,1,1,1&a=1,1,1,1,1,1,1&ap=1,1,1&t=5&api="+encodeURIComponent(api)},
 window:{Telegram:{WebApp:{initData,ready:noop,expand:noop}},addEventListener:noop},performance:{now:()=>0},
 getComputedStyle:()=>({getPropertyValue:()=>"#000"}),requestAnimationFrame:noop,
 setTimeout:()=>0,clearTimeout:noop,setInterval:noop,
 fetch:async (url,opt)=>{
  requests.push(url);assert.equal(opt.headers["X-Init-Data"],"signed-test");
  const u=new URL(url);assert.equal(u.origin,trusted);
  const data=u.pathname.endsWith("/dash")?dash:u.pathname.endsWith("/users")?{total:1,items:[{id:123,u:u.searchParams.get("q")||"test-user",c:3,i:0,d:"2026-12-30",s:4}]}:{total:1,items:[{a:"Test slide"}]};
  return {ok:state.ok,status:state.ok?200:403,json:async()=>data};
 }};
 vm.createContext(c);vm.runInContext(source,c);
 const flush=()=>new Promise(r=>setImmediate(r));
 await flush();
 return {c,get,requests,flush};
}
(async()=>{
 let r=await instance("",trusted,{ok:true});
 assert.match(r.get("foot").textContent,/Admin tasdig'i yo'q/);
 assert.equal(r.requests.length,0);
 const status={ok:false};r=await instance("signed-test",trusted,status);
 assert.match(r.get("foot").textContent,/rad etildi/);
 status.ok=true;await r.c.test.refreshLive(true);await r.flush();
 assert.equal(r.get("liveTxt").textContent,"jonli");
 assert.equal(r.get("hT").textContent,"52");
 assert.equal(r.c.test.U.items[0].u,"test-user");
 r.c.test.openDetail("slides_today");await r.flush();
 assert.equal(r.get("shList").children.length,1);
 r.c.test.U.q="demo123";r.c.test.loadUsers(true);await r.flush();
 assert.equal(r.c.test.U.items[0].u,"demo123");
 r=await instance("signed-test","https://malicious.example",{ok:true});
 assert.equal(r.requests.length,0);
 assert.match(r.get("foot").textContent,/ruxsat etilmagan/);
 console.log("PASS: dashboard JS, missing auth, 403, retry, live totals, details, search, untrusted API rejected");
})().catch(e=>{console.error(e);process.exit(1)});
require("./test_usability_js.cjs");
