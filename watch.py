"""USDT(TRC20) 입출금 감시: 감시 지갑에 USDT 이동이 생기면 텔레그램으로 알림.
잔고만 비교하면 30분 사이에 들어왔다 나간 돈은 놓치므로, 거래 내역을 하나하나 확인한다."""
import json, os, sys, time, urllib.error, urllib.request

USDT = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"  # USDT TRC20 컨트랙트
STATE = "state.json"
DELAY = 0.5 if os.getenv("TRONGRID_API_KEY") else 1.5  # 조회 사이 대기(초)
HEADERS = {"accept": "application/json"}
if os.getenv("TRONGRID_API_KEY"):
    HEADERS["TRON-PRO-API-KEY"] = os.environ["TRONGRID_API_KEY"].strip()

def get(url):
    for wait in (3, 6, 12, 24, None):  # 429(요청 과다)면 기다렸다 다시 시도
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)

def transfers_since(addr, since_ms):
    """since_ms 이후의 USDT 이동 목록(오래된 것부터)."""
    url = (f"https://api.trongrid.io/v1/accounts/{addr}/transactions/trc20"
           f"?contract_address={USDT}&only_confirmed=true&limit=200&order_by=block_timestamp,asc"
           f"&min_timestamp={since_ms + 1}")
    out = []
    while url:
        page = get(url)
        out += page.get("data", [])
        url = page.get("meta", {}).get("links", {}).get("next")
        if url:
            time.sleep(DELAY)
    return [t for t in out if t["block_timestamp"] > since_ms]

def usdt_balance(addr):
    data = get(f"https://api.trongrid.io/v1/accounts/{addr}").get("data", [])
    for t in (data[0].get("trc20", []) if data else []):
        if USDT in t:
            return int(t[USDT]) / 1_000_000
    return 0.0

def telegram(text):
    token, chat = os.environ["TELEGRAM_BOT_TOKEN"].strip(), os.environ["TELEGRAM_CHAT_ID"].strip()
    for i in range(0, len(text), 3800):  # 텔레그램 길이 제한
        body = json.dumps({"chat_id": chat, "text": text[i:i + 3800],
                           "disable_web_page_preview": True}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                     body, {"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=20)
        except urllib.error.HTTPError as e:
            print("텔레그램 전송 실패:", e.code, e.read().decode(errors="replace"))
            print("→ 403: 봇에게 /start 를 보냈는지, CHAT_ID 확인 / 401·404: 토큰 확인 / 400: CHAT_ID 확인")
            sys.exit(1)  # 상태를 저장하지 않아 다음 실행 때 다시 알림을 시도

def main():
    names = json.load(open("wallets.json", encoding="utf-8"))
    SKIP = "(감시안함)"  # 이름 끝에 이게 붙은 지갑은 감시하지 않고, 알림에 이름만 표시
    labels = {a: n.replace(SKIP, "").strip() for a, n in names.items()}
    wallets = {a: labels[a] for a, n in names.items() if not n.strip().endswith(SKIP)}
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    # 예전 형식(잔고 숫자)이면 새 형식으로 다시 시작
    if any(not isinstance(v, dict) for v in state.values()):
        state = {}
    now_ms = int(time.time() * 1000)
    new, msgs, failed, started = {}, [], [], []
    for addr, name in wallets.items():
        prev = state.get(addr)
        try:
            if prev is None:  # 처음 보는 지갑: 지금 시점부터 감시
                new[addr] = {"ts": now_ms}
                started.append(name)
                time.sleep(DELAY)
                continue
            txs = transfers_since(addr, prev["ts"])
            bal = usdt_balance(addr) if txs else None
        except Exception as e:
            print("조회 실패", name, addr, e)
            failed.append(name)
            if prev:
                new[addr] = prev
            time.sleep(DELAY)
            continue
        last = prev["ts"]
        for t in txs:
            amt = int(t["value"]) / 10 ** int(t["token_info"].get("decimals", 6))
            incoming = t["to"] == addr
            other = t["from"] if incoming else t["to"]
            other_name = labels.get(other, other[:6] + "…" + other[-4:])
            when = time.strftime("%m/%d %H:%M", time.gmtime(t["block_timestamp"] / 1000 + 9 * 3600))
            msgs.append(f"{'🟢 입금' if incoming else '🔴 출금'} {name}  {amt:,.2f} USDT\n"
                        f"{'보낸 곳' if incoming else '받는 곳'}: {other_name}\n"
                        f"{when} (한국시간)\n"
                        f"https://tronscan.org/#/transaction/{t['transaction_id']}")
            last = max(last, t["block_timestamp"])
        if txs:
            msgs.append(f"   └ {name} 현재 잔고 {bal:,.2f} USDT")
        new[addr] = {"ts": last}
        time.sleep(DELAY)
    print(f"조회 성공 {len(wallets) - len(failed)}개, 실패 {len(failed)}개, 새 이동 {sum(m.startswith(('🟢', '🔴')) for m in msgs)}건")
    if msgs:
        telegram("USDT 이동 알림\n\n" + "\n\n".join(msgs))
    if started:
        telegram("USDT 감시 시작 (지금부터의 입출금을 알려드려요)\n" + ", ".join(started))
    json.dump(new, open(STATE, "w"), indent=1)
    if len(failed) == len(wallets):
        sys.exit("모든 지갑 조회 실패")

if __name__ == "__main__":
    main()
