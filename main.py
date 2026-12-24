"""Dec 24 Alpha: Selective Flow, Small Stakes, Fast Exits.

Deterministic paper-trading bot for make.fun pumpfun-replay/v2:
one hello line, then one batch per slot, orders answered per slot.
Paper money only: no wallet, no network, no randomness, no clock,
so the same stream always produces byte-identical orders.

Why this shape: in this sprint most scored entries so far finished
below zero, so capital preservation beats chasing every launch.
- Small fixed stake (0.12 SOL) so one bad coin cannot sink the run,
  while still clearing the 0.01 SOL round-trip guardrail per coin.
- Entries only on young coins with broad organic demand: at least
  ten distinct non-creator buyers, buy flow at least 3 SOL and at
  least five times sell flow, recent flow still buy-dominated,
  creator has not sold, price up 1.5x-3x from creation (momentum
  confirmed, not yet parabolic), real reserve deep enough that the
  stake fits under the size cap.
- Fast mechanical exits: 6% hard stop, 40% take-profit,
  trailing stop armed at +18% giving back 7%, creator-sell
  or liquidity-collapse exit, stale/time caps, full flatten late in
  the 6h window so paper gains are locked, not ridden back down.
- Filters relax in steps only if too few coins have traded, so the
  20-coin guardrail stays reachable without loosening early quality.
Revision: exits tightened (6% stop, 40% take, trail armed +18% giving
back 7%) after reviewing this sprint scored entries: most finished
negative, so cutting losers faster and banking gains earlier matters
more than riding for a larger move.
"""
import sys, json, math
from collections import deque

SOL = 1_000_000_000
STAKE = 120_000_000          # 0.12 SOL paper stake per coin
MIN_BUY = 20_000_000
STOP = 0.06
TAKE = 0.4
TRAIL_ARM = 0.18
TRAIL_GIVE = 0.07
TIME_CAP = 700               # slots held at most
MAX_AGE = 350                # only coins this young may be entered
BUY_SLIP = 800
SELL_SLIP = 2000
NO_BUY_AFTER = 42000         # elapsed slots
FLATTEN_AFTER = 50000        # elapsed slots; sell everything left

hello = None
coins = {}
bought = set()
pending = {}
entry_slot = {}
peak = {}
entry_liq = {}
first_slot = None
seq_no = 0


def fresh(slot, creator):
    return {"born": slot, "creator": creator, "p0": None, "price": None,
            "liq": 0, "buy_sol": 0, "sell_sol": 0, "buys": 0, "sells": 0,
            "buyers": set(), "creator_sold": False, "complete": False,
            "last": slot, "recent": deque(maxlen=24)}


def price_of(e):
    vq = int(e.get("virtual_quote_reserves") or e.get("virtual_sol_reserves") or 0)
    vt = int(e.get("virtual_token_reserves") or 0)
    return vq / vt if vq and vt else None


def on_event(e, slot):
    mint = e.get("mint")
    if not mint:
        return
    kind = e.get("event")
    if kind == "CreateEvent":
        c = coins.setdefault(mint, fresh(slot, e.get("creator") or e.get("user")))
        c["born"] = slot
        c["creator"] = e.get("creator") or e.get("user")
        p = price_of(e)
        if p:
            c["p0"] = c["price"] = p
        return
    c = coins.get(mint)
    if c is None:
        c = coins[mint] = fresh(slot, e.get("creator"))
    if kind == "CompleteEvent":
        c["complete"] = True
        return
    if kind != "TradeEvent":
        return
    p = price_of(e)
    if p:
        c["price"] = p
        if c["p0"] is None:
            c["p0"] = p
    c["liq"] = int(e.get("real_quote_reserves") or e.get("real_sol_reserves") or c["liq"])
    amt = int(e.get("sol_amount") or e.get("quote_amount") or 0)
    user = e.get("user")
    c["last"] = slot
    c["recent"].append(amt if e.get("is_buy") else -amt)
    if e.get("is_buy"):
        c["buy_sol"] += amt
        c["buys"] += 1
        if user != c["creator"] and len(c["buyers"]) < 80:
            c["buyers"].add(user)
    else:
        c["sell_sol"] += amt
        c["sells"] += 1
        if user == c["creator"]:
            c["creator_sold"] = True


def decide(batch):
    global first_slot, seq_no
    slot = batch["slot"]
    if first_slot is None:
        first_slot = slot
    elapsed = slot - first_slot
    for e in batch.get("events", []):
        on_event(e, slot)
    for m in batch.get("marks", []):
        c = coins.get(m["mint"])
        if c is not None:
            p = price_of(m)
            if p:
                c["price"] = p
            c["liq"] = int(m["real_quote_reserves"])
    for f in batch.get("fills", []):
        pending.pop(f["client_id"], None)
        if f["status"] == "filled" and f["side"] == "buy":
            entry_slot[f["mint"]] = slot
            c = coins.get(f["mint"])
            entry_liq[f["mint"]] = c["liq"] if c else 0
            peak[f["mint"]] = 1.0
    account = batch.get("account", {})
    cash = int(account.get("cash_lamports", 0))
    positions = {p["mint"]: p for p in account.get("positions", [])}
    caps = hello["caps"]
    fees = hello["fees"]
    tx_fee = int(fees["base_fee_lamports"]) + int(fees["priority_fee_lamports"])
    orders = []

    def add(order):
        global seq_no
        if len(orders) >= caps["max_orders_per_batch"]:
            return False
        seq_no += 1
        order["client_id"] = "o%d" % seq_no
        orders.append(order)
        pending[order["client_id"]] = (order["mint"], order["side"], slot,
                                        int(order.get("quote_lamports", 0)))
        return True

    # Exits first: free capital before considering new entries.
    for mint in sorted(positions):
        pos = positions[mint]
        tokens = int(pos["token_amount"])
        cost = int(pos["cost_lamports"])
        c = coins.get(mint)
        if tokens <= 0 or cost <= 0 or c is None or not c["price"]:
            continue
        ratio = tokens * c["price"] / cost
        peak[mint] = max(peak.get(mint, 1.0), ratio)
        age = slot - entry_slot.get(mint, slot)
        reason = None
        if elapsed > FLATTEN_AFTER:
            reason = "flatten"
        elif ratio <= 1 - STOP:
            reason = "stop"
        elif ratio >= 1 + TAKE:
            reason = "take"
        elif peak[mint] >= 1 + TRAIL_ARM and ratio <= peak[mint] * (1 - TRAIL_GIVE):
            reason = "trail"
        elif c["creator_sold"]:
            reason = "creator sold"
        elif entry_liq.get(mint) and c["liq"] < 0.35 * entry_liq[mint]:
            reason = "liquidity gone"
        elif age > TIME_CAP or slot - c["last"] > 900:
            reason = "time"
        if reason and not any(p[0] == mint and p[1] == "sell" for p in pending.values()):
            add({"side": "sell", "mint": mint, "token_amount": str(tokens),
                 "max_slippage_bps": SELL_SLIP})

    if elapsed > NO_BUY_AFTER:
        return orders
    relax = 0
    if elapsed > 10000 and len(bought) < 8:
        relax = 1
    if elapsed > 22000 and len(bought) < 16:
        relax = 2
    if elapsed > 34000 and len(bought) < 20:
        relax = 3
    need_buyers = (10, 7, 5, 4)[relax]
    need_buy_sol = (3.0, 1.8, 1.0, 0.6)[relax] * SOL
    need_up = (1.5, 1.3, 1.15, 1.05)[relax]
    max_sell_ratio = (0.20, 0.25, 0.30, 0.35)[relax]
    committed = len(positions) + sum(1 for p in pending.values() if p[1] == "buy")
    reserved = sum(p[3] + tx_fee for p in pending.values() if p[1] == "buy")
    free = cash - reserved
    cap_bps = caps["max_order_bps_of_real_reserve"]
    scored = []
    for mint, c in coins.items():
        if mint in bought or mint in positions or c["complete"] or c["creator_sold"]:
            continue
        age = slot - c["born"]
        if age < 5 or age > MAX_AGE or not c["price"] or not c["p0"]:
            continue
        if len(c["buyers"]) < need_buyers or c["buys"] < need_buyers + 4:
            continue
        if c["buy_sol"] < need_buy_sol or c["sell_sol"] > max_sell_ratio * c["buy_sol"]:
            continue
        up = c["price"] / c["p0"]
        if up < need_up or up > 3.0:
            continue
        rb = sum(x for x in c["recent"] if x > 0)
        rs = -sum(x for x in c["recent"] if x < 0)
        if rs > 0.25 * max(rb, 1):
            continue
        size_cap = c["liq"] * cap_bps // 10000
        stake = min(STAKE, size_cap * 9 // 10)
        if stake < MIN_BUY:
            continue
        score = (math.log1p(c["buy_sol"] / SOL) + 0.3 * len(c["buyers"])
                 + 1.2 * math.log(up)
                 + 0.5 * math.log1p(max(rb - rs, 0) / SOL))
        scored.append((-score, mint, stake))
    scored.sort()
    buys_now = 0
    for _neg, mint, stake in scored:
        if buys_now >= 2 or committed >= caps["max_open_positions"]:
            break
        if free < stake + tx_fee:
            break
        if add({"side": "buy", "mint": mint, "quote_lamports": str(stake),
                "max_slippage_bps": BUY_SLIP}):
            bought.add(mint)
            committed += 1
            free -= stake + tx_fee
            buys_now += 1

    if slot % 500 == 0:
        for m in [m for m, c in coins.items()
                  if m not in positions and slot - c["born"] > 5000]:
            del coins[m]
        for cid in [cid for cid, p in pending.items() if slot - p[2] > 40]:
            del pending[cid]
    return orders


def main_loop():
    global hello
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        kind = msg.get("type")
        if kind == "hello":
            hello = msg
        elif kind == "batch" and hello is not None:
            orders = decide(msg)
            out.write(json.dumps({"type": "reply", "seq": msg["seq"],
                                  "orders": orders}, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            break


if __name__ == "__main__":
    main_loop()
