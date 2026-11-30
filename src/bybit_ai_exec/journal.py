"""SQLite trade journal; excludes credentials and raw exchange payloads."""
import sqlite3
from datetime import datetime,timezone
SCHEMA="""CREATE TABLE IF NOT EXISTS trades (
id INTEGER PRIMARY KEY, opened_utc TEXT NOT NULL, closed_utc TEXT, symbol TEXT NOT NULL,
category TEXT NOT NULL, side TEXT NOT NULL, qty TEXT NOT NULL, entry TEXT NOT NULL, exit TEXT,
stop TEXT NOT NULL, target TEXT NOT NULL, risk_usd REAL NOT NULL, r_multiple REAL, pnl_usd REAL,
reason TEXT, mistake_tag TEXT, notes TEXT, order_link_id TEXT UNIQUE,
mae_r REAL, mfe_r REAL)"""
class Journal:
    def __init__(self,path="trades.db"):
        self.path=str(path)
        with self._db() as db:
            db.execute(SCHEMA)
            columns={row[1] for row in db.execute("PRAGMA table_info(trades)")}
            if "order_link_id" not in columns: db.execute("ALTER TABLE trades ADD COLUMN order_link_id TEXT")
            # MAE/MFE in R: the objective requires them per ticket, and they are
            # the only way to answer "were the winners ever underwater?".
            if "mae_r" not in columns: db.execute("ALTER TABLE trades ADD COLUMN mae_r REAL")
            if "mfe_r" not in columns: db.execute("ALTER TABLE trades ADD COLUMN mfe_r REAL")
            # Realised cost per ticket. R3 requires "cost paid" per ticket, and
            # without these columns the report can only estimate it from the
            # fee schedule rather than record what was actually charged.
            if "fee_usd" not in columns: db.execute("ALTER TABLE trades ADD COLUMN fee_usd REAL")
            if "slippage_usd" not in columns: db.execute("ALTER TABLE trades ADD COLUMN slippage_usd REAL")
            if "funding_usd" not in columns: db.execute("ALTER TABLE trades ADD COLUMN funding_usd REAL")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_trades_order_link_id ON trades(order_link_id) WHERE order_link_id IS NOT NULL")
    def _db(self): return sqlite3.connect(self.path)
    def open_trade(self,*,symbol,category,side,qty,entry,stop,target,risk_usd,reason="",notes="",order_link_id=None):
        now=datetime.now(timezone.utc).isoformat()
        with self._db() as db:
            cur=db.execute("INSERT INTO trades(opened_utc,symbol,category,side,qty,entry,stop,target,risk_usd,reason,notes,order_link_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                           (now,symbol,category,side,str(qty),str(entry),str(stop),str(target),float(risk_usd),reason,notes,order_link_id))
            return cur.lastrowid
    def get_by_order_link_id(self,order_link_id):
        with self._db() as db:
            row=db.execute("SELECT * FROM trades WHERE order_link_id=?",(order_link_id,)).fetchone()
        return row
    def get_order_by_link_id(self,order_link_id):
        return self.get_by_order_link_id(order_link_id)
    def get_trade(self,trade_id):
        with self._db() as db:
            db.row_factory=sqlite3.Row
            row=db.execute("SELECT * FROM trades WHERE id=?",(trade_id,)).fetchone()
        return dict(row) if row else None
    def get_trade_by_order_link_id(self,order_link_id):
        with self._db() as db:
            db.row_factory=sqlite3.Row
            row=db.execute("SELECT * FROM trades WHERE order_link_id=?",(order_link_id,)).fetchone()
        return dict(row) if row else None
    def close_trade(self,trade_id,*,exit,pnl_usd,reason="",mistake_tag="",notes="",
                    mae_r=None,mfe_r=None,fee_usd=None,slippage_usd=None,funding_usd=None):
        with self._db() as db:
            row=db.execute("SELECT risk_usd FROM trades WHERE id=? AND closed_utc IS NULL",(trade_id,)).fetchone()
            if row is None: raise ValueError("open trade not found")
            risk=row[0]
            db.execute("UPDATE trades SET closed_utc=?,exit=?,pnl_usd=?,r_multiple=?,reason=?,mistake_tag=?,notes=?,mae_r=?,mfe_r=?,fee_usd=?,slippage_usd=?,funding_usd=? WHERE id=?",
                       (datetime.now(timezone.utc).isoformat(),str(exit),float(pnl_usd),float(pnl_usd)/risk if risk else None,reason,mistake_tag,notes,
                        None if mae_r is None else float(mae_r),None if mfe_r is None else float(mfe_r),
                        None if fee_usd is None else float(fee_usd),
                        None if slippage_usd is None else float(slippage_usd),
                        None if funding_usd is None else float(funding_usd),trade_id))
    def metrics(self):
        # Ordered by close time, not insertion id: an equity curve is a function
        # of when trades closed, and trades can close out of insertion order.
        with self._db() as db: rows=db.execute("SELECT pnl_usd,r_multiple,closed_utc FROM trades WHERE closed_utc IS NOT NULL ORDER BY closed_utc,id").fetchall()
        pnls=[float(r[0]) for r in rows]; rs=[float(r[1]) for r in rows if r[1] is not None]
        wins=sum(x>0 for x in pnls); equity=peak=drawdown=0.0
        for pnl in pnls: equity+=pnl; peak=max(peak,equity); drawdown=max(drawdown,peak-equity)
        losses=0
        last_loss_time=None
        for row in reversed(rows):
            if float(row[0])<0:
                losses+=1
                if last_loss_time is None: last_loss_time=row[2]
            else: break
        return {"trades":len(pnls),"win_rate":wins/len(pnls) if pnls else 0.0,
                "expectancy_usd":sum(pnls)/len(pnls) if pnls else 0.0,"max_drawdown_usd":drawdown,
                "avg_r":sum(rs)/len(rs) if rs else 0.0,"consecutive_losses":losses,
                "consecutive_loss_last_utc":last_loss_time}
