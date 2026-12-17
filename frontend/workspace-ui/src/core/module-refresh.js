import {watch,onBeforeUnmount,nextTick} from 'vue'
import {orderSync} from './order-sync.js'
export function useModuleRefresh(source){
 let sync=null,ticket=0
 const stop=watch(source,async config=>{
  const current=++ticket;sync?.dispose();sync=null
  if(!config?.token||!config.scope)return
  await nextTick();if(current!==ticket)return
  const {token,request,scope,refresh,dirty,interval=30000,realtime=false,onSync,base=''}=config
  let notified=false
  sync=orderSync.scoped({base,request,scope,token:()=>token,realtime,interval,
   refresh:async revision=>{if(dirty?.()){if(!notified){window.PlatformUI?.message?.('有更新，当前输入已保留，结束编辑后自动同步');notified=true}return false}const result=await refresh(revision);if(result!==false)notified=false;return result}})
  onSync?.(sync);sync.start()
 },{immediate:true,flush:'post'})
 onBeforeUnmount(()=>{ticket++;stop();sync?.dispose()})
}
