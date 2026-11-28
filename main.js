function initCharts() {
    document.querySelectorAll('.chart-wrap').forEach(wrap => {
        const canvas = wrap.querySelector('.model-chart');
        if (!canvas) return;
        
        let hist = [];
        try {
            hist = JSON.parse(canvas.dataset.history);
        } catch (e) {
            return;
        }
        if (!hist || hist.length < 2) return;

        const isDown = canvas.dataset.down === 'true';
        const color = isDown ? '#10b981' : '#ef4444';
        const fillColor = isDown ? 'rgba(16, 185, 129, 0.18)' : 'rgba(239, 68, 68, 0.18)';

        const prices = hist.map(h => h.price);
        const minP = Math.min(...prices);
        const maxP = Math.max(...prices);
        const range = (maxP - minP) || 1000;

        const w = 780, h = 120, padX = 25, padY = 20;
        const points = hist.map((item, idx) => {
            const x = padX + (idx / (hist.length - 1)) * (w - padX * 2);
            const y = h - padY - ((item.price - minP) / range) * (h - padY * 2);
            return { x, y, date: item.date, price: item.price };
        });

        const linePts = points.map(p => `${p.x},${p.y}`).join(' ');
        const areaPts = `${points[0].x},${h - 5} ` + linePts + ` ${points[points.length - 1].x},${h - 5}`;

        let dotsHtml = '';
        points.forEach(p => {
            dotsHtml += `<circle cx="${p.x}" cy="${p.y}" r="4" fill="${color}" />`;
            dotsHtml += `<text x="${p.x}" y="${h - 2}" fill="#9ca3af" font-size="11" text-anchor="middle">${p.date}</text>`;
            dotsHtml += `<text x="${p.x}" y="${p.y - 8}" fill="#e5e7eb" font-size="10" text-anchor="middle">${Math.round(p.price / 1000)}к</text>`;
        });

        wrap.innerHTML = `
            <svg viewBox="0 0 ${w} ${h}" style="width: 100%; height: 100%; overflow: visible;">
                <polygon points="${areaPts}" fill="${fillColor}" />
                <polyline fill="none" stroke="${color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="${linePts}" />
                ${dotsHtml}
            </svg>
        `;
    });
}

function toggleCalc(idx) {
    const el = document.getElementById('calc_' + idx);
    el.style.display = el.style.display === 'block' ? 'none' : 'block';
}

function calcGoal(idx, priceNew, priceUsed) {
    const saved = parseFloat(document.getElementById('saved_' + idx).value) || 0;
    const monthly = parseFloat(document.getElementById('monthly_' + idx).value) || 0;
    const pct = Math.min(100, Math.round((saved / priceNew) * 100));
    document.getElementById('bar_' + idx).style.width = pct + '%';

    let html = `Накоплено на новый: <b>${pct}%</b> (${saved.toLocaleString('ru-RU')} ₽ из ${priceNew.toLocaleString('ru-RU')} ₽).<br>`;
    if (monthly > 0) {
        const leftNew = Math.max(0, priceNew - saved);
        const leftUsed = Math.max(0, priceUsed - saved);
        const mNew = Math.ceil(leftNew / monthly);
        const mUsed = Math.ceil(leftUsed / monthly);
        html += leftNew === 0 ? '🔥 <b>Хватает на новый байк прямо сейчас!</b>' : `⏳ До нового: <b>${mNew} мес.</b> (осталось ${leftNew.toLocaleString('ru-RU')} ₽)<br>`;
        html += leftUsed === 0 ? '✅ <b>На вторичку уже хватает!</b>' : `⚡ До Б/У: <b>${mUsed} мес.</b> (осталось ${leftUsed.toLocaleString('ru-RU')} ₽)`;
    }
    document.getElementById('res_' + idx).innerHTML = html;
}

document.addEventListener('DOMContentLoaded', initCharts);
function addThumbs() {
    document.querySelectorAll('.dossier-header').forEach(header => {
        if (header.querySelector('.vehicle-thumb')) return;
        const catText = (header.querySelector('.dossier-cat')?.innerText || '').toLowerCase();
        const textWrap = header.firstElementChild;

        let svg = '', label = '';
        if (catText.includes('байк') || catText.includes('эндуро') || catText.includes('кросс')) {
            label = 'E-BIKE';
            svg = `<svg width="42" height="32" viewBox="0 0 64 48" fill="none" stroke="#0f172a" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="14" cy="34" r="9"/><circle cx="50" cy="34" r="9"/><path d="M14 34 L26 20 L38 20 L50 34 M26 20 L21 11 L15 11 M38 20 L43 9 L49 9 M23 26 L36 26"/></svg>`;
        } else if (catText.includes('скутер') || catText.includes('чоппер') || catText.includes('трицикл') || catText.includes('мотоцикл') || catText.includes('велосипед')) {
            label = 'MOTO';
            svg = `<svg width="42" height="32" viewBox="0 0 64 48" fill="none" stroke="#0f172a" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="15" cy="35" r="8"/><circle cx="49" cy="35" r="8"/><path d="M15 35 L23 21 L39 21 L44 10 L50 10 M21 21 L14 21 M39 21 L49 35"/></svg>`;
        } else {
            label = 'SCOOTER';
            svg = `<svg width="42" height="32" viewBox="0 0 64 48" fill="none" stroke="#0f172a" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="14" cy="36" r="7"/><circle cx="50" cy="36" r="7"/><path d="M21 36 L43 36 L37 10 L31 10"/></svg>`;
        }

        const row = document.createElement('div');
        row.style.cssText = 'display: flex; align-items: center; gap: 15px;';
        row.innerHTML = `<div class="vehicle-thumb" style="width:70px;height:70px;min-width:70px;background:#fff;border-radius:12px;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:6px;box-shadow:0 4px 15px rgba(0,0,0,0.4);">${svg}<span style="font-size:10px;font-weight:800;margin-top:3px;color:#475569;">${label}</span></div>`;
        
        header.insertBefore(row, textWrap);
        row.appendChild(textWrap);
    });
}
document.addEventListener('DOMContentLoaded', addThumbs);