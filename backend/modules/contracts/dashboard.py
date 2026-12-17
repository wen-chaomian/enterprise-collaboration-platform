"""Original dashboard counts, badges, and reminders (shared service workbench)."""
from collections import Counter
from datetime import datetime,timedelta
from sqlalchemy import select,func,exists,and_,or_
from .storage import tables,now
from .service import rows,dto,date_value,BEIJING

def badges(conn):
 r=tables['ReviewRecord'];d=tables['ReviewDecision'];i=tables['ImportTask']
 review=conn.execute(select(func.count()).select_from(r).where(r.c.status=='done',r.c.trigger!='rule_test',~exists(select(d.c.id).where(d.c.recordId==r.c.id)))).scalar_one()
 imports=conn.execute(select(func.count()).select_from(i).where(i.c.status.in_(['recognized','to_confirm']))).scalar_one()
 return {'review':review,'import':imports}

def dashboard(conn,user,at=None):
 at=(at or now()).astimezone(BEIJING);today=date_value(at.date());month=datetime(at.year,at.month,1,tzinfo=BEIJING);limit=today+timedelta(days=30)
 t=tables['Contract'];r=tables['ReviewRecord'];d=tables['ReviewDecision'];issues=tables['ReviewIssue']
 total=conn.execute(select(func.count()).select_from(t).where(t.c.status!='voided')).scalar_one()
 month_rows=rows(conn,'Contract',t.c.createdAt>=month,t.c.status!='voided')
 expiring=rows(conn,'Contract',t.c.status=='active',t.c.endDate>=today,t.c.endDate<=limit,order=t.c.endDate)
 recent=rows(conn,'Contract',order=t.c.updatedAt.desc(),limit=5)
 drafts=rows(conn,'Contract',t.c.status.in_(['draft','reviewing']),t.c.createdBy==user['id'],order=t.c.updatedAt.desc(),limit=5)
 counts=badges(conn)
 high=rows(conn,'ReviewRecord',r.c.status=='done',r.c.maxLevel=='high',r.c.trigger!='rule_test',~exists(select(d.c.id).where(d.c.recordId==r.c.id)),order=r.c.id.desc(),limit=5)
 todos=[{'type':'high_risk_review','text':(x['title'] or '合同')+' · 审核发现高风险','recordId':x['id']} for x in high]
 todos.extend({'type':'expiring','text':f"{x['partyAName']} · {(x['endDate'].date()-today.date()).days} 天后到期",'contractId':x['id']} for x in expiring[:5])
 if counts['import']:todos.append({'type':'import_pending','text':f"{counts['import']} 份历史合同待确认识别结果"})
 todos.extend({'type':'draft','text':(x['partyAName'] or x['contractNo'])+' 合同草稿未完成','contractId':x['id']} for x in drafts)
 months=[]
 for offset in range(-5,1):
  index=at.year*12+at.month-1+offset;y,m=divmod(index,12);months.append((y,m+1))
 recent6=rows(conn,'Contract',t.c.createdAt>=datetime(*months[0],1,tzinfo=BEIJING))
 local_dates=(row['createdAt'].astimezone(BEIJING) for row in recent6)
 month_counts=Counter((dt.year,dt.month) for dt in local_dates)
 chart=[{'label':str(m)+'月','count':month_counts[y,m]} for y,m in months]
 risk=[]
 for c in rows(conn,'Contract',or_(t.c.maxRiskLevel.in_(['high','mid']),t.c.bossConfirmed==True),order=t.c.updatedAt.desc(),limit=5):
  records=rows(conn,'ReviewRecord',r.c.contractId==c['id'],order=r.c.id.desc(),limit=1);record=records[0] if records else None
  found=rows(conn,'ReviewIssue',issues.c.recordId==record['id']) if record else []
  hi=sum(x['level']=='high' for x in found);mid=sum(x['level']=='mid' for x in found)
  summary='、'.join(x for x in [f'{hi} 项高风险' if hi else '',f'{mid} 项中风险' if mid else ''] if x) or '曾有风险'
  if c['bossConfirmed']:summary+=',客服标记已和BOSS确认'
  risk.append(dict(contractId=c['id'],customer=c['partyAName'],level=c['maxRiskLevel'],recordId=record['id'] if record else None,bossConfirmed=c['bossConfirmed'],summary=summary))
 return dict(stats=dict(total=total,monthNew=len(month_rows),monthAmount=sum(x['totalAmountCents'] for x in month_rows)/100,expiring30=len(expiring),pending=counts['review']+counts['import'],pendingReview=counts['review'],pendingImport=counts['import']),recent=[dto(x,today=at.date()) for x in recent],todos=todos,chart=chart,badges=counts,riskReminders=risk)
