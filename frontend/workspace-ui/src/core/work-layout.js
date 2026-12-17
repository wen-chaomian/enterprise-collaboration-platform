// Reuse each workbench's own styles in their original cascade order.
const templates=import.meta.glob(['../../../{admin,mobile,finance,cashier,purchase,research,boss,tax}/index.html','../../../customer-service-web/demo.html'],{eager:true,query:'?raw',import:'default'})
export async function applyWorkspaceLayout(role){
  const folder=role==='repair'?'mobile':role==='service'?'customer-service-web':role
  const filename=role==='service'?'demo.html':'index.html'
  const layout=new DOMParser().parseFromString(templates['../../../'+folder+'/'+filename],'text/html')
  const base=new URL('/'+role+'/',location.origin)
  document.title=layout.title
  document.body.className=layout.body.className
  document.body.removeAttribute('style')
  document.body.dataset.workspace=role
  const loading=[]
  for(const style of layout.querySelectorAll('style,link[rel="stylesheet"]')){
    if(style.tagName==='STYLE'){document.head.append(document.importNode(style,true));continue}
    const url=new URL(style.getAttribute('href'),base)
    const existing=Array.from(document.querySelectorAll('link[rel="stylesheet"]')).find(link=>link.href===url.href)
    const link=existing||document.createElement('link')
    if(!existing){
      loading.push(new Promise((resolve,reject)=>{link.onload=resolve;link.onerror=()=>reject(Error('样式加载失败 '+url.pathname))}))
      link.rel='stylesheet';link.href=url.href
    }
    if(style.hasAttribute('data-workspace-vue-style'))link.setAttribute('data-workspace-vue-style','')
    document.head.append(link)
  }
  await Promise.all(loading)
}
