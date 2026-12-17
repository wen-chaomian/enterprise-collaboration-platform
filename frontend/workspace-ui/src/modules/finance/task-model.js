export const fields = [
  {key:'category',label:'事项分类',choice:true,manage:true,sort:true,width:150},
  {key:'name',label:'事项名称',sort:true,width:240},
  {key:'frequency',label:'执行频次',choice:true,manage:true,sort:true,width:120},
  {key:'time_requirement',label:'时间要求',sort:true,width:220},
  {key:'work_requirement',label:'工作要求',width:290},
  {key:'contact',label:'对接人员',sort:true,width:170},
  {key:'reviewer',label:'审核人',choice:true,manage:true,sort:true,width:160}
]
const collator = new Intl.Collator('zh-CN', {numeric:true,sensitivity:'base'})
const normalize = v => String(v ?? '').normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase()
export const value = (row, field) => row[field.choice ? field.key+'_name' : field.key] || ''
export function selectRows(items, filters, sortKey, recent) {
  return items.filter(row => ['category','frequency','reviewer'].every(k=>!filters[k] || row[k]===filters[k]) &&
    (!filters.search.trim() || fields.some(f=>normalize(value(row,f)).includes(normalize(filters.search)))))
    .sort((a,b)=>{
      if(sortKey){const f=fields.find(f=>f.key===sortKey), av=normalize(value(a,f)), bv=normalize(value(b,f));
        const result=(!av||!bv)?(av?-1:bv?1:0):collator.compare(av,bv);if(result)return result}
      return recent(a,b)
    })
}
export function changes(original, draft, deleted) {
  return original.flatMap(row=>{
    if(deleted.includes(row.id))return [{id:row.id,delete:true}]
    const edited=draft.find(x=>x.id===row.id)
    if(!edited || fields.every(f=>String(edited[f.key]||'')===String(row[f.key]||'')))return []
    return [{id:row.id,...Object.fromEntries(fields.map(f=>[f.key,edited[f.key]||'']))}]
  })
}
