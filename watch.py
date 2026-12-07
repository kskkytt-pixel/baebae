"""USDT(TRC20) 잔고 변동 감시: 바뀐 지갑이 있으면 텔레그램으로 알림."""
import json, os, time, urllib.request

USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"  # USDT TRC20 컨트랙트
STATE = "state.json"

def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def usdt_balance(addr):
    h = {"accept": "application/json"}
    if os.getenv("TRONGRID_API_KEY"):
        h["TRON-PRO-API-KEY"] = os.environ["TRONGRID_API_KEY"]
    data = get(f"https://api.trongrid.io/v1/accounts/{addr}", h).get("data", [])
    if not data:
        return 0.0  # 아직 활성화 안 된 지갑
    for t in data[0].get("trc20", []):
        if USDT in t:
            return int(t[USDT]) / 1_000_000
    return 0.0

def telegram(text):
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]
    body = json.dumps({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                 body, {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=20)

def main():
    wallets = json.load(open("wallets.json", encoding="utf-8"))
    old = json.load(open(STATE)) if os.path.exists(STATE) else {}
    new, lines = {}, []
    for addr, name in wallets.items():
        try:
            bal = usdt_balance(addr)
        except Exception as e:
            print("조회 실패", addr, e)
            if addr in old: new[addr] = old[addr]
            continue
        new[addr] = bal
        if addr in old and abs(bal - old[addr]) >= 0.01:
            d = bal - old[addr]
            lines.append(f"{'🟢 입금' if d > 0 else '🔴 출금'} {name}\n"
                         f"{d:+,.2f} USDT → 잔고 {bal:,.2f}\n"
                         f"https://tronscan.org/#/address/{addr}")
        time.sleep(0.4)  # 무료 API 속도 제한 배려
    if lines:
        telegram("USDT 잔고 변동\n\n" + "\n\n".join(lines))
    elif not old:
        telegram("USDT 감시 시작: " + ", ".join(f"{wallets[a]} {b:,.2f}" for a, b in new.items()))
    json.dump(new, open(STATE, "w"), indent=1)

if __name__ == "__main__":
    main()
