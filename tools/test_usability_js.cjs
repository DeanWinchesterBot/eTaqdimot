const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
const html=fs.readFileSync(path.join(__dirname,"../docs/index.html"),"utf8");
const source=html.split("<script>").pop().split("</script>")[0];
const w={};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../docs/designs.js"),"utf8"),{window:w});
vm.runInNewContext(fs.readFileSync(path.join(__dirname,"../docs/studio_variants.js"),"utf8"),{window:w});
assert.equal(w.EXTRA_DESIGNS.length,20);
assert.equal(Object.keys(w.STUDIO_VARIANTS).length,40);
const pre=source.slice(source.indexOf("const BUILTIN"),source.indexOf("function parseFiles"));
let env={window:w};vm.createContext(env);
vm.runInContext(pre+"\nglobalThis.studio=studioVariant;globalThis.parse=parseStudio;",env);
const templates=env.parse("101|Nordic Plus|🎨|74|1");
assert.equal(templates.length,1);assert.equal(templates[0].id,101);assert.equal(templates[0].preview.title.length,w.STUDIO_VARIANTS["74:1"].preview.title.length);
assert.equal(env.parse("101|bad|x|999|2").length,0);
// Real modal functions, layout fake returns zero width if drawing before unhide.
const nodes={ov:{hidden:true,scrollTop:0},ovName:{},ovBody:{children:[],replaceChildren(){this.children=[]},append(...x){this.children.push(...x)},querySelectorAll(){return this.children.filter(x=>x.tag==="canvas")}}};
const draws=[];const context={I:x=>x,document:{body:{style:{}},createElement(tag){return {tag,style:{},dataset:{},get clientWidth(){return nodes.ov.hidden?0:350}}}},$:id=>nodes[id],requestAnimationFrame:fn=>fn(),
drawSlide:(canvas,t,kind)=>{assert.ok(canvas.clientWidth>0);draws.push([t.id,kind]);}};
vm.createContext(context);
const overlay=source.slice(source.indexOf("  let overlayTemplate=null;"),source.indexOf('  $("ovX").addEventListener'));
vm.runInContext(overlay+"\nglobalThis.open=openOverlay;globalThis.close=closeOverlay;",context);
context.open(w.EXTRA_DESIGNS[1]);
assert.deepEqual(draws,[[74,"title"],[74,"content"]]);
context.close();assert.equal(nodes.ov.hidden,true);assert.equal(nodes.ovBody.children.length,0);
// Actual language script, no messages from opening; only explicit selection sends.
const lang=fs.readFileSync(path.join(__dirname,"../docs/language.html"),"utf8").split("<script>").pop().split("</script>")[0];
function languageInstance(personal){
 const elements={};const sent=[];
 const mk=()=>({children:[],classList:{toggle(){},add(){}},append(b){this.children.push(b)},value:""});
 const get=id=>elements[id]||(elements[id]=mk());
 const ctx={URLSearchParams,Set,location:{search:new URLSearchParams({cur:"uz",choices:JSON.stringify(personal)}).toString()},
 document:{getElementById:get,createElement:mk},window:{Telegram:{WebApp:{ready(){},expand(){},sendData(x){sent.push(JSON.parse(x))}}}}};
 vm.runInNewContext(lang,ctx);return{get,sent};
}
let p=languageInstance([["custom:Italian","Italian"]]);
assert.equal(p.get("default").children.length,13);assert.equal(p.get("personal").children.length,1);assert.equal(p.sent.length,0);
p.get("personal").children[0].onclick();assert.deepEqual(p.sent,[{lang:"custom:Italian"}]);
p=languageInstance([]);assert.equal(p.get("personal").children.length,0);p.get("language").value="日本語";p.get("add").onsubmit({preventDefault(){}});
assert.deepEqual(p.sent,[{lang:"custom:日本語"}]);
console.log("PASS: modal renders after unhide, 40 Studio variants, custom template decoding, silent language picker, private lists");
const settings=fs.readFileSync(path.join(__dirname,"../docs/settings.html"),"utf8").split("<script>").pop().split("</script>")[0];
const makeSettings=()=>{
 const elements={},sent=[];
 const mk=()=>({children:[],append(...b){this.children.push(...b)}});
 const get=id=>elements[id]||(elements[id]=mk());
 vm.runInNewContext(settings,{URLSearchParams,location:{search:"?ui=en&format=pptx&cur=uz",hash:""},document:{getElementById:get,createElement:mk},window:{Telegram:{WebApp:{ready(){},expand(){},sendData(x){sent.push(JSON.parse(x))}}}}});
 return {get,sent};
};
let ui=makeSettings();assert.equal(ui.get("title").textContent,"⚙️ Settings");assert.equal(ui.sent.length,0);
ui.get("formats").children[0].onclick();assert.equal(ui.sent.length,0);
ui.get("formats").children[2].onclick();assert.deepEqual(ui.sent,[{format:"both"}]);
ui=makeSettings();ui.get("ui").children[1].onclick();assert.deepEqual(ui.sent,[{ui:"ru"}]);
ui=makeSettings();ui.get("profile").children[0].onclick();assert.deepEqual(ui.sent,[]);
console.log("PASS: silent settings opening, three UI languages, three output formats, only selection sends");
// Bonus panels use authenticated API; opening either panel and redeeming do not send chat messages.
(async()=>{
 const nodes={},sent=[],requests=[],links=[],copied=[];let profileFailure=true;
 const get=id=>nodes[id]||(nodes[id]={children:[],hidden:["invitePanel","promoPanel","profilePanel","metrics","recover"].includes(id),value:"",append(...x){this.children.push(...x)}});
 const state={credits:2,invited:4,bonus:1,link:"https://t.me/testbot?start=ref_18",unlimited:false};
 const ctx={URL,URLSearchParams,location:{search:"?ui=en&api=https%3A%2F%2Fetaqdimot.fadehost.app",hash:"#launch=sample&profile=profiletoken",origin:"https://deanwinchesterbot.github.io"},
 document:{getElementById:get,createElement:()=>({children:[],append(...x){this.children.push(...x)}})},
 navigator:{clipboard:{writeText:async x=>copied.push(x)}},
 fetch:async (url,opts)=>{requests.push([url,opts]);if(url.endsWith("/profile")&&profileFailure){profileFailure=false;return {ok:false,status:403}};return {ok:true,status:200,json:async()=>url.endsWith("/profile")?(opts.body?JSON.parse(opts.body):{name:"Test User",organization:"Test University"}):url.endsWith("/redeem")?{ok:true,credits:5,message:"Accepted"}:state}},
 window:{Telegram:{WebApp:{ready(){},expand(){},sendData(x){sent.push(JSON.parse(x))},openTelegramLink(x){links.push(x)}}}}};
 vm.runInNewContext(settings,ctx);
 get("bonuses").children[0].onclick();
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(get("refLink").value,state.link);await get("copy").onclick();get("share").onclick();
 assert.deepEqual(copied,[state.link]);assert(links[0].includes(encodeURIComponent(state.link)));
 get("bonuses").children[1].onclick();get("promoCode").value="TEST";
 await get("promoForm").onsubmit({preventDefault(){}});
 assert.equal(get("promoStatus").textContent,"Accepted");assert.equal(get("promoBalance").textContent,"Balance: 5");
 assert.equal(requests.find(([url])=>url.endsWith("/redeem"))[1].headers["X-Bonus-Token"],"sample");
 await get("profile").children[0].onclick();
 assert.equal(get("profileSave").disabled,true);
 assert.equal(get("profileRetry").hidden,false);
 assert.match(get("profileStatus").textContent,/Session expired/);
 await get("profileRetry").onclick();
 assert.equal(get("profileRetry").hidden,true);
 assert.equal(get("profileName").value,"Test User");
 get("profileOrg").value="New University";
 await get("profileForm").onsubmit({preventDefault(){}});
 assert.equal(get("profileStatus").textContent,"Saved");
 assert.equal(requests.find(([url])=>url.endsWith("/profile"))[1].headers["X-Bonus-Token"],"profiletoken");
 assert.equal(sent.length,0);
 console.log("PASS: in-settings referral copy/share and promo redemption without chat messages");
})().catch(e=>{console.error(e);process.exitCode=1});
