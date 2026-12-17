import {requestJSON} from './http.js'
const areas=['admin','service','repair','finance','cashier','purchase','research','boss','tax']
export const tabAccountKey='platform.login.account'
export const areaFor=role=>role==='supplier'?'repair':role
export const sessionKey=area=>({admin:'admin_session',service:'after_sales_session_v1',repair:'repair_session',boss:'boss_session'}[area]||area+'_workspace_session')
const activeAreaKey='platform.work.area'
export function activeArea(){return sessionStorage.getItem(activeAreaKey)}
function resetPage(url){
  history.replaceState(null,'',url)
  location.reload()
}
export function goLogin(){
  sessionStorage.removeItem(activeAreaKey)
  resetPage('/work')
}
export function resumeArea(){
  const area=activeArea()
  if(areas.includes(area)&&(window.PlatformWebApps||[]).includes(area)
    &&performance.getEntriesByType('navigation')[0]?.type==='reload'){
    try{
      const user=JSON.parse(sessionStorage.getItem(sessionKey(area)))
      if(user?.token&&areaFor(user.role)===area)return area
    }catch{}
  }
  sessionStorage.removeItem(activeAreaKey)
  return null
}
export async function endLogin(key){
  const session=JSON.parse(sessionStorage.getItem(key)||'null')
  if(session?.account)sessionStorage.setItem(tabAccountKey,session.account)
  sessionStorage.removeItem(key)
  try{if(session?.token)await requestJSON('/api/login',{method:'POST',headers:{Authorization:'Bearer '+session.token},body:{action:'logout'}})}
  finally{goLogin()}
}
export async function loginAction(body){
  const response=await requestJSON('/api/login',{method:'POST',body:{...body,webLogin:true}})
  if(!response.data?.ok)throw Object.assign(Error(response.data?.message||'登录失败'),{code:response.data?.code})
  return response.data.data
}
export function enter(user){
  const area=areaFor(user.role)
  if(!areas.includes(area)||!(window.PlatformWebApps||[]).includes(area))throw Error('此工作台暂未开放')
  for(const item of areas)sessionStorage.removeItem(sessionKey(item))
  sessionStorage.setItem(tabAccountKey,user.account)
  sessionStorage.setItem(sessionKey(area),JSON.stringify({...user,cloud:true,time:Date.now()}))
  sessionStorage.setItem(activeAreaKey,area)
  const params=new URLSearchParams(location.search)
  const target=new URL('/work',location.origin)
  for(const key of ['module','contractPage','aiTab','guide','guideScope','weeklyTab','projectTab']){
    if(params.has(key))target.searchParams.set(key,params.get(key))
  }
  target.hash=location.hash
  resetPage(target.pathname+target.search+target.hash)
}
