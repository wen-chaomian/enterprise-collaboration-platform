"""Explicit one-time file import. Keeps originals; validates existing database bytes."""
import hashlib,json
from pathlib import Path
from sqlalchemy import text,select
from modules.contracts.storage import engine_for,assets,tables
from modules.contracts.files import Store

def migrate(url,root):
 engine=engine_for(url);store=Store(root);report=[]
 try:
  with engine.begin() as c:
   schemas=[c.execute(text('SELECT current_schema()')).scalar_one()]+[r[0] for r in c.execute(text("SELECT nspname FROM pg_namespace WHERE nspname ~ '^contract_user_[0-9]+$'"))]
   for schema in schemas:
    c.execution_options(schema_translate_map={'contract_private':schema})
    refs=set()
    for model,key in [('CompanySeal','imagePath'),('ContractTemplateVersion','filePath'),('ContractFile','storagePath')]:
     refs.update(x for x in c.execute(select(tables[model].c[key])).scalars() if x)
    for name in refs:
     data=store.path(name).read_bytes()
     found=c.execute(select(assets.c.path).where(assets.c.path==name)).scalar()
     if found is None:store.put(c,name,data)
     assert store.read(c,name)==data
    report.append({'schema':schema,'files':len(refs),'verified':True})
 finally:engine.dispose()
 return report

if __name__=='__main__':
 import os,argparse
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args()
 print(json.dumps(migrate(os.environ['PLATFORM_DATABASE_URL'],a.root)))
