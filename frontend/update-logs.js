window.UpdateLogs=(()=>{
  function mount(host,context,admin){
    let loaded
    function ensure(){
      loaded??=import('/workspace-vue.js').then(m=>m.mountReleaseNotes(host,context,admin)).catch(e=>{loaded=null;throw e})
      return loaded
    }
    return {async refresh(){const view=await ensure();return view.refresh()},async load(){const view=await ensure();return view.load()}}
  }
  function mountReader(context){
    if(!context.aside)return
    const entry=document.createElement('div')
    entry.className='update-log-entry'
    if(context.account)context.account.before(entry)
    else context.aside.append(entry)
    const view=mount(entry,context,false)
    function refresh(){
      entry.hidden=context.enabled?!context.enabled():false
      return view.refresh()
    }
    refresh()
    return {refresh}
  }
  const mountAdmin=context=>mount(context.host,context,true)
  return {mountReader,mountAdmin}
})()
