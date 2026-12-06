"""Pruebas de extremo a extremo de la web (Playwright).

Uso:
    py -3 -m http.server 8765          # en la raíz del repo, en otra terminal
    py -3 scripts/e2e.py               # capturas en %TEMP%/xyz-e2e (o la ruta de XYZ_E2E_OUT)

Requiere: pip install playwright && playwright install chromium
La prueba del validador consulta la API pública de YGOPRODeck (necesita conexión).
"""
import json, os, sys, tempfile
from playwright.sync_api import sync_playwright

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATOS = json.load(open(os.path.join(RAIZ, "datos", "torneos.json"), encoding="utf-8"))


def record(mazo):
    v = d = 0
    for t in DATOS["torneos"]:
        for _, a, b, g in t["partidas"]:
            if mazo in (a, b) and g in (0, 1):  # las partidas sin jugar no cuentan
                gano = (a == mazo and g == 0) or (b == mazo and g == 1)
                v += gano
                d += not gano
    return v, d


def campeon(t):
    r = max(p[0] for p in t["partidas"])
    f = next(p for p in t["partidas"] if p[0] == r)
    return f[1 + f[3]]


KAIBA = record("Kaiba")
# Último torneo terminado (puede haber uno en inscripción o en juego al final)
ULTIMO = campeon([t for t in DATOS["torneos"] if t.get("estado", "terminado") == "terminado"][-1])
PRIMERO = campeon(DATOS["torneos"][0])

BASE = os.environ.get("XYZ_E2E_BASE", "http://localhost:8765")
OUT = os.environ.get("XYZ_E2E_OUT", os.path.join(tempfile.gettempdir(), "xyz-e2e"))
os.makedirs(OUT, exist_ok=True)
fallos = []
errores = []

def check(cond, msg):
    print(("OK   " if cond else "FAIL ") + msg)
    if not cond:
        fallos.append(msg)

def nueva(browser, **kw):
    ctx = browser.new_context(service_workers="block", **kw)
    page = ctx.new_page()
    page.on("pageerror", lambda e: errores.append(f"{page.url}: {e}"))
    page.on("console", lambda m: m.type == "error" and errores.append(f"{page.url}: {m.text}"))
    return ctx, page

with sync_playwright() as p:
    b = p.chromium.launch(headless=True)

    # ---------- Escritorio ----------
    ctx, page = nueva(b, viewport={"width": 1280, "height": 860})

    for ruta in ["index.html", "porfolio/torneos.html", "porfolio/banlist.html", "porfolio/reglas.html",
                 "porfolio/tierlist.html", "porfolio/mazos.html", "porfolio/herramientas.html",
                 "porfolio/estadisticas.html", "porfolio/editor.html"]:
        page.goto(f"{BASE}/{ruta}")
        page.wait_for_load_state("networkidle")
        check(page.locator(".palette-trigger").count() == 1, f"botón de búsqueda en {ruta}")
        sw = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(sw <= 0, f"sin scroll horizontal en {ruta} ({sw})")
    page.goto(f"{BASE}/index.html"); page.wait_for_load_state("networkidle")
    page.screenshot(path=f"{OUT}/d-index.png", full_page=False)

    # Paleta
    page.keyboard.press("Control+k")
    page.keyboard.type("yubel")
    page.wait_for_timeout(600)
    titulos = page.locator(".palette-list [role=option] .palette-title").all_inner_texts()
    check(titulos[:1] == ["Yubel"], f"paleta encuentra Yubel ({titulos[:3]})")
    page.screenshot(path=f"{OUT}/d-paleta.png")
    page.keyboard.press("Enter")
    page.wait_for_url(lambda u: "tierlist.html?q=" in u or "estadisticas.html#mazo=" in u)
    page.wait_for_load_state("networkidle")
    check("Yubel" in page.url, f"paleta navega al resultado ({page.url.split('/')[-1]})")
    # ?q= rellena el buscador de la tierlist
    page.goto(f"{BASE}/porfolio/tierlist.html?q=Yubel"); page.wait_for_load_state("networkidle")
    visibles = page.evaluate("[...document.querySelectorAll('.tierlist-category figure')].filter(f=>!f.hidden && !f.closest('[hidden]')).length")
    check(visibles == 1, f"tierlist filtrada por ?q= ({visibles})")

    # Tiermaker
    page.goto(f"{BASE}/porfolio/tierlist.html#crea"); page.wait_for_load_state("networkidle")
    page.evaluate("localStorage.removeItem('xyz-tiermaker-v1')")
    page.reload(); page.wait_for_load_state("networkidle")
    total = page.locator(".tm-pool .tm-chip").count()
    n_decks = open(os.path.join(RAIZ, "datos", "tierlist.js"), encoding="utf-8").read().count('"imagen":')
    check(total == n_decks, f"{n_decks} decks en el pool ({total})")
    # El último nivel queda justo encima del pool (con 7 niveles el primero no cabe en pantalla a la vez)
    ultimo = page.locator(".tm-row").count() - 1
    destino = page.locator(f".tm-drop[data-row='{ultimo}']")
    page.evaluate(f"window.scrollTo({{top: document.querySelector(\".tm-drop[data-row='{ultimo}']\").getBoundingClientRect().top + scrollY - 160, behavior: 'instant'}})")
    page.wait_for_timeout(300)
    chip = page.locator(".tm-pool .tm-chip").first
    cb = chip.bounding_box(); db = destino.bounding_box()
    page.mouse.move(cb["x"] + 20, cb["y"] + 20); page.mouse.down()
    page.mouse.move(cb["x"] + 60, cb["y"] - 40, steps=5)
    page.mouse.move(db["x"] + 80, db["y"] + 40, steps=10)
    page.mouse.up()
    check(destino.locator(".tm-chip").count() == 1, "arrastrar deck al último nivel")
    # Teclado
    page.locator(".tm-pool .tm-chip").first.focus()
    page.keyboard.press("3")
    check(page.locator(".tm-drop[data-row='2'] .tm-chip").count() == 1, "tecla 3 mueve al tercer nivel")
    # Tocar y colocar
    page.locator(".tm-pool .tm-chip").first.click()
    page.locator(".tm-drop[data-row='4']").click(position={"x": 400, "y": 30})
    check(page.locator(".tm-drop[data-row='4'] .tm-chip").count() == 1, "clic + clic coloca en el quinto nivel")
    page.click("#tmPreset")
    check(page.locator(".tm-pool .tm-chip").count() == 0, "preset reparte todos los decks")
    page.reload(); page.wait_for_load_state("networkidle")
    check(page.locator(".tm-pool .tm-chip").count() == 0, "tierlist se guarda al recargar")
    with page.expect_download() as dl:
        page.click("#tmExport")
    ruta_png = f"{OUT}/tierlist-export.png"
    dl.value.save_as(ruta_png)
    check(os.path.getsize(ruta_png) > 50000, f"PNG exportado ({os.path.getsize(ruta_png)} bytes)")
    page.locator("#crea").screenshot(path=f"{OUT}/d-tiermaker.png")

    # Visor con zoom (torneos)
    page.goto(f"{BASE}/porfolio/torneos.html"); page.wait_for_load_state("networkidle")
    page.locator(".image-grid figure").first.click()
    page.wait_for_timeout(400)
    img = page.locator(".modal-content img")
    bb = img.bounding_box()
    page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    page.mouse.wheel(0, -300)
    page.wait_for_timeout(300)
    tr = img.evaluate("e => e.style.transform")
    check("scale(1.2" in tr or "scale(1.44" in tr or "scale(1.7" in tr, f"zoom con rueda ({tr})")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(200)
    check(img.evaluate("e => e.style.transform").endswith("scale(1)"), "zoom se reinicia al cambiar de imagen")
    page.keyboard.press("Escape")

    # Reglas
    page.goto(f"{BASE}/porfolio/reglas.html#fases"); page.wait_for_load_state("networkidle")
    page.click("#phaseNext"); page.click("#phaseNext"); page.click("#phaseNext")
    check("BATTLE PHASE" in page.inner_text("#phasePanel").upper(), "siguiente fase lleva a Battle")
    page.locator(".zone[data-zone='gy']").click()
    check("CEMENTERIO" in page.inner_text("#fieldInfo").upper(), "zona del campo muestra el Cementerio")
    for _ in range(10):
        page.locator(".quiz-options button").first.click()
        page.locator(".quiz-next").click()
    check(page.locator(".quiz-score").count() == 1, "test completo muestra la nota")
    page.locator("#fases").screenshot(path=f"{OUT}/d-fases.png")
    page.locator("#campo").screenshot(path=f"{OUT}/d-campo.png")

    # Herramientas
    page.goto(f"{BASE}/porfolio/herramientas.html"); page.wait_for_load_state("networkidle")
    page.evaluate("localStorage.removeItem('xyz-lp-v1')"); page.reload(); page.wait_for_load_state("networkidle")
    for k in ["1", "0", "0", "0"]:
        page.click(f".lp-keypad [data-k='{k}']")
    page.click(".lp-player[data-p='0'] .lp-minus")
    page.wait_for_timeout(1200)
    check(page.inner_text(".lp-player[data-p='0'] .lp-value") == "7000", "restar 1000 deja 7000")
    page.click(".lp-chips [data-set='500']")
    page.click(".lp-player[data-p='1'] .lp-plus")
    page.click(".lp-player[data-p='1'] [data-op='half']")
    page.wait_for_timeout(1200)
    check(page.inner_text(".lp-player[data-p='1'] .lp-value") == "4250", "sumar 500 y mitad = 4250")
    page.click("#lpUndo"); page.wait_for_timeout(1200)
    check(page.inner_text(".lp-player[data-p='1'] .lp-value") == "8500", "deshacer vuelve a 8500")
    page.locator("#vida").screenshot(path=f"{OUT}/d-vida.png")
    page.click("#dieRoll"); page.wait_for_timeout(1200)
    check(page.inner_text("#chanceResult").startswith("Dado: "), "dado da resultado")
    page.click("#coinFlip"); page.wait_for_timeout(1400)
    check(page.inner_text("#chanceResult") in ("Cara", "Cruz"), "moneda da resultado")
    check(page.inner_text("#oddsBig").startswith("33,8"), f"40/3/5 = 33,8 % ({page.inner_text('#oddsBig')})")
    page.fill("#oddsK", "9"); page.wait_for_timeout(100)
    check(page.inner_text("#oddsBig").startswith("74,2"), f"9 copias = 74,2 % ({page.inner_text('#oddsBig')})")
    page.locator("#azar").screenshot(path=f"{OUT}/d-azar.png")
    page.locator("#probabilidad").screenshot(path=f"{OUT}/d-prob.png")

    # Validador con ydke y error
    page.goto(f"{BASE}/porfolio/mazos.html"); page.wait_for_load_state("networkidle")
    page.fill("#deckText", "hola")
    page.click("#deckCheck")
    check("No se ha podido leer" in page.inner_text("#deckVerdict"), "mensaje si el texto no es un mazo")
    # 39 cartas: debe avisar del mínimo de 40 y de Magic Cylinder (limitada a 1 en XYZ)
    ids = ([14558127] * 3 + [89631139] * 3 + [46986414] * 3 + [5318639] * 2 + [83764718] + [24224830] * 2
           + [97268402] * 2 + [10045474] * 2 + [65681983] * 3 + [40640057] * 3 + [70095154] * 3
           + [32807846] * 3 + [73915051] * 3 + [62279055] * 3 + [43898403] * 3)
    page.fill("#deckText", "#main\n" + "\n".join(map(str, ids)) + "\n#extra\n86066372\n!side\n")
    page.click("#deckCheck")
    page.wait_for_selector(".deck-verdict.is-good, .deck-verdict.is-bad", timeout=20000)
    page.wait_for_timeout(1500)
    check("40" in page.inner_text("#deckIssues") and "Magic Cylinder" in page.inner_text("#deckIssues"), "detecta mínimo de 40 y carta limitada")
    print("   veredicto:", page.inner_text("#deckVerdict").replace("\n", " | "), "| main:", len(ids))
    print("   problemas:", page.inner_text("#deckIssues").replace("\n", " | "))
    url = page.url
    check("#ydke=" in url, "URL compartible con #ydke=")
    page.goto(url); page.reload(); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".deck-tile", timeout=20000)
    check(page.locator(".deck-tile").count() > 5, "el mazo se carga desde el enlace")
    page.screenshot(path=f"{OUT}/d-mazos.png", full_page=True)

    # Portada con datos de torneos
    page.goto(f"{BASE}/index.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".champ-name")
    check(ULTIMO.upper() in page.inner_text("#heroChamp").upper(), f"portada: campeón del último torneo ({ULTIMO})")
    check(page.locator("#heroRanking li").count() == 5, "portada: top 5 por victorias")
    check(page.locator("#recentTours .recent-tour").count() == 3, "portada: tres últimos torneos")

    # Estadísticas
    page.goto(f"{BASE}/porfolio/estadisticas.html#mazo=Kaiba"); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".deck-panel-title h2")
    check(page.inner_text(".deck-panel-title h2").strip().upper() == "KAIBA", "estadísticas: abre la ficha desde el enlace")
    check(page.inner_text(".scoreline .score-w") == str(KAIBA[0]) and page.inner_text(".scoreline .score-l") == str(KAIBA[1]), f"estadísticas: Kaiba {KAIBA[0]}-{KAIBA[1]}")
    filas = page.locator("#statsBody tr[data-mazo]").count()
    check(filas > 50, f"estadísticas: ranking con {filas} mazos")
    if page.is_visible("#statsPending"):
        page.uncheck("#statsPending")
        check(page.locator("#statsBody .pending").count() == 0, "estadísticas: ocultar mazos por confirmar")
    else:
        check(page.locator("#statsBody .pending").count() == 0, "estadísticas: sin mazos por confirmar, la casilla está oculta")
    page.fill("#statsSearch", "nash")
    check(page.locator("#statsBody tr[data-mazo]").count() == 1, "estadísticas: buscador")
    page.locator("#statsBody tr[data-mazo]").first.click()
    check(page.inner_text(".deck-panel-title h2").strip().upper() == "NASH", "estadísticas: clic en una fila abre su ficha")
    page.screenshot(path=f"{OUT}/d-estadisticas.png")

    # Torneos: cuadro generado
    page.goto(f"{BASE}/porfolio/torneos.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".bracket")
    check(page.locator(".tour-picker [role=tab]").count() == len(DATOS["torneos"]), f"torneos: {len(DATOS['torneos'])} torneos en el selector")
    page.click("#tab-1")
    check(PRIMERO.upper() in page.inner_text(".tour-champ").upper(), f"torneos: campeón del torneo 1 ({PRIMERO})")
    check(page.locator(".round").count() == 4 and page.locator(".match").count() == 15, "torneos: cuadro de 16 con 15 partidas")
    page.locator(".slot[data-mazo='Kaiba']").first.hover()
    check(page.locator(".slot.is-trace").count() == 4, "torneos: rastro de Kaiba en sus 4 partidas")
    page.click("#tab-3")
    check(page.locator(".match").count() == 31, "torneos: cuadro de 32")
    page.click("[data-original]")
    page.wait_for_timeout(400)
    check(page.locator(".modal.active").count() == 1, "torneos: abre la imagen original")
    page.keyboard.press("Escape")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=BASE)
    page.click("[data-copiar]")
    page.wait_for_timeout(300)
    copiado = page.evaluate("navigator.clipboard.readText()")
    check(copiado.endswith("/porfolio/torneos.html#torneo-3"), f"torneos: copiar enlace al torneo ({copiado})")
    page.screenshot(path=f"{OUT}/d-torneos.png")

    # Tierlist con récord
    page.goto(f"{BASE}/porfolio/tierlist.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".deck-record")
    kaiba = page.locator(".tierlist-grid figure", has_text="Kaiba").first.locator(".deck-record").inner_text()
    check(kaiba.startswith(f"{KAIBA[0]}–{KAIBA[1]}"), f"tierlist: récord de Kaiba ({kaiba})")
    ancho = page.evaluate("(() => { const i = document.querySelector('.tierlist-grid img[src*=dino]'); return Math.round(i.getBoundingClientRect().width / i.getBoundingClientRect().height * 100); })()")
    check(abs(ancho - round(1024 / 330 * 100)) < 4, f"tierlist: imagen de Dino sin recortar (proporción {ancho / 100})")

    # ---------- Panel de organizadores ----------
    import base64, struct, zlib

    def png(w, h, color):
        fila = b"\x00" + bytes(color) * w
        datos = zlib.compress(fila * h)
        def trozo(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
        return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + trozo(b"IDAT", datos) + trozo(b"IEND", b"")

    ruta_png = os.path.join(OUT, "deck-prueba.png")
    open(ruta_png, "wb").write(png(300, 160, (200, 40, 90)))

    def limpiar_panel():
        page.evaluate("""['xyz-torneos-borrador','xyz-tierlist-borrador','xyz-imagenes-pendientes','xyz-usar-borrador','xyz-borrador-base','xyz-github','xyz-banlist-borrador']
            .forEach(k => localStorage.removeItem(k))""")

    page.goto(f"{BASE}/porfolio/editor.html"); page.wait_for_load_state("networkidle")
    limpiar_panel()
    page.reload(); page.wait_for_load_state("networkidle")
    page.wait_for_selector("#edTour option", state="attached")
    check(page.locator("#edTour option").count() == len(DATOS["torneos"]), "panel: lista de torneos")

    # Confirmar nombres (en el desplegable "Nombres de mazos")
    page.click("#confirmar summary")
    pendientes = page.locator(".ed-name.is-pending").count()
    esperados = len({n for t in DATOS["torneos"] for p in t["partidas"] for n in (p[1], p[2]) if n.startswith("?")})
    check(pendientes == esperados, f"panel: {esperados} nombres por confirmar ({pendientes})")

    # Jugadores de los mazos (también los de torneos antiguos)
    page.click("#jugadores summary")
    fila_kaiba = page.locator(".ed-owner[data-mazo='Kaiba']")
    fila_kaiba.locator(".ed-owner-input").fill("")
    fila_kaiba.locator(".ed-owner-input").dispatch_event("change")
    check("sin jugador" in page.inner_text("#edOwnersCount") and "is-missing" in (fila_kaiba.get_attribute("class") or ""),
          "jugadores: quitar un jugador y contador de mazos sin jugador")
    fila_kaiba.locator(".ed-owner-input").fill("Ana")
    fila_kaiba.locator(".ed-owner-input").dispatch_event("change")
    check("is-missing" not in (fila_kaiba.get_attribute("class") or ""), "jugadores: asignar un jugador a mano")
    page.click("#edOwnersPasteToggle")
    page.fill("#edOwnersPasteText", "Luis: Yusei, Jack\nesto no vale")
    page.click("#edOwnersPasteAdd")
    check(page.locator(".ed-owner[data-mazo='Yusei'] .ed-owner-input").input_value() == "Luis"
          and page.locator(".ed-owner[data-mazo='Jack'] .ed-owner-input").input_value() == "Luis",
          "jugadores: pegar una lista asigna varios mazos")
    check(page.input_value("#edOwnersPasteText") == "esto no vale", "jugadores: las líneas que no se entienden se quedan")
    page.check("#edOwnersMissing")
    check(page.locator(".ed-owner[data-mazo='Kaiba']").count() == 0, "jugadores: filtro de los que no tienen jugador")
    page.uncheck("#edOwnersMissing")
    borrador = page.evaluate("JSON.parse(localStorage.getItem('xyz-torneos-borrador'))")
    check((borrador.get("jugadores") or {}).get("Kaiba") == "Ana" and borrador["jugadores"].get("Jack") == "Luis", "jugadores: se guardan en el borrador")

    # Sorteo: dos mazos del mismo jugador no se cruzan en primera ronda (se repite por el azar)
    page.on("dialog", lambda d: d.accept())
    limpios = 0
    for _ in range(5):
        page.click("#edNew")
        page.fill("#edNewName", "Sorteo de prueba")
        page.click("#edNewForm button[type=submit]")
        page.wait_for_selector("#edPasteToggle")
        page.click("#edPasteToggle")
        page.fill("#edPasteText", "Ana - Kaiba\nAna - Nash\nLuis - Yusei\nLuis - Jack")
        page.click("#edPasteAdd")
        page.check("input[name=edOrder][value=aleatorio]")
        page.click("#edGenerate")
        de = {"Kaiba": "Ana", "Nash": "Ana", "Yusei": "Luis", "Jack": "Luis"}
        cruces = [[m.locator(".ed-deck[data-lado='1']").input_value(), m.locator(".ed-deck[data-lado='2']").input_value()]
                  for m in page.locator(".ed-match").all()]
        limpios += len(cruces) == 2 and all(de[a] != de[b] for a, b in cruces)
        page.click("#edDelete")
    check(limpios == 5, f"sorteo: nunca cruza mazos del mismo jugador en primera ronda ({limpios}/5)")

    # Torneo nuevo: inscripción -> cuadro con pases directos -> resultados
    page.click("#edNew")
    page.fill("#edNewName", "Torneo de prueba")
    page.click("#edNewForm button[type=submit]")
    page.wait_for_selector("#edPasteToggle")
    page.click("#edPasteToggle")
    page.fill("#edPasteText", "Ana - Kaiba\nLuis - Yusei\nEva - Nash\nTeo - Jack\nSol - Crow")
    page.click("#edPasteAdd")
    check(page.locator(".adm-entrant").count() == 5, "panel: pegar lista de participantes")
    check("3 pases directos" in page.inner_text("#edEntrants"), "panel: avisa de los pases directos")
    page.check("input[name=edOrder][value=lista]")
    page.click("#edGenerate")
    check(page.locator(".ed-match").count() == 1, "panel: cuadro de 8 con 3 pases (1 partida en primera ronda)")
    page.locator(".ed-match").first.locator(".ed-win[data-g='1']").click()   # gana Crow
    check(page.locator(".ed-match").count() == 3, "panel: la segunda ronda se crea sola")
    check(page.locator(".ed-match .ed-del").count() == 0 and page.locator("[data-add]").count() == 0,
          "panel: con cuadro generado no se añaden ni borran partidas a mano")
    for _ in range(2):
        abiertas = page.locator(".ed-match.is-open")
        abiertas.first.locator(".ed-win[data-g='0']").click()
    check(page.locator(".ed-match").count() == 4, "panel: final creada")
    page.locator(".ed-match.is-open").first.locator(".ed-win[data-g='0']").click()
    check("KAIBA" in page.inner_text(".adm-champion").upper(), "panel: campeón al terminar")

    # Otro torneo en inscripción (para la portada)
    page.click("#edNew")
    page.fill("#edNewName", "Torneo futuro")
    page.click("#edNewForm button[type=submit]")
    page.click("#edAddEntrant")
    page.locator(".adm-entrant .adm-deck").last.fill("Yubel")
    page.locator(".adm-entrant .adm-player").last.fill("Leo")
    page.locator(".adm-entrant .adm-deck").last.dispatch_event("change")

    # Tierlist: añadir un deck con imagen
    page.click("#tab-tierlist")
    page.fill("#tlName", "Deck de prueba")
    page.select_option("#tlLevel", "grade1")
    page.set_input_files("#tlImage", ruta_png)
    page.wait_for_selector("#tlPreview img")
    page.click("#tlAddForm button[type=submit]")
    nuevo = page.locator("#tlLevels .tm-chip").filter(has=page.locator(".tl-new"))
    check(nuevo.count() == 1 and page.locator("#tlLevels .tm-drop[data-nivel='grade1'] .tl-new").count() == 1, "panel: deck nuevo en la tierlist")
    # Tablero: elegir, mover con teclado, arrastrar y renombrar
    nuevo.click()
    check(page.locator("#tlEdit").is_visible() and page.input_value("#tlEditName") == "Deck de prueba", "panel: elegir deck abre la edición")
    page.locator("#tlLevels .tm-chip.is-selected").press("1")
    check(page.locator("#tlLevels .tm-drop[data-nivel='nah'] .tl-new").count() == 1, "panel: tecla 1 lo pasa al primer nivel")
    chip = page.locator("#tlLevels .tm-chip.is-selected")
    chip.scroll_into_view_if_needed()
    destino = page.locator("#tlLevels .tm-drop[data-nivel='special']")
    cb = chip.bounding_box(); db = destino.bounding_box()
    page.mouse.move(cb["x"] + 20, cb["y"] + 20); page.mouse.down()
    page.mouse.move(cb["x"] + 60, cb["y"] + 60, steps=5)
    page.mouse.move(db["x"] + 30, db["y"] + 30, steps=10)
    page.mouse.up()
    especiales = page.locator("#tlLevels .tm-drop[data-nivel='special'] .tm-chip span").all_inner_texts()
    check(especiales[:1] == ["Deck de prueba"], f"panel: arrastrar a otro nivel y posición ({especiales[:2]})")
    page.fill("#tlEditName", "Deck renombrado"); page.press("#tlEditName", "Enter")
    check(page.locator("#tlLevels .tm-chip", has_text="Deck renombrado").count() == 1, "panel: renombrar deck")

    # Banlist: subir un archivo nuevo y añadir una carta buscándola (API de cartas simulada)
    BAN_RUTA = os.path.join(RAIZ, "banlist", "Untitled Banlist.lflist.conf")
    ban_orig = open(BAN_RUTA, encoding="utf-8").read()
    ruta_ban = os.path.join(OUT, "nueva.lflist.conf")
    open(ruta_ban, "w", encoding="utf-8", newline="\r\n").write(ban_orig.replace("27204311 0 --Nibiru", "27204311 1 --Nibiru"))

    def ygopro(route):
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"data": [
            {"id": 14558127, "name": "Ash Blossom & Joyous Spring", "type": "Tuner Monster",
             "card_images": [{"id": 14558127, "image_url_small": ""}]}]}))
    page.route("https://db.ygoprodeck.com/**", ygopro)
    page.click("#tab-banlist")
    page.set_input_files("#banFile", ruta_ban)
    page.wait_for_selector("#banImportApply")
    check("cambian 1 carta" in page.inner_text("#banImport"), f"banlist: vista previa del archivo subido ({page.inner_text('#banImport')[:90]!r})")
    page.click("#banImportApply")
    page.fill("#banFind", "Ash Blossom")
    page.wait_for_selector(".ban-result [data-n='1']")
    page.click(".ban-result [data-n='1']")
    check(page.locator("#banDiff li").count() == 2, "banlist: dos cambios (archivo + carta añadida)")
    check(page.locator(".ban-col-1 .ban-row", has_text="Ash Blossom").count() == 1, "banlist: carta añadida en Limitadas")
    page.unroute("https://db.ygoprodeck.com/**")

    # Ver la web con los cambios
    page.check("#edPreview")
    page.goto(f"{BASE}/porfolio/banlist.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".ban-column")
    check("Ash Blossom" in page.inner_text(".ban-limited") and "borrador" in page.inner_text("#banUpdated"), "web con borrador: banlist con la carta nueva")
    page.goto(f"{BASE}/porfolio/tierlist.html"); page.wait_for_load_state("networkidle")
    fig_nueva = page.locator(".tierlist-category[data-tier=special] figure", has_text="Deck renombrado")
    check(fig_nueva.count() == 1 and fig_nueva.locator("img").get_attribute("src").startswith("data:image/"), "web con borrador: deck nuevo en la tierlist")
    page.goto(f"{BASE}/index.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector("#heroNext:not([hidden])")
    check("TORNEO FUTURO" in page.inner_text("#heroNext").upper(), "web con borrador: próximo torneo en la portada")
    page.goto(f"{BASE}/porfolio/torneos.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector(".tour-view .tour-head")
    check("Inscripción abierta" in page.inner_text(".tour-view") and "Leo" in page.inner_text(".signup-list"), "web con borrador: inscritos del torneo futuro")
    page.locator(".tour-picker [role=tab]", has_text="Torneo de prueba").click()
    check("KAIBA" in page.inner_text(".tour-champ").upper(), "web con borrador: campeón del torneo nuevo")
    page.screenshot(path=f"{OUT}/d-torneo-nuevo.png")
    page.click("#tab-1")  # por id: "Torneo 1" también coincide con "Torneo 16"
    check("Ana" in page.inner_text(".tour-view") and "Luis" in page.inner_text(".tour-view"), "web con borrador: jugadores en un torneo antiguo")
    page.goto(f"{BASE}/porfolio/estadisticas.html"); page.wait_for_load_state("networkidle")
    page.wait_for_selector("#playersBox:not([hidden])")
    check("Luis" in page.inner_text("#playersBody") and "Ana" in page.inner_text("#playersBody"), "estadísticas: tabla de jugadores")
    page.fill("#statsSearch", "Luis")
    filas = page.inner_text("#statsBody").upper()
    check("YUSEI" in filas and "JACK" in filas and "KAIBA" not in filas, "estadísticas: buscar por jugador")
    page.screenshot(path=f"{OUT}/d-jugadores.png", full_page=True)

    # Publicar con un GitHub simulado (no toca el repositorio real)
    enviados = {"blobs": 0, "rutas": [], "patch": False, "textos": []}
    archivos = {
        "datos/torneos.json": open(os.path.join(RAIZ, "datos", "torneos.json"), "rb").read(),
        "datos/tierlist.js": open(os.path.join(RAIZ, "datos", "tierlist.js"), "rb").read(),
        "banlist/Untitled%20Banlist.lflist.conf": open(BAN_RUTA, "rb").read(),
    }

    def github(route):
        req = route.request
        url = req.url.split("?")[0]
        def ok(cuerpo):
            route.fulfill(status=200, content_type="application/json", body=json.dumps(cuerpo))
        if url.endswith("/repos/XLexYzz/Yugioh.github.io"):
            return ok({"permissions": {"push": True}})
        if "/branches/" in url:
            return ok({"name": "main"})
        for ruta, contenido in archivos.items():
            if url.endswith("/contents/" + ruta):
                return ok({"content": base64.b64encode(contenido).decode(), "sha": "s"})
        if url.endswith("/git/ref/heads/main"):
            return ok({"object": {"sha": "p1"}})
        if url.endswith("/git/commits/p1"):
            return ok({"tree": {"sha": "t0"}})
        if url.endswith("/git/blobs"):
            enviados["blobs"] += 1
            try:
                enviados["textos"].append(base64.b64decode(json.loads(req.post_data)["content"]).decode("utf-8"))
            except UnicodeDecodeError:
                pass
            return ok({"sha": f"b{enviados['blobs']}"})
        if url.endswith("/git/trees"):
            enviados["rutas"] = [x["path"] for x in json.loads(req.post_data)["tree"]]
            return ok({"sha": "t1"})
        if url.endswith("/git/commits") and req.method == "POST":
            return ok({"sha": "c1", "html_url": "https://github.com/XLexYzz/Yugioh.github.io/commit/c1"})
        if "/git/refs/heads/main" in url and req.method == "PATCH":
            enviados["patch"] = True
            return ok({})
        route.fulfill(status=404, body="{}")

    page.route("https://api.github.com/**", github)
    page.goto(f"{BASE}/porfolio/editor.html#publicar"); page.wait_for_load_state("networkidle")
    page.wait_for_selector("#pubChanges li")
    check(page.locator("#pubChanges li").count() == 4, "panel: cuatro cambios pendientes (torneos, tierlist, banlist, imagen)")
    page.fill("#ghToken", "token-de-prueba")
    page.click("#ghForm button[type=submit]")
    page.wait_for_function("document.getElementById('ghStatus').textContent.includes('permiso')")
    check(True, "panel: conexión con GitHub comprobada")
    page.fill("#pubMessage", "Prueba")
    page.click("#pubPublish")
    page.wait_for_function("document.getElementById('pubResult').textContent.startsWith('Publicado') || document.getElementById('pubResult').textContent.startsWith('No se ha')")
    check(page.inner_text("#pubResult").startswith("Publicado"), f"panel: publicar ({page.inner_text('#pubResult')[:80]})")
    check(sorted(enviados["rutas"]) == ["banlist/Untitled Banlist.lflist.conf", "datos/tierlist.js", "datos/torneos.json", "tierlist/deck-de-prueba.webp"], f"panel: un commit con los 4 archivos ({enviados['rutas']})")
    check(page.evaluate("localStorage.getItem('xyz-banlist-borrador') === null"), "panel: borrador de la banlist limpio tras publicar")
    ban_pub = next((x for x in enviados["textos"] if x.startswith("!")), "")
    lineas_pub = ban_pub.split(chr(13) + chr(10))
    check("14558127 1 --Ash Blossom & Joyous Spring" in lineas_pub and "27204311 1 --Nibiru, the Primal Being" in lineas_pub
          and len(lineas_pub) == len(ban_orig.splitlines()) + 2,
          "panel: la banlist publicada lleva los dos cambios y el mismo formato")
    check(enviados["patch"], "panel: actualiza la rama")
    tor_pub = next((json.loads(x) for x in enviados["textos"] if x.lstrip().startswith("{") and '"torneos"' in x), {})
    check(tor_pub.get("jugadores", {}).get("Kaiba") == "Ana" and tor_pub["jugadores"].get("Yusei") == "Luis", "panel: torneos.json publicado con los jugadores")
    check(page.evaluate("localStorage.getItem('xyz-torneos-borrador') === null && localStorage.getItem('xyz-imagenes-pendientes') === null"), "panel: borrador limpio tras publicar")
    page.unroute("https://api.github.com/**")
    limpiar_panel()
    ctx.close()

    # ---------- Móvil ----------
    ctx, page = nueva(b, viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, device_scale_factor=2)
    for ruta, nombre in [("index.html", "m-index"), ("porfolio/herramientas.html", "m-herr"),
                         ("porfolio/reglas.html", "m-reglas"), ("porfolio/tierlist.html#crea", "m-tier"),
                         ("porfolio/mazos.html", "m-mazos"), ("porfolio/estadisticas.html", "m-estadisticas"),
                         ("porfolio/torneos.html", "m-torneos"), ("porfolio/editor.html", "m-editor")]:
        page.goto(f"{BASE}/{ruta}"); page.wait_for_load_state("networkidle")
        page.wait_for_timeout(800)
        sw = page.evaluate("document.documentElement.scrollWidth - innerWidth")
        check(sw <= 0, f"móvil sin scroll horizontal en {ruta} ({sw})")
        page.screenshot(path=f"{OUT}/{nombre}.png", full_page=True)
    # Menú en móvil
    page.goto(f"{BASE}/index.html"); page.wait_for_load_state("networkidle")
    check(not page.locator("#menu").is_visible(), "móvil: menú cerrado al entrar")
    page.click(".menu-toggle")
    check(page.locator("#menu").is_visible(), "móvil: el botón Menú abre la navegación")
    page.keyboard.press("Escape")
    check(not page.locator("#menu").is_visible(), "móvil: Escape cierra el menú")
    # Tocar y colocar en móvil
    page.goto(f"{BASE}/porfolio/tierlist.html#crea"); page.wait_for_load_state("networkidle")
    page.click("#tmClear")
    page.locator(".tm-pool .tm-chip").first.tap()
    page.locator(".tm-drop[data-row='1']").tap(position={"x": 200, "y": 20})
    check(page.locator(".tm-drop[data-row='1'] .tm-chip").count() == 1, "móvil: tocar y colocar")
    ctx.close()
    b.close()

print("\nErrores de consola:", errores or "ninguno")
print("FALLOS:", fallos or "ninguno")
sys.exit(1 if fallos or errores else 0)
