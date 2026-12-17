import {createApp} from 'vue'
import FilterPresets from './FilterPresets.vue'
import './filter-presets.css'
export function createPresetHost(){
 const cleanups=[]
 function mount(options){
  const {host,actionsHost=host}=options
  const actions=document.createElement('span'),box=document.createElement('div')
  actions.className='service-preset-actions';box.className='service-presets'
  actionsHost.append(actions);host.append(box)
  const app=createApp(FilterPresets,{options,actions,tags:box})
  const vm=app.mount(document.createElement('div')),paint=()=>vm.paint()
  host.addEventListener('input',paint);host.addEventListener('change',paint);paint()
  cleanups.push(()=>{host.removeEventListener('input',paint);host.removeEventListener('change',paint);app.unmount();box.remove();actions.remove()})
  return {actions,box,paint}
 }
 return {mount,dispose(){for(const clear of cleanups.splice(0))clear()}}
}
