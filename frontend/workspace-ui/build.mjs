import {build} from 'vite'
import {copyFile,writeFile,readFile,readdir} from 'node:fs/promises'
import {createHash} from 'node:crypto'
import {fileURLToPath} from 'node:url'

const helpers=new URL('./src/platform/',import.meta.url)

// The standalone viewers still use classic script URLs. Compile those entries
// from the same modules as the workspaces, without re-running their boot code.
async function buildStandalone(file){
  const entry='virtual:standalone-viewer'
  const source=fileURLToPath(new URL(file,helpers))
  const result=await build({
    configFile:false,logLevel:'error',
    plugins:[{
      name:'standalone-viewer',
      resolveId(id){if(id===entry)return '\0'+entry},
      load(id){if(id==='\0'+entry)return 'import {install} from '+JSON.stringify(source)+';install()'}
    }],
    build:{
      write:false,minify:false,target:'es2022',
      rollupOptions:{input:entry},
      lib:{entry,formats:['iife'],name:'StandaloneViewer'}
    }
  })
  const output=(Array.isArray(result)?result[0]:result).output.find(item=>item.type==='chunk')
  const target=new URL('../'+file,import.meta.url)
  if(await readFile(target,'utf8').catch(()=>null)!==output.code)await writeFile(target,output.code)
}

await build()
const files=(await readdir(helpers)).filter(file=>file.endsWith('.js')&&file!=='install.js')
for(const file of files)await buildStandalone(file)
const assets=['workspace-vue.js','workspace-vue.css']
for(const name of assets)await copyFile('dist/'+name,'../'+name)
await writeFile('dist/build-manifest.json',JSON.stringify(Object.fromEntries(await Promise.all(assets.map(async name=>[name,createHash('sha256').update(await readFile('dist/'+name)).digest('hex')]))),null,2)+'\n')
