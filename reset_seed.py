# Returns the data to the initial state: runs seed.sql (TRUNCATE + INSERT) in one transaction.
# Same as: psql -h localhost -U catalog_app -d <db> -v ON_ERROR_STOP=1 -f seed.sql
from pathlib import Path

from db import engine

sql = Path(__file__).with_name("seed.sql").read_text(encoding="utf-8")
with engine.begin() as conn:
    conn.exec_driver_sql(sql)
print("seed.sql applied: data is back to the initial state")
