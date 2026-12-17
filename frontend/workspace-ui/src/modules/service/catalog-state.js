import {shallowReactive} from 'vue'

export const catalogView=shallowReactive({
  repairUnits:[], channels:[], filterUnits:[], notice:false
})
export function keepSelected(items,select,selected){
  if(!selected||items.some(item=>item.value===selected))return items
  const previous=Array.from(select.options).find(item=>item.value===selected)
  const label=(previous?.textContent||selected).replace(/（原记录／当前不可选）$/,'')
  return [...items,{value:selected,label:label+'（原记录／当前不可选）'}]
}
