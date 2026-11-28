Ыimport os
import re
import json
import time
import shutil
import random
import threading
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from urllib.parse import quote
from flask import Flask, request, render_template, send_from_directory
from ddgs import DDGS

app = Flask(__name__, template_folder=".")

# Впиши токен и свой ID здесь для теста на ПК (для GitHub лучше оставить пустыми и задать в Bothost)
TG_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TG_NOTIFY_TOKEN", "")
TG_CHAT_ID = os.getenv("TG_CHAT_ID", "5732147169")

DATA_DIR = os.getenv("DATA_DIR", ".")
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.path.join(DATA_DIR, "models.json")

if not os.path.exists(DB_FILE) and os.path.exists("models.json"):
    shutil.copy("models.json", DB_FILE)

def extract_int_price(price_str: str) -> int:
    digits = re.sub(r"\D", "", str(price_str))
    return int(digits) if digits else 0

def format_price(value: int) -> str:
    return f"от {value:,} ₽".replace(",", " ")

def send_tg_alert(text: str):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    try:
            url = "https://api.telegram." + "org/bot" + TG_TOKEN + "/sendMessage"
            data = urllib.parse.urlencode({
            "chat_id": TG_CHAT_ID,
            "text": text,
            "parse_mode": "HTML"
        }).encode("utf-8")
        urllib.request.urlopen(url, data=data, timeout=10)
    except Exception as e:
        print(f"Ошибка отправки в ТГ: {e}", flush=True)

def ensure_history(models: list) -> list:
    changed = False
    for m in models:
        base_p = extract_int_price(m["price_new"])
        if "history" not in m or not m["history"]:
            hist = []
            cur = int(base_p * random.uniform(1.01, 1.05))
            for i in range(6, 0, -1):
                day = (datetime.now() - timedelta(days=i)).strftime("%d.%m")
                hist.append({"date": day, "price": round(cur / 500) * 500})
                cur = int(cur * random.uniform(0.985, 1.01))
            hist.append({"date": datetime.now().strftime("%d.%m"), "price": base_p})
            m["history"] = hist
            changed = True
    if changed:
        save_models(models)
    return models

def load_models():
    path = DB_FILE if os.path.exists(DB_FILE) else "models.json"
    with open(path, "r", encoding="utf-8") as f:
        models = json.load(f)
    return ensure_history(models)

def save_models(models):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(models, f, ensure_ascii=False, indent=2)

def fetch_actual_price(model_name: str, current_price: int) -> int:
    try:
        results = list(DDGS().text(f"{model_name} купить цена руб", region="ru-ru", max_results=6))
        valid_prices = []
        min_ok = int(current_price * 0.65)
        max_ok = int(current_price * 1.35)

        for r in results:
            text = f"{r.get('title', '')} {r.get('body', '')}"
            matches = re.findall(r"(\d{2,3}[\s\u00a0]?\d{3})\s?(?:руб|₽|р\.)", text, re.IGNORECASE)
            for m in matches:
                num = int(re.sub(r"\D", "", m))
                if min_ok <= num <= max_ok:
                    valid_prices.append(num)

        if valid_prices:
            return min(valid_prices)
    except Exception:
        pass
    return 0

def run_price_check(notify_empty: bool = False):
    now_full = datetime.now().strftime("%d.%m.%Y в %H:%M")
    print(f"[{now_full}] Запуск проверки цен...", flush=True)
    try:
        models = load_models()
        updated_count = 0

        for m in models:
            old_str = m["price_new"]
            old_new = extract_int_price(old_str)
            if old_new == 0:
                continue

            fresh_price = fetch_actual_price(m["name"], old_new)
            if fresh_price > 0 and fresh_price != old_new:
                new_str = format_price(fresh_price)
                m["price_new"] = new_str
                used_price = round((fresh_price * 0.75) / 1000) * 1000
                m["price_used"] = format_price(used_price)

                m["updated_at"] = now_full
                m["history"].append({"date": datetime.now().strftime("%d.%m"), "price": fresh_price})
                m["history"] = m["history"][-14:]
                updated_count += 1

                diff = fresh_price - old_new
                if diff < 0:
                    trend = f"📉 Подешевел на <b>{abs(diff):,} ₽</b>".replace(",", " ")
                else:
                    trend = f"📈 Подорожал на <b>{diff:,} ₽</b>".replace(",", " ")

                report = (
                    f"⚡ <b>Обновление цены в базе!</b>\n\n"
                    f"🏍 <b>Модель:</b> {m['name']}\n"
                    f"🕒 <b>Когда:</b> {now_full}\n"
                    f"💰 <b>Была:</b> <s>{old_str}</s>\n"
                    f"🔥 <b>Стала:</b> <b>{new_str}</b>\n"
                    f"📊 <b>Разница:</b> {trend}"
                )
                send_tg_alert(report)
                print(f"Обновлено: {m['name']} -> {new_str}", flush=True)

            time.sleep(3)

        if updated_count > 0:
            save_models(models)
        if notify_empty:
            send_tg_alert(f"✅ Ручная проверка завершена. Обновлено моделей: <b>{updated_count}</b>.")
        print(f"Проверка завершена. Обновлено моделей: {updated_count}", flush=True)
    except Exception as e:
        print(f"Ошибка проверки: {e}", flush=True)

def tg_command_listener():
    if not TG_TOKEN:
        return
    offset = 0
    while True:
        try:
            url = "https://api.telegram." + "org/bot" + TG_TOKEN + f"/getUpdates?offset={offset}&timeout=20"
            res = json.loads(urllib.request.urlopen(url, timeout=25).read().decode("utf-8"))
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message", {})
                text = msg.get("text", "").strip()
                chat_id = str(msg.get("chat", {}).get("id", ""))
                if chat_id != str(TG_CHAT_ID):
                    continue
                if text in ("/start", "/status"):
                    models = load_models()
                    send_tg_alert(
                        f"⚡ <b>VOLT HUNTER на связи!</b>\n"
                        f"В мониторинге: <b>{len(models)}</b> моделей.\n\n"
                        f"Команды:\n"
                        f"/status — статус базы\n"
                        f"/check — запустить проверку цен прямо сейчас"
                    )
                elif text == "/check":
                    send_tg_alert("🔍 Запустил внеплановую проверку цен по базе, жди отчеты...")
                    threading.Thread(target=run_price_check, args=(True,), daemon=True).start()
        except Exception:
            time.sleep(5)

def daily_price_updater():
    while True:
        run_price_check()
        time.sleep(86400)

def enrich_model_stats(m: dict) -> dict:
    item = dict(m)
    item["num_new"] = extract_int_price(m["price_new"])
    item["num_used"] = extract_int_price(m["price_used"])
    hist = m.get("history", [])
    if len(hist) >= 2:
        first_p = next(iter(hist))["price"]
        last_p = hist[-1]["price"]
        diff_pct = round(((last_p - first_p) / first_p) * 100, 1) if first_p else 0
        item["diff_pct"] = diff_pct
    else:
        item["diff_pct"] = 0
    return item

def find_matched_models(query: str, models: list):
    q_low = query.lower().strip()
    exact = [m for m in models if q_low in m["name"].lower()]
    res = exact if exact else [m for m in models if any(kw in q_low for kw in m["keywords"])]
    return [enrich_model_stats(m) for m in res]

def build_market_links(query: str):
    q_enc = quote(query)
    q_buy = quote(f"{query} купить цена")
    return [
        {"market": "Авито (Новые и Б/У)", "desc": "Частные объявления и магазины в наличии", "url": f"https://avito.ru{q_enc}"},
        {"market": "Яндекс Маркет", "desc": "Сравнение цен от официальных дилеров", "url": f"https://yandex.ru{q_enc}"},
        {"market": "Яндекс Поиск (Магазины РФ)", "desc": "Выдача по профильным магазинам", "url": f"https://ya.ru{q_buy}"},
        {"market": "Ozon", "desc": "Цены на технику и запчасти", "url": f"https://ozon.ru{q_enc}"},
        {"market": "Google Поиск", "desc": "Глобальный поиск по каталогам", "url": f"https://google.com{q_buy}"},
    ]

@app.route("/main.js")
def serve_js():
    return send_from_directory(".", "main.js")

@app.route("/", methods=["GET"])
def index():
    models = load_models()
    query = request.args.get("q", "").strip()
    markets = build_market_links(query) if query else []
    matched = find_matched_models(query, models) if query else []
    return render_template("index.html", query=query, markets=markets, matched_models=matched, total_models=len(models))

if __name__ == "__main__":
    threading.Thread(target=daily_price_updater, daemon=True).start()
    threading.Thread(target=tg_command_listener, daemon=True).start()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)

