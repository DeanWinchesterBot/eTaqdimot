const fs=require("fs"),vm=require("vm"),assert=require("assert"),os=require("os"),path=require("path"),cp=require("child_process");
const ctx={Blob,TextEncoder,Uint8Array,Uint32Array,DataView,Set};vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname,"../docs/zip-local.js"),"utf8"),ctx);
const file=(name,b)=>Object.assign(new Blob([b]),{name});
(async()=>{const dir=fs.mkdtempSync(path.join(os.tmpdir(),"zip-check-"));try{
const z=await ctx.LocalZip.createZip([file("α.txt","first"),file("α.txt","second"),file("../test.txt","third")]);
const filename=path.join(dir,"test.zip");fs.writeFileSync(filename,Buffer.from(await z.arrayBuffer()));
const result=cp.spawnSync("python",["-c","import zipfile,sys; z=zipfile.ZipFile(sys.argv[1]); assert z.testzip() is None; assert z.namelist()==['α.txt','α (2).txt','test.txt']; assert z.read('α (2).txt')==b'second'",filename],{encoding:"utf8"});
assert.equal(result.status,0,result.stderr);
await assert.rejects(ctx.LocalZip.createZip([]));console.log("PASS: actual browser ZIP bytes, CRC, UTF-8, duplicate names, safe paths and empty limit");
}finally{fs.rmSync(dir,{recursive:true,force:true})}})().catch(e=>{console.error(e);process.exit(1)});
