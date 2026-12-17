"""Original deterministic + model review engine; no agent/task redesign."""
import hashlib
import json
from datetime import datetime, timezone
import re
from time import perf_counter
from sqlalchemy import update
from .storage import tables
from .service import rows,get,put,log,date_value
from . import checks
from .ai import call_json,AiError
LEVELS=['none','low','mid','high']
SYSTEM_BASE='你是一名熟悉中国买卖合同的法务助理,服务于一家小型电商公司(我方通常是卖方/乙方)。只输出 JSON,不要输出解释、Markdown 或代码块。'
REVIEW_SYSTEM=SYSTEM_BASE+'''
任务:按给定的审核规则逐条检查合同,找出问题。
输出格式:{"issues":[{"rule_id":编号,"level":"high|mid|low","paragraph_ids":[段落序号],"problem":"问题","suggestion":"建议"}],"decisions":[{"rule_id":编号,"status":"hit|passed|unconfirmed","basis":"一句判断依据","paragraph_ids":[段落序号]}]}。
每条给定规则只在 decisions 中出现一次，独立对照规则描述。满足命中条件才报 hit，至少列出一项对应问题。明确不触发报 passed。无法判断报 unconfirmed，说明缺什么。
检查缺失项时须通读全文；仅在规则要求该项且全文确实缺失时报告缺失。不可用模板差异代替其他规则的命中条件，不得增加规则要求。
引用支持结论的原文段落编号；确认全文缺少某项或不存在触发条款时可不引段落，但须简述所检查的内容。level 以给定等级为准。problem 直接写差异或缺失，suggestion 直接写修改动作；各用一句短句，通常各不超过40字。
只保留影响判断的主体、比例、金额或期限。不要复述整条合同、重复问题、列计算过程或增加无依据的数值。确有多个独立问题时分项写，同一问题只写一次。'''

# Prefer explicit articles to numbered lists nested under them.
_ARTICLE = re.compile(r'^第\s*([零〇一二三四五六七八九十百千万两\d]+)\s*条')
_CN_HEADING = re.compile(r'^([零〇一二三四五六七八九十百千万两]+)\s*[、.．](?!\d)')
_NUM_HEADING = re.compile(r'^(\d{1,3})\s*(?:、|[.．](?!\d))(?=\s*[^\s\d])')

def article_paragraphs(paragraphs):
 # Derive references from the extracted text, including documents cached by older versions.
 heading=next((pattern for pattern in (_ARTICLE,_CN_HEADING,_NUM_HEADING)
              if any(pattern.match(p['text'].lstrip()) for p in paragraphs)),None)
 current=None
 result=[]
 for p in paragraphs:
  match=heading.match(p['text'].lstrip()) if heading else None
  if match:current='第'+match[1]+'条'
  result.append({**p,'clauseRef':current or p.get('clauseRef')})
 return result

RULE_FIELDS = ('id','name','description','level','scope','kind','builtinKey','enabled','sort')

def fingerprint(value):
 return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()

def model_identity(provider):
 return dict(kind=getattr(provider,'kind','mock'),endpoint=fingerprint(getattr(provider,'base_url','').rstrip('/')),model=getattr(provider,'model',''))

def capture_conditions(conn,provider,baseline):
 from .cache_versions import current_rules
 rules=sorted(current_rules(conn),key=lambda r:(r.get('sort',0),r['id']))
 return dict(version=1,rules=[{k:r.get(k) for k in RULE_FIELDS} for r in rules],baseline=baseline,
             provider=model_identity(provider),prompt=REVIEW_SYSTEM,asOf=datetime.now(timezone.utc).date().isoformat())

def model_checks(provider,rules,paragraphs,scope,conditions):
 definitions=[{k:r[k] for k in ('id','name','description','level')} for r in rules]
 parts=['【审核规则】',json.dumps(definitions,ensure_ascii=False)]
 if scope=='customer' and conditions['baseline'] and any('底线' in r['name'] for r in rules):
  parts.extend(['【我方标准模板】',conditions['baseline']])
 parts.extend(['【合同全文】',*(f'[{p["idx"]}] {p["text"]}' for p in paragraphs)])
 output=call_json(provider,'review',conditions['prompt'],'\n'.join(parts),dict(paragraphs=paragraphs,rules=definitions))
 indexed={p['idx']:p for p in paragraphs}
 decisions={}
 for rule in rules:
  rid=rule['id']
  findings=[]
  for item in output['issues']:
   if item.get('rule_id')!=rid:continue
   source=[indexed[n] for n in dict.fromkeys(item.get('paragraph_ids',[])) if n in indexed]
   if not source and item.get('original_text'):source=[p for p in paragraphs if p['text']==item['original_text']]
   refs=dict.fromkeys(p['clauseRef'] for p in source if p['clauseRef'])
   findings.append(dict(ruleId=rid,level=rule['level'],clauseRef='、'.join(refs) or ('未标条号' if source else '合同全文'),
                        originalText='\n'.join(p['text'] for p in source),problem=item['problem'],suggestion=item.get('suggestion','')))
  votes=[v for v in output.get('decisions',[]) if v['rule_id']==rid]
  status='unconfirmed';basis='未取得完整的逐条判断'
  if len(votes)==1:
   vote=votes[0];basis=vote['basis'].strip()
   cites=vote['paragraph_ids']
   if basis and all(n in indexed for n in cites) and ((vote['status']=='hit')==bool(findings)):
    status=vote['status']
    refs=dict.fromkeys(indexed[n]['clauseRef'] for n in cites if indexed[n]['clauseRef'])
    if refs:basis='、'.join(refs)+' · '+basis
  elif not output.get('decisions') and getattr(provider,'kind','mock')=='mock':
   if findings:status='hit';basis=findings[0]['problem']
   elif rule['name'] in output.get('passed',[]) and sum(r['name']==rule['name'] for r in rules)==1:status='passed';basis='演示规则未触发'
  decisions[rid]=dict(status=status,basis=basis,issues=findings if status=='hit' else [])
 return decisions

def run_engine(conn,provider,paragraphs,scope,structured=None,method=None,baseline='',timings=None,
               previous=None):
 paragraphs=article_paragraphs(paragraphs)
 source=fingerprint([scope,paragraphs,structured])
 previous=previous or {}
 conditions=capture_conditions(conn,provider,baseline)
 key=fingerprint([source,conditions])
 prior={r['id']:r for r in previous.get('ruleResults',[]) if isinstance(r,dict) and isinstance(r.get('id'),int)} if previous.get('reviewKey')==key else {}
 rules=conditions['rules'];judgments={};semantic=[];changes=[];ai_error=None
 sign,end=(structured.get('signDate'),structured.get('endDate')) if structured is not None else checks.dates_from_text(paragraphs)
 for r in rules:
  if not r['enabled']:status='disabled'
  elif r['scope'] not in ('all',scope):status='out_of_scope'
  else:status='unconfirmed'
  judgment=dict(status=status,issues=[],basis='')
  judgments[r['id']]=judgment
  if status!='unconfirmed':continue
  if r['kind']!='builtin':
   semantic.append(r);continue
  if r['builtinKey']=='amount_case':found=checks.amount_case(paragraphs,structured)
  elif r['builtinKey']=='party_complete':found=checks.parties(paragraphs,structured)
  elif r['builtinKey']=='date_sanity':found=checks.dates(sign,end,date_value(conditions['asOf']))
  else:continue
  judgment.update(status='hit' if found else 'passed',issues=[dict(ruleId=r['id'],level=r['level'],clauseRef=x['clause_ref'],originalText=x['original_text'],problem=x['problem'],suggestion=x['suggestion']) for x in found])
 if semantic:
  started=perf_counter()
  try:judgments.update(model_checks(provider,semantic,paragraphs,scope,conditions))
  except AiError as error:ai_error=str(error)
  initial={rid:dict(v) for rid,v in judgments.items()}
  disputed=[r for r in semantic if r['id'] in prior and judgments[r['id']]['status']!=prior[r['id']]['status']]
  if disputed:
   verification={}
   if not ai_error:
    try:verification=model_checks(provider,disputed,paragraphs,scope,conditions)
    except AiError as error:ai_error=str(error)
   for r in disputed:
    rid=r['id'];first=initial[rid];second=verification.get(rid,dict(status='unconfirmed',basis='复核失败'))
    if first['status']!=second['status']:
     judgments[rid]=dict(status='unconfirmed',basis='两次判断不一致，请人工核对',issues=[])
    changes.append(dict(id=rid,name=r['name'],previous=prior[rid]['status'],previousBasis=prior[rid].get('basis',''),
                        first=first['status'],firstBasis=first['basis'],verification=second['status'],verificationBasis=second['basis'],final=judgments[rid]['status']))
  if timings is not None:timings['modelMs']=round((perf_counter()-started)*1000,1)
 else:initial=judgments
 issues=[i for v in judgments.values() for i in v['issues']]
 def position(i):return next((n for n,p in enumerate(paragraphs) if i['originalText'] and i['originalText'][:20] in p['text']),9999)
 issues.sort(key=lambda i:(-LEVELS.index(i['level']),position(i)))
 rule_results=[dict(id=r['id'],name=r['name'],scope=r['scope'],status=judgments[r['id']]['status'],basis=judgments[r['id']]['basis'],initialStatus=initial[r['id']]['status']) for r in rules]
 result=dict(reviewScope=scope,issues=issues,passed=[r['name'] for r in rule_results if r['status']=='passed'],maxLevel=max(['none']+[i['level'] for i in issues],key=LEVELS.index),
             ruleResults=rule_results,changes=changes,reviewKey=key,sourceHash=source,conditions=conditions)
 if ai_error:result['aiError']=ai_error
 if method:result['extractMethod']=method
 return result

def save_review(conn,result,title,trigger,user_id,contract_id=None,file_id=None):
 incomplete=result.get('aiError') or any(r['status']=='unconfirmed' for r in result['ruleResults'])
 ident=put(conn,'ReviewRecord',dict(contractId=contract_id,fileId=file_id,title=title,trigger=trigger,maxLevel=result['maxLevel'],status='failed' if incomplete else 'done',createdBy=user_id,summaryJson=json.dumps(dict(reviewScope=result['reviewScope'],conditions=result['conditions'],sourceHash=result['sourceHash'],reviewKey=result['reviewKey'],changes=result['changes'],passed=result['passed'],timings=result.get('timings'),ruleResults=result['ruleResults'],aiError=result.get('aiError'),method=result.get('extractMethod')),ensure_ascii=False)))
 for issue in result['issues']:put(conn,'ReviewIssue',dict(issue,recordId=ident,selected=True))
 if contract_id:
  c=get(conn,'Contract',contract_id);level=max(c['maxRiskLevel'],result['maxLevel'],key=LEVELS.index)
  conn.execute(update(tables['Contract']).where(tables['Contract'].c.id==contract_id).values(maxRiskLevel=level))
 log(conn,user_id,'AI审核完成','contract' if contract_id else 'review',contract_id or ident,dict(recordId=ident,maxLevel=result['maxLevel'],issues=len(result['issues']),aiError=result.get('aiError')))
 return get(conn,'ReviewRecord',ident)

def customer_note(issues):
 picked=[i for i in issues if i['selected']]
 if not picked:return '您好,贵司的合同我们已审阅,暂无需修改的内容。'
 grouped={}
 for issue in picked:
  advice=(issue.get('suggestion') or issue['problem']).strip()
  refs=grouped.setdefault(advice,[])
  for ref in (issue.get('clauseRef') or '').split('、'):
   ref=ref.strip()
   if ref and ref not in refs:refs.append(ref)
 lines=[]
 for n,(advice,refs) in enumerate(grouped.items(),1):
  prefix='、'.join(refs)+':' if refs else ''
  lines.append(f'{n}. '+prefix+advice.removesuffix('。')+';')
 return f'您好,贵司的合同我们已审阅,建议修改以下 {len(grouped)} 处:\n'+'\n'.join(lines)+'\n如无异议,我们将按以上内容修改后重新发您确认。'
