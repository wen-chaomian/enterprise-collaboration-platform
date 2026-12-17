// Stable filter keys, with exact audited aliases for historical order snapshots.
export function companyFilter(catalog=[],names=[]){
  const aliases=new Map()
  for(const company of catalog)for(const name of company.aliases||[])aliases.set(name,company.id)
  const key=name=>{const text=String(name||'').trim();return text?(aliases.has(text)?'company:'+aliases.get(text):'history:'+text):''}
  const historical=[...new Set(names.map(name=>String(name||'').trim()).filter(Boolean))]
  const used=new Set(historical.map(key))
  const options=catalog.filter(c=>c.enabled||used.has('company:'+c.id)).map(c=>({value:'company:'+c.id,label:c.label}))
  const selected=value=>{const resolved=options.some(o=>o.value===value)?value:key(value);return options.some(o=>o.value===resolved)?resolved:''}
  return {options,key,selected,matches:(name,value)=>key(name)===selected(value)}
}
