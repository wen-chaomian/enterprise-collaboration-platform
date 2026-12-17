"""Explicit additive migration command. Requires an already-running target database."""
import os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))

def main():
    url=os.environ.get('PLATFORM_DATABASE_URL','').strip()
    if not url:raise SystemExit('请设置 PLATFORM_DATABASE_URL；不会自动选择或启动数据库')
    from core.bootstrap import upgrade_database
    upgrade_database(url)
    print('数据库迁移完成')
if __name__=='__main__':main()
