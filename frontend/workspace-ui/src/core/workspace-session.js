import {endLogin} from './login-entry.js'
import {ref,onMounted,onBeforeUnmount} from 'vue'
import {requestJSON} from './http.js'
import {createClient} from './client.js'

export function useWorkspaceSession(role, accountKey, roleName) {
  const user=ref(null), sessionError=ref('')
  let sequence=0
  function logout() {
    sequence++
    void endLogin(accountKey)
    user.value=null
  }
  async function request(path,options={},session=user.value){
    const {body,...config}=options
    const response=await requestJSON(path,{...config,headers:{'Content-Type':'application/json',Authorization:'Bearer '+(session?.token||'')},...(body==null?{}:{body:typeof body==='string'?body:JSON.stringify(body)})})
    const result=response.data
    if(!response.ok||!result.ok){
      if(response.status===401 && session?.token && session.token===user.value?.token)logout()
      const error=Error(result.message||result.error||'请求失败')
      error.status=response.status
      throw error
    }
    return result.data
  }
  async function verify(session){
    const ticket=++sequence
    let current
    try{current=await request('/api/me',{},session)}
    catch(error){
      if(error.status===401)throw Error('登录已失效，请重新登录')
      throw error
    }
    if(ticket!==sequence)return
    if(current.role!==role){logout();throw Error('请使用'+roleName+'账号登录')}
    const updated={...session,...current}
    if(JSON.stringify(user.value)!==JSON.stringify(updated))user.value=updated
    sessionStorage.setItem(accountKey,JSON.stringify(user.value))
    sessionError.value=''
  }
  async function refreshAccess(){
    if(!user.value)return
    try{await verify(user.value)}catch(e){sessionError.value=e.message}
  }
  onMounted(async()=>{
    window.addEventListener('focus',refreshAccess)
    try{const session=JSON.parse(sessionStorage.getItem(accountKey)||'null');if(session?.token)await verify(session)}
    catch(e){logout();sessionError.value=e.message}
  })
  onBeforeUnmount(()=>{sequence++;window.removeEventListener('focus',refreshAccess)})
  return {user,logout,request,client:createClient(request),sessionError}
}
