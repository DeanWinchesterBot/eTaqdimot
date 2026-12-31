const CACHE="etaqdimot-local-zip-v2";
const ROOT=new URL("./",self.location.href);
const PRELOAD=["zip.html","zip-local.js"].map(p=>new URL(p,ROOT).href);
const FILES=PRELOAD.concat(["designs.js","studio_variants.js","files.js"].map(p=>new URL(p,ROOT).href));
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(PRELOAD)).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith("etaqdimot-local-zip-")&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
 const u=new URL(e.request.url);
 if(e.request.method!=="GET"||u.origin!==ROOT.origin||!FILES.includes(u.origin+u.pathname))return;
 e.respondWith(fetch(e.request).then(r=>{if(r.ok){const copy=r.clone();caches.open(CACHE).then(c=>c.put(u.origin+u.pathname,copy)).catch(()=>{})}return r}).catch(()=>caches.match(u.origin+u.pathname)));
});
