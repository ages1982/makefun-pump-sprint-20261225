"""Draft: buy any young coin with rising price, sell on stop/take."""
import sys, json
hello=None; coins={}; bought=set(); seq=0
for line in sys.stdin:
    line=line.strip()
    if not line: continue
    try: msg=json.loads(line)
    except ValueError: continue
    if msg.get("type")=="hello": hello=msg; continue
    if msg.get("type")!="batch" or hello is None: continue
    slot=msg["slot"]; orders=[]
    for e in msg.get("events",[]):
        m=e.get("mint")
        if not m: continue
        c=coins.setdefault(m,{"born":slot,"p0":None,"price":None,"liq":0})
        vq=int(e.get("virtual_quote_reserves") or e.get("virtual_sol_reserves") or 0)
        vt=int(e.get("virtual_token_reserves") or 0)
        if vq and vt:
            c["price"]=vq/vt
            if c["p0"] is None: c["p0"]=c["price"]
        c["liq"]=int(e.get("real_quote_reserves") or e.get("real_sol_reserves") or c["liq"])
    pos={p["mint"]:p for p in msg.get("account",{}).get("positions",[])}
    for mint,p in pos.items():
        c=coins.get(mint)
        if not c or not c["price"]: continue
        ratio=int(p["token_amount"])*c["price"]/max(int(p["cost_lamports"]),1)
        if ratio<=0.92 or ratio>=1.5:
            seq+=1; orders.append({"side":"sell","mint":mint,"token_amount":str(p["token_amount"]),"max_slippage_bps":2500,"client_id":"o%d"%seq})
    cash=int(msg.get("account",{}).get("cash_lamports",0))
    for mint,c in coins.items():
        if mint in bought or mint in pos or not c["price"] or not c["p0"]: continue
        if slot-c["born"]>500 or c["price"]/c["p0"]<1.3: continue
        stake=min(250_000_000, c["liq"]*int(hello["caps"]["max_order_bps_of_real_reserve"])//10000*9//10)
        if stake<25_000_000 or cash<stake: continue
        seq+=1; orders.append({"side":"buy","mint":mint,"quote_lamports":str(stake),"max_slippage_bps":1000,"client_id":"o%d"%seq})
        bought.add(mint); cash-=stake
        if len(orders)>=2: break
    sys.stdout.write(json.dumps({"type":"reply","seq":msg["seq"],"orders":orders})+"\n"); sys.stdout.flush()
