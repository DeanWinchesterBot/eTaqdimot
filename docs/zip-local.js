/* ZIP32, STORE format, UTF-8 filenames, chunked integrity checks. No network. */
(function(root){
 "use strict";
 const T=new Uint32Array(256);
 for(let n=0;n<256;n++){let c=n;for(let k=0;k<8;k++)c=(c&1)?0xedb88320^(c>>>1):c>>>1;T[n]=c>>>0}
 const MAX_BYTES=200*1024*1024, MAX_FILES=100;
 const enc=new TextEncoder();
 function safeName(name){return (String(name).split(/[\\/]/).pop()||"file").replace(/[\u0000-\u001f\u007f]/g,"_").replace(/^\.+/,"").slice(0,150)||"file"}
 async function crc(blob){
  let c=0xffffffff;
  for(let start=0;start<blob.size;start+=512*1024){
   const bytes=new Uint8Array(await blob.slice(start,start+512*1024).arrayBuffer());
   for(let i=0;i<bytes.length;i++)c=T[(c^bytes[i])&255]^(c>>>8);
  }
  return (c^0xffffffff)>>>0;
 }
 function header(size){const a=new Uint8Array(size);const d=new DataView(a.buffer);return{a,u16:(o,v)=>d.setUint16(o,v,true),u32:(o,v)=>d.setUint32(o,v,true)}}
 async function createZip(files,onProgress=()=>{}){
  if(!files.length||files.length>MAX_FILES||files.reduce((n,f)=>n+f.size,0)>MAX_BYTES)throw new Error("limit");
  const blocks=[],central=[],used=new Set();let offset=0,centralSize=0;
  for(let i=0;i<files.length;i++){
   const f=files[i];let name=safeName(f.name),n=2,original=name;
   while(used.has(name.toLowerCase())){let pos=original.lastIndexOf(".");if(pos<=0)pos=original.length;name=original.slice(0,pos)+" ("+n++ +")"+original.slice(pos)}
   used.add(name.toLowerCase());const b=enc.encode(name),sum=await crc(f),h=header(30);
   h.u32(0,0x04034b50);h.u16(4,20);h.u16(6,0x0800);h.u16(12,0x21);h.u32(14,sum);h.u32(18,f.size);h.u32(22,f.size);h.u16(26,b.length);
   blocks.push(h.a,b,f);
   const c=header(46);c.u32(0,0x02014b50);c.u16(4,20);c.u16(6,20);c.u16(8,0x0800);c.u16(14,0x21);c.u32(16,sum);c.u32(20,f.size);c.u32(24,f.size);c.u16(28,b.length);c.u32(42,offset);
   central.push(c.a,b);centralSize+=46+b.length;offset+=30+b.length+f.size;onProgress(i+1,files.length);
  }
  const end=header(22);end.u32(0,0x06054b50);end.u16(8,files.length);end.u16(10,files.length);end.u32(12,centralSize);end.u32(16,offset);
  return new Blob([...blocks,...central,end.a],{type:"application/zip"});
 }
 root.LocalZip={createZip,MAX_BYTES,MAX_FILES};
})(typeof window!=="undefined"?window:globalThis);
