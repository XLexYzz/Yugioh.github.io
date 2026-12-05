/* Crea tu tierlist: arrastrar y soltar con ratón, tocar y colocar en móvil,
   teclado (1-9, 0, flechas), niveles editables (nombre, color, orden, añadir y borrar),
   buscador, imágenes propias, guardado local y exportación a PNG. */
(() => {
    const root = document.getElementById('tiermaker');
    if (!root) return;

    const KEY = 'xyz-tiermaker-v1';
    // Los niveles de partida son los de la tierlist oficial (datos/tierlist.js), con sus colores
    const css = getComputedStyle(document.documentElement);
    const NIVELES = (window.TIERLIST_DATOS?.niveles || []).map(n => ({
        id: n.id,
        nombre: n.nombre,
        color: css.getPropertyValue(`--tier-${n.id}`).trim() || '#9aa0b4',
    }));
    const BASE = NIVELES.length ? NIVELES.map(({ nombre, color }) => ({ nombre, color }))
        : ['S', 'A', 'B', 'C', 'D'].map((nombre, i) => ({ nombre, color: ['#ff4f64', '#ff7a45', '#ffc53d', '#45d98e', '#8b6bff'][i] }));
    const COLORES = [...new Set([...BASE.map(n => n.color), '#ff4f64', '#ff7a45', '#ffc53d', '#b6e05a', '#45d98e', '#39d0f0', '#5b8cff', '#8b6bff', '#e86bd8', '#9aa0b4'])].slice(0, 10);
    const MAX_FILAS = 9;
    const MAX_PROPIAS = 40;
    // Del ranking oficial a la fila de su nivel
    const PRESET = Object.fromEntries(NIVELES.map((n, i) => [n.id, i]));
    // Las tierlists guardadas con los niveles antiguos (S, A, B, C, D) pasan a los oficiales
    const VIEJOS = { S: 'special', A: 'grade1', B: 'grade2', C: 'ok', D: 'meh' };
    const esc = XYZ.escapar;

    const decks = [...document.querySelectorAll('.tierlist-category figure')].map(fig => {
        const img = fig.querySelector('img');
        return {
            id: fig.dataset.imagen || img.getAttribute('src').split('/').pop(),
            src: img.getAttribute('src'),
            nombre: fig.querySelector('figcaption')?.textContent.trim() || img.alt,
            tier: fig.closest('.tierlist-category')?.dataset.tier,
        };
    });

    /* ---------- Estado (y paso desde el formato antiguo: etiquetas + filas de ids) ---------- */
    function estadoBase() {
        return { titulo: '', nombres: true, propias: [], filas: BASE.map(n => ({ ...n, ids: [] })) };
    }

    let estado = XYZ.leer(KEY, null);
    if (estado && Array.isArray(estado.etiquetas) && Array.isArray(estado.filas)) {
        estado = { ...estadoBase(), filas: estado.filas.map((ids, i) => ({ nombre: estado.etiquetas[i] || BASE[i]?.nombre || '?', color: BASE[i]?.color || COLORES[i % COLORES.length], ids })) };
    }
    if (!estado || !Array.isArray(estado.filas) || !estado.filas.length || !estado.filas.every(f => f && Array.isArray(f.ids))) {
        estado = estadoBase();
    }
    if (NIVELES.length && estado.filas.length === 5 && estado.filas.every((f, i) => f.nombre === 'SABCD'[i])) {
        const filas = BASE.map(n => ({ ...n, ids: [] }));
        estado.filas.forEach(f => filas[PRESET[VIEJOS[f.nombre]]].ids.push(...f.ids));
        estado.filas = filas;
    }
    estado.propias = Array.isArray(estado.propias) ? estado.propias.filter(p => p && p.id && p.src) : [];
    estado.nombres = estado.nombres !== false;
    estado.titulo = typeof estado.titulo === 'string' ? estado.titulo : '';

    const todos = () => [...decks, ...estado.propias];
    const porId = new Map(todos().map(d => [d.id, d]));
    // Quita decks que ya no existan
    estado.filas.forEach(f => { f.ids = f.ids.filter(id => porId.has(id)); });

    /* ---------- Estructura ---------- */
    root.innerHTML = `
        <label class="tm-title">
            <span class="visually-hidden">Título de tu tierlist</span>
            <input id="tmTitulo" maxlength="40" placeholder="Mi tierlist" value="${esc(estado.titulo)}" />
        </label>
        <div class="tm-rows" id="tmRows"></div>
        <button type="button" class="tm-add-row" id="tmAddRow">+ Añadir nivel</button>
        <div class="tm-pool-wrap">
            <div class="tm-pool-head">
                <p class="tm-pool-title">Sin clasificar <span class="tier-count" id="tmPoolCount"></span></p>
                <label class="tm-search">
                    <span class="visually-hidden">Buscar deck</span>
                    <input type="search" id="tmBuscar" placeholder="Buscar deck…" autocomplete="off" />
                </label>
                <label class="tm-switch"><input type="checkbox" id="tmNombres" ${estado.nombres ? 'checked' : ''} /> Nombres</label>
                <label class="button button-secondary tm-upload">
                    Añadir imágenes
                    <input type="file" id="tmSubir" accept="image/*" multiple hidden />
                </label>
            </div>
            <div class="tm-drop tm-pool" data-row="pool" aria-label="Decks sin clasificar"></div>
            <p class="tm-pool-empty" id="tmPoolEmpty" hidden>Ningún deck sin clasificar coincide con la búsqueda.</p>
        </div>`;

    const filasEl = document.getElementById('tmRows');
    const pool = root.querySelector('.tm-pool');
    const hint = document.getElementById('tmHint');
    const hintBase = hint.textContent;
    let drops = [];

    function chip(d) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'tm-chip';
        b.dataset.id = d.id;
        b.title = d.nombre;
        b.innerHTML = `<img src="${d.src}" alt="" loading="lazy" decoding="async" draggable="false" /><span>${esc(d.nombre)}</span>`;
        if (d.propia) {
            b.classList.add('is-own');
            b.insertAdjacentHTML('beforeend', '<i class="tm-chip-del" data-del title="Quitar esta imagen" aria-hidden="true">×</i>');
        }
        return b;
    }

    const chips = new Map(todos().map(d => [d.id, chip(d)]));

    function pintarFilas() {
        filasEl.innerHTML = estado.filas.map((f, i) => `
            <div class="tm-row" style="--tier:${f.color}" data-fila="${i}">
                <label class="tm-label">
                    <span class="visually-hidden">Nombre del nivel ${i + 1}</span>
                    <textarea rows="2" maxlength="20" spellcheck="false" data-label="${i}" data-largo="${largo(f.nombre)}">${esc(f.nombre)}</textarea>
                </label>
                <div class="tm-drop" data-row="${i}" aria-label="Nivel ${i + 1}"></div>
                <div class="tm-tools">
                    <button type="button" data-accion="menu" aria-expanded="false" title="Opciones del nivel">⚙</button>
                    <button type="button" data-accion="subir" title="Subir nivel" ${i === 0 ? 'disabled' : ''}>▲</button>
                    <button type="button" data-accion="bajar" title="Bajar nivel" ${i === estado.filas.length - 1 ? 'disabled' : ''}>▼</button>
                </div>
                <div class="tm-menu" hidden>
                    <div class="tm-swatches" role="group" aria-label="Color del nivel">
                        ${COLORES.map(c => `<button type="button" data-color="${c}" style="--c:${c}" aria-label="Color ${c}" aria-pressed="${c === f.color}"></button>`).join('')}
                    </div>
                    <div class="tm-menu-actions">
                        <button type="button" class="button button-secondary" data-accion="arriba" ${estado.filas.length >= MAX_FILAS ? 'disabled' : ''}>Nivel encima</button>
                        <button type="button" class="button button-secondary" data-accion="abajo" ${estado.filas.length >= MAX_FILAS ? 'disabled' : ''}>Nivel debajo</button>
                        <button type="button" class="button button-secondary" data-accion="vaciar">Vaciar</button>
                        <button type="button" class="button button-secondary tm-danger" data-accion="borrar" ${estado.filas.length <= 1 ? 'disabled' : ''}>Borrar nivel</button>
                    </div>
                </div>
            </div>`).join('');
        drops = [...filasEl.querySelectorAll('.tm-drop'), pool];
        estado.filas.forEach((f, i) => f.ids.forEach(id => chips.has(id) && drops[i].appendChild(chips.get(id))));
        document.getElementById('tmAddRow').disabled = estado.filas.length >= MAX_FILAS;
    }

    function colocarSegunEstado() {
        pintarFilas();
        const usados = new Set(estado.filas.flatMap(f => f.ids));
        todos().forEach(d => { if (!usados.has(d.id)) pool.appendChild(chips.get(d.id)); });
        actualizar();
    }

    function actualizar() {
        estado.filas.forEach((f, i) => { f.ids = [...drops[i].children].filter(c => c.classList.contains('tm-chip')).map(c => c.dataset.id); });
        document.getElementById('tmPoolCount').textContent = pool.querySelectorAll('.tm-chip').length;
        root.classList.toggle('tm-sin-nombres', !estado.nombres);
        filtrar();
        XYZ.guardar(KEY, estado);
    }

    // Buscador: solo filtra los decks sin clasificar
    function filtrar() {
        const q = document.getElementById('tmBuscar').value.trim().toLowerCase();
        let visibles = 0;
        pool.querySelectorAll('.tm-chip').forEach(c => {
            const ok = !q || porId.get(c.dataset.id).nombre.toLowerCase().includes(q);
            c.hidden = !ok;
            if (ok) visibles++;
        });
        document.getElementById('tmPoolEmpty').hidden = !q || visibles > 0;
    }

    // Tamaño de letra de la etiqueta según lo largo que sea el nombre
    function largo(t) {
        const n = (t || '').length;
        return n <= 3 ? 'corto' : n <= 8 ? 'medio' : 'largo';
    }

    root.addEventListener('keydown', (e) => {
        // La etiqueta es de una sola "línea": Intro no mete saltos
        if (e.key === 'Enter' && e.target.dataset.label !== undefined) {
            e.preventDefault();
            e.target.blur();
        }
    });

    root.addEventListener('input', (e) => {
        const i = e.target.dataset.label;
        if (i !== undefined) {
            e.target.value = e.target.value.replace(/\s*\n\s*/g, ' ');
            e.target.dataset.largo = largo(e.target.value);
            estado.filas[i].nombre = e.target.value;
            XYZ.guardar(KEY, estado);
        } else if (e.target.id === 'tmTitulo') {
            estado.titulo = e.target.value;
            XYZ.guardar(KEY, estado);
        } else if (e.target.id === 'tmBuscar') {
            filtrar();
        }
    });

    document.getElementById('tmNombres').addEventListener('change', (e) => {
        estado.nombres = e.target.checked;
        actualizar();
    });

    /* ---------- Opciones de cada nivel ---------- */
    function cerrarMenus(salvo) {
        filasEl.querySelectorAll('.tm-menu').forEach(m => {
            if (m === salvo) return;
            m.hidden = true;
            m.parentElement.querySelector('[data-accion="menu"]').setAttribute('aria-expanded', 'false');
        });
    }

    function nuevaFila(nombre) {
        const usados = new Set(estado.filas.map(f => f.color));
        return { nombre, color: COLORES.find(c => !usados.has(c)) || COLORES[estado.filas.length % COLORES.length], ids: [] };
    }

    filasEl.addEventListener('click', (e) => {
        const fila = e.target.closest('.tm-row');
        if (!fila) return;
        const i = Number(fila.dataset.fila);
        const color = e.target.closest('[data-color]')?.dataset.color;
        const accion = e.target.closest('[data-accion]')?.dataset.accion;
        if (!color && !accion) return;
        e.stopPropagation();
        actualizar();
        const f = estado.filas;
        if (color) {
            f[i].color = color;
            fila.style.setProperty('--tier', color);
            fila.querySelectorAll('[data-color]').forEach(b => b.setAttribute('aria-pressed', b.dataset.color === color));
            XYZ.guardar(KEY, estado);
            return;
        }
        if (accion === 'menu') {
            const menu = fila.querySelector('.tm-menu');
            cerrarMenus(menu);
            menu.hidden = !menu.hidden;
            e.target.closest('button').setAttribute('aria-expanded', String(!menu.hidden));
            return;
        }
        if (accion === 'subir' && i > 0) [f[i - 1], f[i]] = [f[i], f[i - 1]];
        else if (accion === 'bajar' && i < f.length - 1) [f[i + 1], f[i]] = [f[i], f[i + 1]];
        else if (accion === 'arriba') f.splice(i, 0, nuevaFila('Nuevo'));
        else if (accion === 'abajo') f.splice(i + 1, 0, nuevaFila('Nuevo'));
        else if (accion === 'vaciar') { f[i].ids.forEach(id => pool.appendChild(chips.get(id))); f[i].ids = []; mostrarToast(`Nivel ${f[i].nombre || i + 1} vaciado`); }
        else if (accion === 'borrar' && f.length > 1) {
            f[i].ids.forEach(id => pool.appendChild(chips.get(id)));
            mostrarToast(`Nivel ${f[i].nombre || i + 1} borrado; sus decks vuelven a Sin clasificar`);
            f.splice(i, 1);
        }
        pintarFilas();
        actualizar();
        // Al subir o bajar, el foco sigue al nivel para poder repetir
        if (accion === 'subir' || accion === 'bajar') filasEl.querySelectorAll('.tm-row')[accion === 'subir' ? i - 1 : i + 1]?.querySelector(`[data-accion="${accion}"]:not(:disabled)`)?.focus();
    });

    document.addEventListener('click', (e) => { if (!e.target.closest('.tm-row')) cerrarMenus(); });

    document.getElementById('tmAddRow').addEventListener('click', () => {
        actualizar();
        if (estado.filas.length >= MAX_FILAS) return;
        estado.filas.push(nuevaFila(String.fromCharCode(65 + estado.filas.length - 1)));
        pintarFilas();
        actualizar();
        filasEl.querySelector('.tm-row:last-child input')?.select();
    });

    /* ---------- Imágenes propias (se reducen y se guardan en este navegador) ---------- */
    function reducir(file) {
        return new Promise((res) => {
            const url = URL.createObjectURL(file);
            const img = new Image();
            img.onload = () => {
                const s = Math.min(1, 320 / Math.max(img.width, img.height));
                const c = document.createElement('canvas');
                c.width = Math.round(img.width * s);
                c.height = Math.round(img.height * s);
                c.getContext('2d').drawImage(img, 0, 0, c.width, c.height);
                URL.revokeObjectURL(url);
                res(c.toDataURL('image/webp', 0.8));
            };
            img.onerror = () => { URL.revokeObjectURL(url); res(null); };
            img.src = url;
        });
    }

    document.getElementById('tmSubir').addEventListener('change', async (e) => {
        const files = [...e.target.files].slice(0, MAX_PROPIAS - estado.propias.length);
        e.target.value = '';
        if (!files.length) return mostrarToast(`Como mucho ${MAX_PROPIAS} imágenes propias`);
        let n = 0;
        for (const file of files) {
            const src = await reducir(file);
            if (!src) continue;
            const d = { id: `propia-${Date.now().toString(36)}-${n}`, src, nombre: file.name.replace(/\.[^.]+$/, '').slice(0, 30), propia: true };
            estado.propias.push(d);
            porId.set(d.id, d);
            chips.set(d.id, chip(d));
            pool.prepend(chips.get(d.id));
            n++;
        }
        actualizar();
        mostrarToast(n === 1 ? 'Imagen añadida a Sin clasificar' : `${n} imágenes añadidas a Sin clasificar`);
    });

    function quitarPropia(c) {
        const id = c.dataset.id;
        c.remove();
        chips.delete(id);
        porId.delete(id);
        estado.propias = estado.propias.filter(p => p.id !== id);
        actualizar();
        mostrarToast('Imagen quitada');
    }

    /* ---------- Mover ---------- */
    let seleccionado = null;

    function seleccionar(c) {
        seleccionado?.classList.remove('is-selected');
        seleccionado = c;
        if (c) {
            c.classList.add('is-selected');
            hint.textContent = `Toca un nivel para mover ${porId.get(c.dataset.id).nombre}, o tócalo otra vez para soltarlo.`;
        } else {
            hint.textContent = hintBase;
        }
        root.classList.toggle('has-selection', !!c);
    }

    function mover(c, destino, antesDe = null) {
        if (antesDe === c || !destino) return;
        const primero = c.getBoundingClientRect();
        destino.insertBefore(c, antesDe);
        // FLIP: el deck se desliza desde donde estaba
        if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
            const ultimo = c.getBoundingClientRect();
            c.animate([
                { transform: `translate(${primero.left - ultimo.left}px, ${primero.top - ultimo.top}px)` },
                { transform: 'none' },
            ], { duration: 220, easing: 'cubic-bezier(.2,.8,.2,1)' });
        }
        actualizar();
    }

    // Tocar o hacer clic: seleccionar y colocar
    root.addEventListener('click', (e) => {
        if (arrastrando) return;
        if (e.target.closest('[data-del]')) return quitarPropia(e.target.closest('.tm-chip'));
        if (e.target.closest('.tm-tools, .tm-menu, .tm-label')) return;
        const c = e.target.closest('.tm-chip');
        const dz = e.target.closest('.tm-drop');
        if (c) {
            if (!seleccionado) return seleccionar(c);
            if (seleccionado === c) return seleccionar(null);
            mover(seleccionado, c.parentElement, c);
            return seleccionar(null);
        }
        if (dz && seleccionado) {
            mover(seleccionado, dz);
            seleccionar(null);
        }
    });

    // Teclado
    root.addEventListener('keydown', (e) => {
        const c = e.target.closest('.tm-chip');
        if (!c) return;
        let hecho = true;
        if (/^[1-9]$/.test(e.key) && Number(e.key) <= estado.filas.length) mover(c, drops[Number(e.key) - 1]);
        else if (e.key === '0') mover(c, pool);
        else if (e.key === 'ArrowLeft' && c.previousElementSibling) mover(c, c.parentElement, c.previousElementSibling);
        else if (e.key === 'ArrowRight' && c.nextElementSibling) mover(c, c.parentElement, c.nextElementSibling.nextElementSibling);
        else if (e.key === 'Escape') seleccionar(null);
        else if (e.key === 'Delete' && c.classList.contains('is-own')) quitarPropia(c);
        else hecho = false;
        if (hecho) {
            e.preventDefault();
            c.focus();
            if (/^[0-9]$/.test(e.key)) {
                const fila = e.key === '0' ? 'Sin clasificar' : (estado.filas[Number(e.key) - 1]?.nombre || e.key);
                hint.textContent = `${porId.get(c.dataset.id)?.nombre} → ${fila}`;
            }
        }
    });

    // Arrastrar con ratón o lápiz (en táctil se usa tocar y colocar para no bloquear el scroll)
    let arrastrando = false;
    let inicio = null;
    let fantasma = null;
    let actual = null;
    let marcador = null;

    function destinoEn(x, y) {
        const el = document.elementFromPoint(x, y);
        const dz = el?.closest('.tm-drop');
        if (!dz) return null;
        const hermanos = [...dz.children].filter(n => n !== actual && n.classList.contains('tm-chip') && !n.hidden);
        const antes = hermanos.find(n => {
            const r = n.getBoundingClientRect();
            if (y < r.top) return true; // está en una línea más abajo
            if (y <= r.bottom) return x < r.left + r.width / 2; // misma línea
            return false;
        }) || null;
        return { dz, antes };
    }

    root.addEventListener('pointerdown', (e) => {
        const c = e.target.closest('.tm-chip');
        if (!c || e.target.closest('[data-del]') || e.pointerType === 'touch' || e.button !== 0) return;
        inicio = { x: e.clientX, y: e.clientY, c };
    });

    window.addEventListener('pointermove', (e) => {
        if (!inicio) return;
        if (!arrastrando) {
            if (Math.hypot(e.clientX - inicio.x, e.clientY - inicio.y) < 6) return;
            arrastrando = true;
            actual = inicio.c;
            seleccionar(null);
            cerrarMenus();
            const r = actual.getBoundingClientRect();
            fantasma = actual.cloneNode(true);
            fantasma.className = 'tm-chip tm-ghost';
            fantasma.style.width = `${r.width}px`;
            document.body.appendChild(fantasma);
            inicio.dx = e.clientX - r.left;
            inicio.dy = e.clientY - r.top;
            actual.classList.add('is-dragging');
            marcador = document.createElement('span');
            marcador.className = 'tm-marker';
            document.body.classList.add('tm-grabbing');
        }
        fantasma.style.transform = `translate(${e.clientX - inicio.dx}px, ${e.clientY - inicio.dy}px) rotate(-3deg)`;
        // Desplaza la página si se arrastra cerca del borde (la cabecera fija tapa la parte de arriba)
        const cabecera = document.querySelector('header')?.getBoundingClientRect().bottom || 0;
        if (e.clientY < cabecera + 40) window.scrollBy(0, -14);
        else if (e.clientY > innerHeight - 40) window.scrollBy(0, 14);
        const d = destinoEn(e.clientX, e.clientY);
        drops.forEach(z => z.classList.toggle('is-over', z === d?.dz));
        if (d) d.dz.insertBefore(marcador, d.antes);
        else marcador.remove();
    });

    window.addEventListener('pointerup', (e) => {
        if (!inicio) return;
        if (arrastrando) {
            const d = destinoEn(e.clientX, e.clientY);
            marcador.remove();
            fantasma.remove();
            actual.classList.remove('is-dragging');
            drops.forEach(z => z.classList.remove('is-over'));
            document.body.classList.remove('tm-grabbing');
            if (d) mover(actual, d.dz, d.antes);
            // Evita que el clic que sigue al arrastre seleccione el deck
            setTimeout(() => { arrastrando = false; }, 0);
        }
        inicio = null;
        actual = null;
    });

    /* ---------- Botones ---------- */
    document.getElementById('tmClear').addEventListener('click', () => {
        todos().forEach(d => pool.appendChild(chips.get(d.id)));
        actualizar();
        mostrarToast('Niveles vaciados');
    });

    document.getElementById('tmPreset').addEventListener('click', () => {
        // Vuelve a los niveles del ranking y reparte los decks oficiales
        actualizar();
        estado.filas = BASE.map(n => ({ ...n, ids: [] }));
        pintarFilas();
        todos().forEach(d => {
            const fila = PRESET[d.tier];
            (fila === undefined ? pool : drops[fila]).appendChild(chips.get(d.id));
        });
        actualizar();
        mostrarToast('Tierlist rellenada con el ranking XYZ');
    });

    /* ---------- Exportar a PNG ---------- */
    function cargar(src) {
        return new Promise((res) => {
            const img = new Image();
            img.onload = () => res(img);
            img.onerror = () => res(null);
            img.src = src;
        });
    }

    // Texto oscuro o claro según lo claro que sea el color del nivel
    function tinta(hex) {
        const n = parseInt(hex.slice(1), 16);
        const l = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
        return l > 0.55 ? '#0f0e1c' : '#ffffff';
    }

    document.getElementById('tmExport').addEventListener('click', async (e) => {
        const btn = e.currentTarget;
        btn.disabled = true;
        btn.textContent = 'Generando…';
        try {
            actualizar();
            await document.fonts?.ready;
            const W = 1400, LABEL = 150, TW = 150, TH = 96, GAP = 8, PAD = 24, CAB = 90;
            const porFila = Math.floor((W - LABEL - PAD * 2 - GAP) / (TW + GAP));
            const alturas = estado.filas.map(f => Math.max(1, Math.ceil(f.ids.length / porFila)) * (TH + GAP) + GAP);
            const H = CAB + alturas.reduce((a, b) => a + b + 6, 0) + PAD;
            const canvas = document.createElement('canvas');
            canvas.width = W;
            canvas.height = H;
            const ctx = canvas.getContext('2d');

            ctx.fillStyle = '#0f0e1c';
            ctx.fillRect(0, 0, W, H);
            ctx.fillStyle = '#ffc53d';
            ctx.font = '900 46px "Big Shoulders Display", sans-serif';
            ctx.textBaseline = 'middle';
            ctx.fillText((estado.titulo.trim() || 'Mi tierlist').toUpperCase(), PAD, CAB / 2, W - PAD * 2 - 240);
            ctx.fillStyle = '#bfc1d1';
            ctx.font = '500 22px Barlow, sans-serif';
            ctx.textAlign = 'right';
            ctx.fillText('Yu-Gi-Oh! XYZ', W - PAD, CAB / 2);
            ctx.textAlign = 'left';

            const imgs = new Map(await Promise.all(todos().map(async d => [d.id, await cargar(d.src)])));
            let y = CAB;
            estado.filas.forEach((f, i) => {
                const h = alturas[i];
                ctx.fillStyle = '#17152b';
                ctx.fillRect(PAD, y, W - PAD * 2, h);
                ctx.fillStyle = f.color;
                ctx.fillRect(PAD, y, LABEL, h);
                ctx.fillStyle = tinta(f.color);
                ctx.textAlign = 'center';
                const etiqueta = (f.nombre || '').trim();
                const tam = etiqueta.length <= 3 ? 54 : etiqueta.length <= 8 ? 34 : 26;
                ctx.font = `700 ${tam}px "Big Shoulders Display", sans-serif`;
                // Parte en líneas por palabras para que quepa en la etiqueta
                const lineas = [];
                etiqueta.split(/\s+/).forEach(p => {
                    const ult = lineas[lineas.length - 1];
                    if (ult && ctx.measureText(`${ult} ${p}`).width <= LABEL - 16) lineas[lineas.length - 1] = `${ult} ${p}`;
                    else lineas.push(p);
                });
                const alto = tam * 1.05;
                lineas.forEach((l, k) => ctx.fillText(l, PAD + LABEL / 2, y + h / 2 + (k - (lineas.length - 1) / 2) * alto, LABEL - 16));
                ctx.textAlign = 'left';
                f.ids.forEach((id, k) => {
                    const x = PAD + LABEL + GAP + (k % porFila) * (TW + GAP);
                    const ty = y + GAP + Math.floor(k / porFila) * (TH + GAP);
                    const img = imgs.get(id);
                    ctx.save();
                    ctx.beginPath();
                    ctx.roundRect ? ctx.roundRect(x, ty, TW, TH, 8) : ctx.rect(x, ty, TW, TH);
                    ctx.clip();
                    if (img) {
                        // Imagen entera (sin recortar), centrada sobre fondo oscuro
                        ctx.fillStyle = '#0f0e1c';
                        ctx.fillRect(x, ty, TW, TH);
                        const s = Math.min(TW / img.width, TH / img.height);
                        ctx.drawImage(img, x + (TW - img.width * s) / 2, ty + (TH - img.height * s) / 2, img.width * s, img.height * s);
                    }
                    if (estado.nombres) {
                        const grad = ctx.createLinearGradient(0, ty + TH - 34, 0, ty + TH);
                        grad.addColorStop(0, 'rgba(0,0,0,0)');
                        grad.addColorStop(1, 'rgba(0,0,0,.85)');
                        ctx.fillStyle = grad;
                        ctx.fillRect(x, ty + TH - 34, TW, 34);
                        ctx.fillStyle = '#fff';
                        ctx.font = '700 17px Barlow, sans-serif';
                        ctx.fillText(porId.get(id).nombre, x + 8, ty + TH - 13, TW - 16);
                    }
                    ctx.restore();
                });
                y += h + 6;
            });

            const blob = await new Promise(res => canvas.toBlob(res, 'image/png'));
            const nombre = `${(estado.titulo.trim() || 'mi-tierlist-xyz').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'mi-tierlist-xyz'}.png`;
            const a = document.createElement('a');
            a.href = URL.createObjectURL(blob);
            a.download = nombre;
            a.click();
            setTimeout(() => URL.revokeObjectURL(a.href), 1000);
            mostrarToast(`Imagen descargada: ${nombre}`);
        } catch {
            mostrarToast('No se ha podido generar la imagen en este navegador');
        } finally {
            btn.disabled = false;
            btn.textContent = 'Descargar imagen';
        }
    });

    colocarSegunEstado();
})();
