import axios from 'axios'

// Read error responses in the same place as successful envelopes so a 401 can
// expire only the session that made the request.
// One identity per open page, including two tabs using the same account.
let lastPage='',viewId=''
function activeView(){
  if(lastPage!==location.href){
    lastPage=location.href
    viewId=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')
  }
  return viewId
}
window.platformCacheView=activeView
const transport=axios.create({adapter:'fetch',validateStatus:()=>true})
transport.interceptors.request.use(config=>{
  if((config.method||'get').toLowerCase()==='get'&&config.headers.Authorization)
    config.headers.set('X-Platform-View',activeView())
  return config
})
export async function requestBlob(url,{body,...options}={}){
  const response=await transport.request({...options,url,data:body,responseType:'blob'})
  return {status:response.status,ok:response.status>=200&&response.status<300,data:response.data,headers:response.headers}
}
export async function requestJSON(url,{body,...options}={}){
  const response=await transport.request({...options,url,data:body})
  if(['POST','PUT','DELETE'].includes((options.method||'GET').toUpperCase())&&response.status<300&&response.data?.ok!==false&&!/export|login|read$/.test(url))window.dispatchEvent(new CustomEvent('platform-data-written'))
  return {status:response.status,ok:response.status>=200&&response.status<300,data:response.data}
}
