document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll(".model-chart").forEach(canvas => {
        const hist = JSON.parse(canvas.dataset.history || "[]").map(x => typeof x === "object" ? x.price : x);
        const isDown = canvas.dataset.down === "true";
        if (hist.length < 2) return;
        const ctx = canvas.getContext("2d");
        const w = canvas.width = canvas.parentElement.clientWidth - 24;
        const h = canvas.height = 126;
        const min = Math.min(...hist) * 0.992;
        const max = Math.max(...hist) * 1.008;
        const color = isDown ? "#10b981" : "#ef4444";

        ctx.strokeStyle = color;
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        hist.forEach((val, i) => {
            const x = (i / (hist.length - 1)) * w;
            const y = h - ((val - min) / (max - min || 1)) * (h - 20) - 10;
            i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        });
        ctx.stroke();

        hist.forEach((val, i) => {
            const x = (i / (hist.length - 1)) * w;
            const y = h - ((val - min) / (max - min || 1)) * (h - 20) - 10;
            ctx.fillStyle = color;
            ctx.beginPath();
            ctx.arc(x, y, 3.5, 0, Math.PI * 2);
            ctx.fill();
        });
    });

    document.querySelectorAll(".tune-panel").forEach(panel => {
        const idx = panel.dataset.idx;
        const name = (panel.dataset.name || "").toLowerCase();
        const cat = (panel.dataset.cat || "").toLowerCase();
        const specs = (panel.dataset.specs || "").toLowerCase();

        const isMoto = cat.includes("байк") || cat.includes("мото") || name.includes("sur-ron") || name.includes("talaria") || name.includes("белуга") || name.includes("belluga") || name.includes("e-ride");
        const isHyper = !isMoto && (cat.includes("гипер") || cat.includes("мощн") || cat.includes("внедорож") || specs.includes("60v") || specs.includes("52v") || name.includes("dualtron") || name.includes("g4") || name.includes("gx") || name.includes("wolong") || name.includes("ikingi"));

        let parts = [];
        if (isMoto) {
            parts = [
                { title: "Контроллер Torp TC500 / Nucular P24F", price: 65000, speed: 18, range: 10, tag: "+40% тяги и подрыв с низов", q: "контроллер sur ron talaria nucular torp" },
                { title: "Кастомная батарея 72V 45Ah (Samsung 50S)", price: 115000, speed: 22, range: 45, tag: "+45% к запасу хода и максималке", q: "батарея 72v sur ron talaria" },
                { title: "Колёса мотарды / слики 19/17", price: 28000, speed: 5, range: 5, tag: "Держак на асфальте и треке", q: "мотарды слики 19 17 питбайк sur ron" },
                { title: "Усиленная вилка KKE / Fastace + аморт", price: 45000, speed: 0, range: 0, tag: "Прыжки и жёсткий оффроуд без пробоев", q: "вилка fastace kke sur ron talaria" },
                { title: "4-поршневая гидравлика + роторы 220мм", price: 18500, speed: 0, range: 0, tag: "Мгновенное торможение со 100 км/ч", q: "тормоза 4 поршня sur ron 220мм" }
            ];
        } else if (isHyper) {
            const volt = specs.includes("60v") ? "60V" : (specs.includes("52v") ? "52V" : "48V/60V");
            parts = [
                { title: `Кастомная АКБ ${volt} 35Ah+ (ячейки 21700)`, price: 48000, speed: 8, range: 40, tag: "+40% пробега без просадок под нагрузкой", q: `купить батарею ${volt} для электросамоката` },
                { title: "Пара синусных контроллеров 50A+ (полный привод)", price: 16500, speed: 12, range: 5, tag: "Мягкий старт и резкий разгон", q: `контроллер ${volt} 50а электросамокат` },
                { title: "Слики / шоссейная резина (PMT / CST)", price: 11500, speed: 4, range: 5, tag: "Тишина и мёртвый зацеп в поворотах", q: "покрышки слики 11 дюймов электросамокат" },
                { title: "Гидравлика Nutt / Zoom + роторы 160мм", price: 9500, speed: 0, range: 0, tag: "Чёткий контроль тормозов", q: "гидравлические тормоза nutt электросамокат" },
                { title: "Рулевой демпфер (защита от воблинга)", price: 7500, speed: 0, range: 0, tag: "Стабильность руля на 70+ км/ч", q: "демпфер руля электросамокат" }
            ];
        } else {
            parts = [
                { title: "Пересборка / доп. АКБ увеличенной ёмкости", price: 18000, speed: 5, range: 50, tag: "+50% к дистанции на одном заряде", q: "дополнительная батарея электросамокат 36v 48v" },
                { title: "Полная гидроизоляция + протяжка всех узлов", price: 4500, speed: 0, range: 0, tag: "Защита от луж, дождя и люфтов", q: "гидроизоляция электросамоката" },
                { title: "Усиленные покрышки + антипрокол", price: 5000, speed: 0, range: 0, tag: "Мягкий ход без проколов", q: "покрышки 10 дюймов электросамокат" }
            ];
        }

        const listEl = panel.querySelector(".tune-list");
        listEl.innerHTML = parts.map(p => `
            <label class="tune-item">
                <input type="checkbox" data-price="${p.price}" data-speed="${p.speed}" data-range="${p.range}" data-q="${p.q}" data-title="${p.title}" onchange="recalcTune(${idx})">
                <div class="tune-info">
                    <div>
                        <div class="tune-title">${p.title}</div>
                        <div class="tune-boost">${p.tag}</div>
                    </div>
                    <div class="tune-price">+${p.price.toLocaleString("ru-RU")} ₽</div>
                </div>
            </label>
        `).join("");
    });
});

function toggleCalc(idx) {
    const el = document.getElementById("calc_" + idx);
    el.style.display = el.style.display === "block" ? "none" : "block";
}

function toggleTune(idx) {
    const el = document.getElementById("tune_" + idx);
    el.style.display = el.style.display === "block" ? "none" : "block";
}

function resetTune(idx) {
    const panel = document.getElementById("tune_" + idx);
    panel.querySelectorAll("input[type='checkbox']").forEach(ch => ch.checked = false);
    recalcTune(idx);
}

function recalcTune(idx) {
    const panel = document.getElementById("tune_" + idx);
    const baseNew = parseInt(panel.dataset.baseNew || "0", 10);
    const baseUsed = parseInt(panel.dataset.baseUsed || "0", 10);
    const checks = panel.querySelectorAll("input[type='checkbox']:checked");

    let extra = 0;
    let speedBoost = 0;
    let rangeBoost = 0;
    let linksHtml = [];

    const avitoBase = "https://www.avito." + "ru/all?q=";
    const ozonBase = "https://www.ozon." + "ru/search/?text=";

    checks.forEach(ch => {
        extra += parseInt(ch.dataset.price, 10);
        speedBoost += parseInt(ch.dataset.speed || "0", 10);
        rangeBoost += parseInt(ch.dataset.range || "0", 10);
        const qEnc = encodeURIComponent(ch.dataset.q);
        linksHtml.push(`
            <div class="part-link-row">
                <span class="part-link-name">🔧 ${ch.dataset.title}:</span>
                <a href="${avitoBase}${qEnc}" target="_blank" class="part-link">Авито ↗</a>
                <a href="${ozonBase}${qEnc}" target="_blank" class="part-link">Ozon ↗</a>
            </div>
        `);
    });

    const totalNew = baseNew + extra;
    const totalUsed = baseUsed + extra;
    panel.dataset.totalNew = totalNew;
    panel.dataset.totalUsed = totalUsed;

    const sumEl = document.getElementById("tune_sum_" + idx);
    const boostLine = (speedBoost > 0 || rangeBoost > 0)
        ? `<div style="color:#c4b5fd;margin-top:4px;">⚡ Расчётный прирост: <b>+${speedBoost} км/ч</b> к максималке • <b>+${rangeBoost}%</b> к запасу хода</div>`
        : "";

    sumEl.innerHTML = `
        <div>Стоимость тюнинга: <b style="color:#c4b5fd;">+${extra.toLocaleString("ru-RU")} ₽</b></div>
        <div>Итого проект (Новый + тюнинг): <b style="color:#10b981;">${totalNew.toLocaleString("ru-RU")} ₽</b></div>
        <div>Итого проект (Б/У + тюнинг): <b>${totalUsed.toLocaleString("ru-RU")} ₽</b></div>
        ${boostLine}
        ${linksHtml.length ? `<div class="part-links-wrap">${linksHtml.join("")}</div>` : ""}
    `;
    calcGoal(idx, baseNew, baseUsed);
}

function calcGoal(idx, priceNew, priceUsed) {
    const tunePanel = document.getElementById("tune_" + idx);
    const targetNew = tunePanel && tunePanel.dataset.totalNew ? parseInt(tunePanel.dataset.totalNew, 10) : priceNew;
    const targetUsed = tunePanel && tunePanel.dataset.totalUsed ? parseInt(tunePanel.dataset.totalUsed, 10) : priceUsed;

    const saved = parseFloat(document.getElementById("saved_" + idx).value) || 0;
    const monthly = parseFloat(document.getElementById("monthly_" + idx).value) || 0;
    const pct = Math.min(100, Math.round((saved / (targetNew || 1)) * 100));
    document.getElementById("bar_" + idx).style.width = pct + "%";

    const res = document.getElementById("res_" + idx);
    if (saved >= targetNew) {
        res.innerHTML = `🔥 <b>Хватает на весь проект (${targetNew.toLocaleString("ru-RU")} ₽)!</b> Можно забирать хоть сегодня.`;
        return;
    }
    if (monthly <= 0) {
        res.innerHTML = `Накоплено <b>${pct}%</b> от цели (${targetNew.toLocaleString("ru-RU")} ₽). Введи, сколько сможешь откладывать в месяц.`;
        return;
    }
    const mNew = Math.ceil((targetNew - saved) / monthly);
    const mUsed = saved >= targetUsed ? 0 : Math.ceil((targetUsed - saved) / monthly);
    res.innerHTML = `Накоплено <b>${pct}%</b> (цель: <b>${targetNew.toLocaleString("ru-RU")} ₽</b>).<br>` +
        `• На новый + выбранный тюнинг: <b>${mNew} мес.</b><br>` +
        `• На Б/У + выбранный тюнинг: <b>${mUsed === 0 ? "уже хватает!" : mUsed + " мес."}</b>`;
}
