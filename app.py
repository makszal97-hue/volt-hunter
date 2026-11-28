import os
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
        data = urllib.parse.urlencode({"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"}).encode("utf-8")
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
HTML_PAGE = """<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>VOLT HUNTER // Мониторинг цен на электромото</title>
    <style>
        :root { --bg: #0b0b0f; --card: #14141d; --border: #252536; --accent: #8b5cf6; --text: #f3f4f6; --muted: #9ca3af; --green: #10b981; --red: #ef4444; }
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Segoe UI', system-ui, sans-serif; }
        body { background: var(--bg); color: var(--text); min-height: 100vh; padding: 20px; display: flex; flex-direction: column; align-items: center; }
        .container { width: 100%; max-width: 880px; margin-top: 25px; }
        header { text-align: center; margin-bottom: 26px; }
        h1 { font-size: 2.3rem; background: linear-gradient(90deg, #fff, var(--accent)); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
        p.sub { color: var(--muted); margin-top: 8px; font-size: 0.95rem; }
        .db-badge { display: inline-block; margin-top: 10px; background: rgba(139, 92, 246, 0.12); border: 1px solid rgba(139, 92, 246, 0.35); color: #c4b5fd; padding: 4px 12px; border-radius: 20px; font-size: 0.8rem; }
        .search-box { display: flex; gap: 10px; margin-bottom: 18px; }
        input { padding: 12px 16px; border-radius: 10px; border: 1px solid var(--border); background: #0d0d14; color: #fff; font-size: 0.95rem; outline: none; }
        .search-box input { flex: 1; font-size: 1rem; background: var(--card); }
        button.main-btn { padding: 14px 26px; border-radius: 10px; border: none; background: var(--accent); color: #fff; font-weight: 600; cursor: pointer; }
        .tags-group { margin-bottom: 26px; display: flex; flex-direction: column; gap: 10px; align-items: center; }
        .tags { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
        .brand-tag { background: rgba(139, 92, 246, 0.14); border: 1px solid rgba(139, 92, 246, 0.4); color: #e9d5ff; padding: 7px 15px; border-radius: 20px; font-size: 0.85rem; font-weight: 600; text-decoration: none; }
        .tag { background: var(--card); border: 1px solid var(--border); color: var(--muted); padding: 6px 13px; border-radius: 20px; font-size: 0.82rem; text-decoration: none; }
        .dossier { background: linear-gradient(145deg, #171724, #12121a); border: 1px solid var(--accent); border-radius: 14px; padding: 20px; margin-bottom: 22px; }
        .dossier-header { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
        .dossier-cat { font-size: 0.8rem; color: var(--accent); text-transform: uppercase; font-weight: 600; }
        .dossier-name { font-size: 1.45rem; font-weight: 700; color: #fff; margin-top: 4px; }
        .dossier-specs { font-size: 0.9rem; color: var(--muted); margin-top: 6px; }
        .trend-badge { padding: 5px 12px; border-radius: 8px; font-weight: 700; font-size: 0.85rem; }
        .trend-down { background: rgba(16, 185, 129, 0.15); color: var(--green); border: 1px solid rgba(16, 185, 129, 0.35); }
        .trend-up { background: rgba(239, 68, 68, 0.15); color: var(--red); border: 1px solid rgba(239, 68, 68, 0.35); }
        .prices-row { display: flex; gap: 15px; margin-top: 15px; }
        .price-box { flex: 1; background: #0b0b10; border: 1px solid var(--border); padding: 12px 16px; border-radius: 10px; }
        .price-label { font-size: 0.8rem; color: var(--muted); }
        .price-val { font-size: 1.15rem; font-weight: 700; color: var(--green); margin-top: 2px; }
        .chart-wrap { background: #0b0b10; border: 1px solid var(--border); border-radius: 10px; padding: 12px; margin-top: 15px; height: 150px; }
        .calc-toggle { margin-top: 14px; background: rgba(139, 92, 246, 0.12); border: 1px solid rgba(139, 92, 246, 0.4); color: #ddd6fe; padding: 8px 14px; border-radius: 8px; font-size: 0.85rem; font-weight: 600; cursor: pointer; }
        .calc-panel { display: none; margin-top: 12px; background: #0b0b10; border: 1px solid var(--border); border-radius: 10px; padding: 15px; }
        .calc-inputs { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
        .calc-inputs input { flex: 1; min-width: 150px; }
        .progress-bg { width: 100%; height: 10px; background: #1f1f2e; border-radius: 6px; overflow: hidden; margin: 8px 0; }
        .progress-fill { height: 100%; background: linear-gradient(90deg, var(--accent), var(--green)); width: 0%; transition: 0.3s; }
        .calc-result { font-size: 0.9rem; color: #e5e7eb; line-height: 1.5; }
        .section-title { font-size: 1.15rem; margin: 28px 0 14px; color: #fff; }
        .markets { display: flex; flex-direction: column; gap: 12px; }
        .market-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; display: flex; justify-content: space-between; align-items: center; gap: 15px; text-decoration: none; }
        .market-name { color: #fff; font-size: 1.05rem; font-weight: 600; }
        .market-desc { color: var(--muted); font-size: 0.86rem; margin-top: 3px; }
        .market-btn { background: var(--accent); color: #fff; padding: 8px 16px; border-radius: 8px; font-weight: 600; font-size: 0.85rem; }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <h1>⚡ VOLT HUNTER</h1>
            <p class="sub">Мониторинг и быстрый поиск актуальных цен на электробайки и гиперсамокаты</p>
            <div class="db-badge">В базе {{ total_models }} моделей электробайков и самокатов</div>
        </header>
        <form class="search-box" method="GET" action="/">
            <input type="text" name="q" placeholder="Введи бренд или модель (Dualtron, IKINGI, Белуга 004)..." value="{{ query }}" required>
            <button type="submit" class="main-btn">Пробить цены</button>
        </form>
        <div class="tags-group">
            <div class="tags">
                <a href="/?q=Sur-Ron" class="brand-tag">⚡ Все Sur-Ron</a>
                <a href="/?q=Talaria" class="brand-tag">⚡ Все Talaria</a>
                <a href="/?q=Dualtron" class="brand-tag">🛴 Все Dualtron</a>
                <a href="/?q=IKINGI" class="brand-tag">🛵 Все IKINGI</a>
                <a href="/?q=Kugoo" class="brand-tag">🛴 Все Kugoo</a>
                <a href="/?q=White+Siberia" class="brand-tag">🔥 White Siberia</a>
            </div>
            <div class="tags">
                <a href="/?q=Sur-Ron+Light+Bee+X" class="tag">Light Bee X</a>
                <a href="/?q=Белуга+002" class="tag">Belluga 002</a>
                <a href="/?q=Белуга+004" class="tag">Belluga 004</a>
                <a href="/?q=Talaria+Sting+R+MX4" class="tag">Talaria MX4</a>
                <a href="/?q=Wolong+G1+Pro" class="tag">Wolong G1 Pro</a>
            </div>
        </div>
        {% for model in matched_models %}
            {% set idx = loop.index0 %}
            <div class="dossier">
                <div class="dossier-header">
                    <div>
                        <div class="dossier-cat">📊 Биржевая сводка • {{ model.category }}</div>
                        <div class="dossier-name">{{ model.name }}</div>
                        <div class="dossier-specs">{{ model.specs }}</div>
                    </div>
                    <div class="trend-badge {{ 'trend-down' if model.diff_pct <= 0 else 'trend-up' }}">
                        {{ '📉 ' ~ model.diff_pct ~ '% за 7д' if model.diff_pct <= 0 else '📈 +' ~ model.diff_pct ~ '% за 7д' }}
                    </div>
                </div>
                <div class="prices-row">
                    <div class="price-box"><div class="price-label">Рынок (Новый)</div><div class="price-val">{{ model.price_new }}</div></div>
                    <div class="price-box"><div class="price-label">Вторичка (Б/У)</div><div class="price-val" style="color:#e5e7eb;">{{ model.price_used }}</div></div>
                </div>
                <div class="chart-wrap"><canvas class="model-chart" data-history='{{ model.history | tojson }}' data-down="{{ 'true' if model.diff_pct <= 0 else 'false' }}"></canvas></div>
                <button type="button" class="calc-toggle" onclick="toggleCalc({{ idx }})">🎯 Калькулятор накоплений на цель</button>
                <div class="calc-panel" id="calc_{{ idx }}">
                    <div class="calc-inputs">
                        <input type="number" id="saved_{{ idx }}" placeholder="Уже есть (₽)" oninput="calcGoal({{ idx }}, {{ model.num_new }}, {{ model.num_used }})">
                        <input type="number" id="monthly_{{ idx }}" placeholder="В месяц (₽)" oninput="calcGoal({{ idx }}, {{ model.num_new }}, {{ model.num_used }})">
                    </div>
                    <div class="progress-bg"><div class="progress-fill" id="bar_{{ idx }}"></div></div>
                    <div class="calc-result" id="res_{{ idx }}">Введи сумму, которая уже есть, и сколько сможешь откладывать в месяц.</div>
                </div>
            </div>
        {% endfor %}
        {% if query %}
            <div class="section-title">🎯 Где купить и сравнить цены на «{{ query }}»:</div>
            <div class="markets">
                {% for m in markets %}
                    <a href="{{ m.url }}" target="_blank" class="market-card">
                        <div><div class="market-name">{{ m.market }}</div><div class="market-desc">{{ m.desc }}</div></div>
                        <div class="market-btn">Смотреть цены ↗</div>
                    </a>
                {% endfor %}
            </div>
        {% endif %}
    </div>
    <script src="/main.js"></script>
</body>
</html>"""

@app.route("/", methods=["GET"])
def index():
    from flask import render_template_string
    models = load_models()
    query = request.args.get("q", "").strip()
    markets = build_market_links(query) if query else []
    matched = find_matched_models(query, models) if query else []
    return render_template_string(HTML_PAGE, query=query, markets=markets, matched_models=matched, total_models=len(models))

if __name__ == "__main__":
    threading.Thread(target=daily_price_updater, daemon=True).start()
    threading.Thread(target=tg_command_listener, daemon=True).start()
    port = int(os.environ.get("PORT", 3000))
    app.run(host="0.0.0.0", port=port)



