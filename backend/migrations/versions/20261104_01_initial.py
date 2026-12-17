"""Baseline of the existing 56-table business schema; no business data seeded."""
import json
from pathlib import Path
from alembic import op
import sqlalchemy as sa
revision = "20261104_01"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    schema = json.loads((Path(__file__).parents[1]/"sqlite_baseline.json").read_text())
    for name, info in schema.items():
        columns=[]
        primary=[c["name"] for c in sorted(info["columns"],key=lambda c:c["pk"]) if c["pk"]]
        for c in info["columns"]:
            typ=c["type"].upper()
            datatype=sa.BigInteger() if "INT" in typ else sa.Double() if typ in ("REAL","FLOAT","DOUBLE") else sa.Text()
            args=[]
            # SQLite INTEGER PRIMARY KEY allocated user IDs automatically.
            if name=="users" and c["name"]=="id": args.append(sa.Identity())
            default=c["dflt_value"]
            columns.append(sa.Column(c["name"],datatype,*args,nullable=not(c["notnull"] or c["pk"]),server_default=sa.text(default) if default is not None else None))
        columns.append(sa.Column('_insertion_order',sa.BigInteger(),sa.Identity(),nullable=False))
        if primary: columns.append(sa.PrimaryKeyConstraint(*primary))
        for ix in info["indexes"]:
            if ix["origin"]=="u": columns.append(sa.UniqueConstraint(*(c["name"] for c in ix["columns"])))
        op.create_table(name,*columns)
    for info in schema.values():
        for ix in info["indexes"]:
            if ix["sql"]: op.execute(ix["sql"])

def downgrade():
    raise RuntimeError("Destructive downgrade disabled; restore the verified pre-migration backup instead")
