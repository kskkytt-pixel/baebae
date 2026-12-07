"""USDT(TRC20) 잔고 변동 감시: 바뀐 지갑이 있으면 텔레그램으로 알림."""
import json, os, sys, time, urllib.error, urllib.request

USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"  # USDT TRC20 컨트랙트
STATE = "state.json"
DELAY = 0.5 if os.getenv("TRONGRID_API_KEY") else 1.5  # 조회 사이 대기(초)

def get(url, headers):
    for wait in (3, 6, 12, 24, None):  # 429(요청 과다)면 기다렸다 다시 시도
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)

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
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"].strip(), os.environ["TELEGRAM_CHAT_ID"].strip()
    body = json.dumps({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                 body, {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20)
    except urllib.error.HTTPError as e:
        print("텔레그램 전송 실패:", e.code, e.read().decode(errors="replace"))
        if e.code == 403:
            print("→ 봇에게 /start 를 보냈는지, TELEGRAM_CHAT_ID 가 맞는지 확인하세요.")
        elif e.code in (401, 404):
            print("→ TELEGRAM_BOT_TOKEN 이 맞는지 확인하세요.")
        elif e.code == 400:
            print("→ TELEGRAM_CHAT_ID 가 맞는지 확인하세요.")
        sys.exit(1)  # 상태를 저장하지 않아 다음 실행 때 다시 알림을 시도

def main():
    wallets = json.load(open("wallets.json", encoding="utf-8"))
    old = json.load(open(STATE)) if os.path.exists(STATE) else {}
    new, lines, failed = {}, [], []
    for addr, name in wallets.items():
        try:
            bal = usdt_balance(addr)
        except Exception as e:
            print("조회 실패", name, addr, e)
            failed.append(name)
            if addr in old:
                new[addr] = old[addr]  # 실패한 지갑은 이전 값을 유지
            time.sleep(DELAY)
            continue
        new[addr] = bal
        if addr in old and abs(bal - old[addr]) >= 0.01:
            d = bal - old[addr]
            lines.append(f"{'🟢 입금' if d > 0 else '🔴 출금'} {name}\n"
                         f"{d:+,.2f} USDT → 잔고 {bal:,.2f}\n"
                         f"https://tronscan.org/#/address/{addr}")
        time.sleep(DELAY)
    print(f"조회 성공 {len(wallets) - len(failed)}개, 실패 {len(failed)}개")
    if lines:
        telegram("USDT 잔고 변동\n\n" + "\n\n".join(lines))
    elif not old and new:
        ok = [f"{wallets[a]} {b:,.2f}" for a, b in new.items()]
        telegram("USDT 감시 시작\n" + "\n".join(ok) +
                 (f"\n\n(조회 실패, 다음에 다시 시도: {', '.join(failed)})" if failed else ""))
    json.dump(new, open(STATE, "w"), indent=1)
    if len(failed) == len(wallets):
        sys.exit("모든 지갑 조회 실패")

if __name__ == "__main__":
    main()

