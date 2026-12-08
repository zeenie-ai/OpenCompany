import {copyFile,readdir,readFile,rm,writeFile} from "node:fs/promises";
import {dirname,join,resolve,sep} from "node:path";
import {fileURLToPath} from "node:url";

const root=resolve(dirname(fileURLToPath(import.meta.url)),"..");
const dist=join(root,"dist");
const sdkManifest=join(root,"node_modules","@earendil-works","pi-coding-agent","package.json");
// package.json pins the SDK; a stale install would ship another one.
const pin=JSON.parse(await readFile(join(root,"package.json"),"utf8")).dependencies["@earendil-works/pi-coding-agent"];
if (JSON.parse(await readFile(sdkManifest,"utf8")).version!==pin) throw new Error("The installed Pi SDK differs from its pin in package.json; run bun install --frozen-lockfile");

// Each entry is self-contained. Tool effects run in their own durable leaf,
// never in the model driver. Neither bundle needs node_modules at runtime.
// Verify the recursive target before rebuilding the generated assets.
if (resolve(dist)!==join(root,"dist") || dirname(resolve(dist))!==root) throw new Error("Invalid Pi distribution directory");
await rm(dist,{recursive:true,force:true});
const result=await Bun.build({entrypoints:[join(root,"src","index.ts"),join(root,"src","tool-host.ts")],outdir:dist,target:"bun",minify:false,metafile:true});
if (!result.success) throw new Error(`Pi host build failed: ${result.logs.join("\n")}`);
// The SDK reads its own name and version from the package.json in PI_PACKAGE_DIR.
await copyFile(sdkManifest,join(dist,"package.json"));

// The inlined packages' licenses travel with the bundle that now contains them.
const marker=`${sep}node_modules${sep}`;
const packages=new Map<string,{name?:string;version?:string;license?:unknown}>();
for (const input of Object.keys(result.metafile!.inputs)) {
  const path=resolve(input);
  const at=path.lastIndexOf(marker);
  if (at<0) continue;
  const [scope,name]=path.slice(at+marker.length).split(sep);
  const directory=join(path.slice(0,at+marker.length),scope!.startsWith("@") ? join(scope!,name!) : scope!);
  if (!packages.has(directory)) packages.set(directory,JSON.parse(await readFile(join(directory,"package.json"),"utf8")));
}
const notices:string[]=[];
for (const [directory,manifest] of [...packages].sort(([,a],[,b])=>String(a.name).localeCompare(String(b.name)))) {
  const files=(await readdir(directory,{withFileTypes:true})).filter(entry=>entry.isFile() && /^(licen[sc]e|copying|notice)/i.test(entry.name)).map(entry=>entry.name).sort();
  const texts=await Promise.all(files.map(file=>readFile(join(directory,file),"utf8")));
  notices.push([`${manifest.name} ${manifest.version}`,typeof manifest.license==="string" ? `License: ${manifest.license}` : "",...texts.map(text=>text.trim())].filter(Boolean).join("\n\n"));
}
await writeFile(join(dist,"THIRD-PARTY-LICENSES.txt"),notices.join(`\n\n${"-".repeat(72)}\n\n`)+"\n");
console.log(`Built Pi driver and tool bundles (${Math.ceil(result.outputs.reduce((sum,output)=>sum+output.size,0)/1024/1024)} MiB, ${packages.size} packages inlined)`);
