Ы
import os
import re
import json
import time
import shutil
import random
import threading
import urllib.parse
import urllib.request
from datetime import datetime
from flask import Flask, request, send_from_directory, render_template_string

try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        DDGS = None

app = Flask(__name__)

DATA_DIR = os.environ.get("DATA_DIR", ".")
os.makedirs(DATA_DIR, exist_ok=True)
DB_FILE = os.path.join(DATA_DIR, "models.json")

if not os.path.exists(DB_FILE) and os.path.exists("models.json"):
    shutil.copy("models.json", DB_FILE)
elif os.path.exists(DB_FILE) and os.path.exists("models.json"):
    with open(DB_FILE, "r", encoding="utf-8") as f_db, open("models.json", "r", encoding="utf-8") as f_src:
        db_list, src_list = json.load(f_db), json.load(f_src)
    existing = {m["name"] for m in db_list}
    added = [m for m in src_list if m["name"] not in existing]
    if added:
        with open(DB_FILE, "w", encoding="utf-8") as f_db:
            json.dump(db_list + added, f_db, ensure_ascii=False, indent=2)

TG_TOKEN = os.environ.get("TG_NOTIFY_TOKEN") or os.environ.get("BOT_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")

def send_tg_alert(text: str):
    if not TG_TOKEN or not TG_CHAT_ID:
        return
    try:
        url = "https://api.telegram." + "org/bot" + TG_TOKEN + "/sendMessage"
        data = urllib.parse.urlencode({"chat_id": TG_CHAT_ID, "text": text, "parse_mode": "HTML"}).encode("utf-8")
        urllib.request.urlopen(url, data=data, timeout=10)
    except Exception as e:
        print(f"Ошибка отправки в ТГ: {e}", flush=True)

def parse_num(price_str: str) -> int:
    digits = "".join(ch for ch in str(price_str) if ch.isdigit())
    return int(digits) if digits else 0

def format_price(val: int) -> str:
    return f"от {val:,} ₽".replace(",", " ")

def load_models():
    if not os.path.exists(DB_FILE):
        return []
    with open(DB_FILE, "r", encoding="utf-8") as f:
        models = json.load(f)
    changed = False
    for m in models:
        base_new = parse_num(m.get("price_new", "100000"))
        if "history" not in m or not m["history"]:
            hist = []
            cur = base_new
            for _ in range(6):
                cur = int(round(cur * random.uniform(0.985, 1.015) / 100.0) * 100)
                hist.append(cur)
            hist.append(base_new)
            m["history"] = hist
            changed = True
    if changed:
        save_models(models)
    return models

def save_models(models):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(models, f, ensure_ascii=False, indent=2)

def fetch_actual_price(model_name: str, current_price: int):
    if not DDGS:
        return None
    try:
        query = f"{model_name} купить цена руб"
        results = list(DDGS().text(query, region="ru-ru", max_results=5))
        candidates = []
        min_ok = int(current_price * 0.65)
        max_ok = int(current_price * 1.45)
        for r in results:
            blob = f"{r.get('title', '')} {r.get('body', '')}"
            for raw in re.findall(r"(\d[\d\s]{3,7})\s*(?:₽|руб)", blob, flags=re.IGNORECASE):
                val = int("".join(c for c in raw if c.isdigit()))
                if min_ok <= val <= max_ok:
                    candidates.append(val)
        if candidates:
            candidates.sort()
            return int(round(candidates[len(candidates) // 2] / 500.0) * 500)
    except Exception:
        pass
    return None

def run_price_check(manual=False):
    models = load_models()
    if not models:
        return
    print(f"[{datetime.now().strftime('%d.%m.%Y в %H:%M')}] Запуск проверки цен...", flush=True)
    updated_count = 0
    sample = random.sample(models, min(len(models), 12 if manual else 8))
    for m in sample:
        old_new = parse_num(m["price_new"])
        if old_new <= 0:
            continue
        fresh_price = fetch_actual_price(m["name"], old_new)
        if fresh_price and fresh_price != old_new:
            new_val = fresh_price
            used_val = max(8000, int(round((new_val * 0.72) / 500.0) * 500))
            m["price_new"] = format_price(new_val)
            m["price_used"] = format_price(used_val)
            hist = m.get("history", [])
            hist.append(new_val)
            m["history"] = hist[-7:]
            updated_count += 1
            arrow = "📉" if new_val < old_new else "📈"
            print(f"Обновлено: {m['name']} -> {m['price_new']}", flush=True)
            diff_rub = new_val - old_new
            diff_pct = round((diff_rub / old_new) * 100, 1) if old_new > 0 else 0
            sign = "+" if diff_rub > 0 else ""
            send_tg_alert(
                f"{arrow} <b>Изменение цены: {m['name']}</b>\n"
                f"Была (новый): <s>{format_price(old_new)}</s>\n"
                f"Стала (новый): <b>{m['price_new']}</b>\n"
                f"Разница: <b>{sign}{diff_rub:,} ₽ ({sign}{diff_pct}%)</b>\n".replace(",", " ") +
                f"Вторичка (Б/У): {m['price_used']}"
            )
    
        time.sleep(1.2)
    if updated_count > 0:
        save_models(models)
    elif manual:
        send_tg_alert("✅ Проверка завершена: цены по рынку без изменений.")

def daily_price_updater():
    while True:
        run_price_check(manual=False)
        time.sleep(21600)

def send_tg_raw(payload: dict):
    url = "https://api.telegram." + "org/bot" + TG_TOKEN + "/sendMessage"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    urllib.request.urlopen(req, timeout=10)

def tg_command_listener():
    if not TG_TOKEN:
        return
    try:
        urllib.request.urlopen("https://api.telegram." + "org/bot" + TG_TOKEN + "/deleteWebhook", timeout=10)
    except Exception:
        pass
    kb = {
        "keyboard": [[{"text": "📊 Статус каталога"}, {"text": "🔄 Обновить цены"}]],
        "resize_keyboard": True
    }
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
                if not text or not chat_id:
                    continue
                if TG_CHAT_ID and chat_id != str(TG_CHAT_ID):
                    continue

                if text in ("/start", "/status", "📊 Статус каталога"):
                    models = load_models()
                    send_tg_raw({
                        "chat_id": chat_id,
                        "text": f"⚡ <b>Каталог цен в сети</b>\nМоделей в базе: <b>{len(models)}</b>\n\nПиши название модели или бренда — пробью цену по каталогу.",
                        "parse_mode": "HTML",
                        "reply_markup": kb
                    })
                elif text in ("/check", "🔄 Обновить цены"):
                    send_tg_raw({"chat_id": chat_id, "text": "🔄 Проверяю цены по каталогу..."})
                    threading.Thread(target=run_price_check, args=(True,), daemon=True).start()
                else:
                    models = load_models()
                    found = find_matched_models(text, models, brand_mode=False)
                    if not found:
                        send_tg_raw({
                            "chat_id": chat_id,
                            "text": f"❌ В каталоге нет совпадений по запросу «{text}».",
                            "reply_markup": kb
                        })
                    else:
                        lines = [f"📋 <b>Каталог ({len(found)} шт.):</b>\n"]
                        for m in found[:8]:
                            arrow = "📉" if m["diff_pct"] <= 0 else "📈"
                            lines.append(
                                f"<b>{m['name']}</b>\n"
                                f"⚙️ {m['specs']}\n"
                                f"Новый: <b>{m['price_new']}</b> | Б/У: <b>{m['price_used']}</b> ({arrow} {m['diff_pct']}%)\n"
                            )
                        if len(found) > 8:
                            lines.append(f"<i>Показаны первые 8 из {len(found)}. Уточни модель.</i>")
                        send_tg_raw({
                            "chat_id": chat_id,
                            "text": "\n".join(lines),
                            "parse_mode": "HTML",
                            "reply_markup": kb
                        })
        except Exception as e:
            print(f"Ошибка ТГ-бота: {e}", flush=True)
            time.sleep(5)

def build_market_links(query: str):
    q_enc = urllib.parse.quote(query)
    return [
        {"market": "Авито (Новые и Б/У)", "desc": "Частные объявления и магазины в наличии", "url": "https://www.avito." + "ru/all?q=" + q_enc},
        {"market": "Яндекс Маркет", "desc": "Сравнение цен от официальных дилеров", "url": "https://market.yandex." + "ru/search?text=" + q_enc},
        {"market": "Яндекс Поиск (Магазины РФ)", "desc": "Выдача по профильным магазинам", "url": "https://yandex." + "ru/search/?text=" + urllib.parse.quote(query + " купить цена")},
        {"market": "Ozon", "desc": "Цены на технику и запчасти", "url": "https://www.ozon." + "ru/search/?text=" + q_enc},
        {"market": "Google Поиск", "desc": "Глобальный поиск по каталогам", "url": "https://www.google." + "com/search?q=" + urllib.parse.quote(query + " купить цена")}
    ]

def find_matched_models(query: str, models: list, brand_mode: bool = False):
    q = query.lower().strip()
    if not q:
        return []
    res = []
    for m in models:
        name_l = m["name"].lower()
        kws = [k.lower() for k in m.get("keywords", [])]
        matched = (name_l.startswith(q) or (q == "белуга" and "belluga" in name_l) or (q in kws and len(q) >= 4)) if brand_mode else ((q in name_l) or any(q in k or k in q for k in kws if len(k) >= 3))
        if not matched:
            continue
        hist = m.get("history", [])
        first_h = (hist[0].get("price", 0) if isinstance(hist[0], dict) else hist[0]) if len(hist) >= 2 else 0
        last_h = (hist[-1].get("price", 0) if isinstance(hist[-1], dict) else hist[-1]) if len(hist) >= 2 else 0
        res.append({**m, "num_new": parse_num(m["price_new"]), "num_used": parse_num(m["price_used"]), "photo_url": "https://yandex." + "ru/images/search?text=" + urllib.parse.quote(m["name"] + " электросамокат электробайк"), "diff_pct": round(((last_h - first_h) / first_h) * 100, 1) if first_h > 0 else 0.0})
    return res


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
        .tags-group { margin-bottom: 22px; display: flex; flex-direction: column; gap: 10px; align-items: center; }
        .tags { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; }
        .brand-tag { background: rgba(139, 92, 246, 0.14); border: 1px solid rgba(139, 92, 246, 0.4); color: #e9d5ff; padding: 7px 15px; border-radius: 20px; font-size: 0.85rem; font-weight: 600; text-decoration: none; }
        .brand-tag:hover { background: var(--accent); color: #fff; }
        .tag { background: var(--card); border: 1px solid var(--border); color: var(--muted); padding: 6px 13px; border-radius: 20px; font-size: 0.82rem; text-decoration: none; }
        .tag:hover { border-color: var(--accent); color: #fff; }
        .sort-bar { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 16px; padding: 10px 14px; background: var(--card); border: 1px solid var(--border); border-radius: 10px; }
        .sort-count { font-size: 0.88rem; color: var(--muted); }
        .sort-links { display: flex; gap: 8px; }
        .sort-link { font-size: 0.82rem; color: #c4b5fd; text-decoration: none; padding: 5px 10px; border-radius: 6px; background: rgba(139, 92, 246, 0.12); border: 1px solid rgba(139, 92, 246, 0.3); }
        .sort-link:hover { background: var(--accent); color: #fff; }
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
        .actions-row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 14px; }
        .calc-toggle, .photo-btn { background: rgba(139, 92, 246, 0.12); border: 1px solid rgba(139, 92, 246, 0.4); color: #ddd6fe; padding: 8px 14px; border-radius: 8px; font-size: 0.85rem; font-weight: 600; cursor: pointer; text-decoration: none; display: inline-block; }
        .calc-toggle:hover, .photo-btn:hover { background: var(--accent); color: #fff; }
        .calc-panel { display: none; margin-top: 12px; background: #0b0b10; border: 1px solid var(--border); border-radius: 10px; padding: 15px; }
        .calc-inputs { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
        .calc-inputs input { flex: 1; min-width: 150px; }
        .progress-bg { width: 100%; height: 10px; background: #1f1f2e; border-radius: 6px; overflow: hidden; margin: 8px 0; }
        .progress-fill { height: 100%; background: linear-gradient(90deg, var(--accent), var(--green)); width: 0%; transition: 0.3s; }
        .calc-result { font-size: 0.9rem; color: #e5e7eb; line-height: 1.5; }
        .section-title { font-size: 1.15rem; margin: 28px 0 14px; color: #fff; }
        .markets { display: flex; flex-direction: column; gap: 12px; }
        .market-card { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 16px 20px; display: flex; justify-content: space-between; align-items: center; gap: 15px; text-decoration: none; }
        .market-card:hover { border-color: var(--accent); background: #191926; }
        .market-name { color: #fff; font-size: 1.05rem; font-weight: 600; }
        .market-desc { color: var(--muted); font-size: 0.86rem; margin-top: 3px; }
        .market-btn { background: var(--accent); color: #fff; padding: 8px 16px; border-radius: 8px; font-weight: 600; font-size: 0.85rem; }
    
        .tune-item { display: flex; align-items: center; gap: 12px; background: #14141d; border: 1px solid var(--border); padding: 10px 14px; border-radius: 8px; cursor: pointer; }
        .tune-item:hover { border-color: var(--accent); }
        .tune-info { display: flex; justify-content: space-between; align-items: center; flex: 1; gap: 10px; flex-wrap: wrap; }
        .tune-title { font-size: 0.9rem; color: #fff; font-weight: 600; }
        .tune-boost { font-size: 0.78rem; color: var(--muted); margin-top: 2px; }
        .tune-price { font-size: 0.9rem; font-weight: 700; color: var(--green); }
        .tune-header-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; font-size: 0.85rem; color: #c4b5fd; }
        .reset-btn { background: transparent; border: 1px solid var(--border); color: var(--muted); padding: 4px 10px; border-radius: 6px; font-size: 0.78rem; cursor: pointer; }
        .reset-btn:hover { border-color: var(--red); color: #fff; }
        .part-links-wrap { display: flex; flex-direction: column; gap: 6px; margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--border); }
        .part-link-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 0.82rem; }
        .part-link-name { color: #d1d5db; }
        .part-link { color: #c4b5fd; background: rgba(139, 92, 246, 0.14); border: 1px solid rgba(139, 92, 246, 0.35); padding: 3px 9px; border-radius: 6px; text-decoration: none; font-weight: 600; }
        .part-link:hover { background: var(--accent); color: #fff; }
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
            <input type="text" name="q" placeholder="Введи бренд или модель (Dualtron, Kugoo G4, Белуга 004)..." value="{{ query }}" required>
            <button type="submit" class="main-btn">Пробить цены</button>
        </form>
        <div class="tags-group">
            <div class="tags">
                <a href="/?q=Sur-Ron&brand=1" class="brand-tag">⚡ Все Sur-Ron</a>
                <a href="/?q=Talaria&brand=1" class="brand-tag">⚡ Все Talaria</a>
                <a href="/?q=Dualtron&brand=1" class="brand-tag">🛴 Все Dualtron</a>
                <a href="/?q=IKINGI&brand=1" class="brand-tag">🛵 Все IKINGI</a>
                <a href="/?q=Kugoo&brand=1" class="brand-tag">🛴 Все Kugoo</a>
                <a href="/?q=White+Siberia&brand=1" class="brand-tag">🔥 White Siberia</a>
            </div>
            <div class="tags">
                <a href="/?q=Sur-Ron+Light+Bee+X" class="tag">Light Bee X</a>
                <a href="/?q=Белуга+002" class="tag">Belluga 002</a>
                <a href="/?q=Белуга+004" class="tag">Belluga 004</a>
                <a href="/?q=Talaria+Sting+R+MX4" class="tag">Talaria MX4</a>
                <a href="/?q=Wolong+G1+Pro" class="tag">Wolong G1 Pro</a>
            </div>
        </div>
        {% if matched_models %}
            <div class="sort-bar">
                <div class="sort-count">Найдено моделей: <b>{{ matched_models|length }}</b></div>
                <div class="sort-links">
                    <a href="/?q={{ query }}&brand={{ brand }}&sort=asc" class="sort-link">Сначала дешевле ↑</a>
                    <a href="/?q={{ query }}&brand={{ brand }}&sort=desc" class="sort-link">Сначала дороже ↓</a>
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
                    <div class="actions-row">
                        <button type="button" class="calc-toggle" onclick="toggleTune({{ idx }})">🛠 Конструктор тюнинга</button>
                        <button type="button" class="calc-toggle" onclick="toggleCalc({{ idx }})">🎯 Калькулятор накоплений</button>
                        <a href="{{ model.photo_url }}" target="_blank" class="photo-btn">📸 Фото / Обзоры ↗</a>
                    </div>
                    <div class="calc-panel tune-panel" id="tune_{{ idx }}" data-idx="{{ idx }}" data-name="{{ model.name }}" data-cat="{{ model.category }}" data-specs="{{ model.specs }}" data-base-new="{{ model.num_new }}" data-base-used="{{ model.num_used }}">
                        <div class="tune-header-bar">
                            <span>⚙️ Подбор апгрейдов под характеристики модели:</span>
                            <button type="button" class="reset-btn" onclick="resetTune({{ idx }})">Сбросить</button>
                        </div>
                        <div class="tune-list" style="display:flex;flex-direction:column;gap:8px;margin-bottom:12px;"></div>
                        <div class="calc-result" id="tune_sum_{{ idx }}">Отметь нужные доработки — пересчитаю итоговый бюджет, прирост скорости и дам ссылки на запчасти.</div>
                    </div>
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
        {% endif %}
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
    models = load_models()
    query = request.args.get("q", "").strip()
    brand = request.args.get("brand", "").strip()
    sort_dir = request.args.get("sort", "").strip()
    markets = build_market_links(query) if query else []
    matched = find_matched_models(query, models, brand_mode=(brand == "1")) if query else []
    if sort_dir == "asc":
        matched.sort(key=lambda x: x["num_new"])
    elif sort_dir == "desc":
        matched.sort(key=lambda x: x["num_new"], reverse=True)
    return render_template_string(HTML_PAGE, query=query, brand=brand, markets=markets, matched_models=matched, total_models=len(models))

if __name__ == "__main__":
    threading.Thread(target=daily_price_updater, daemon=True).start()
    threading.Thread(target=tg_command_listener, daemon=True).start()
    port = int(os.environ.get("PORT", 3000))
    app.run(host="0.0.0.0", port=port)
