# 🚀 Plan Maestro de Implementación: Arbitraje Comercial Basado en Datos
**Proyecto de Grado / Emprendimiento Tecnológico en Ciencia de Datos**  
**Autor:** Julián Duarte  
**Institución:** Universidad Externado de Colombia  
**Versión:** 4.3 (Cierre de Fase 3: Calculadora Financiera Calibrada con Ventas Reales)

---

## 📌 Reglas de Trabajo (Valen para todas las fases)

1. **Una fase a la vez, y cada fase termina con su criterio de "listo" cumplido** antes de pasar a la siguiente.
2. **Un commit en Git por tarea terminada.**
3. **Nada de claves en el código.** Todo va en `.env`, y `.env` debe estar en `.gitignore`.
4. **Los parámetros de negocio viven en un archivo de configuración** (`config.yaml`), no dentro del código: comisiones de respaldo, margen mínimo, sobrecosto de tarjeta, costos de courier, impuestos.
5. **Las fórmulas de dinero llevan pruebas automáticas** (`pytest`). Un error ahí cuesta plata real.
6. **Los datos crudos se guardan antes de limpiarlos**, siempre en `data/raw/` con timestamp ISO en **UTC** (sufijo `Z`, ej. `20261206T010050Z` equivale a `2026-12-05 20:00:50` hora local Colombia `UTC-5`).

---

## 🎯 Alcance Científico y Preguntas de Investigación (Ajustado tras Fase 1)

Como quedó demostrado empíricamente en la Fase 1, la API oficial de Mercado Libre restringe la búsqueda masiva de publicaciones competidoras (`HTTP 403` en `/sites/MCO/search` y `buy_box_winner: null`). Por lo tanto, el sistema **no pretende hacer un censo diario de precios competidores por API**, sino responder dos preguntas claras bajo una **Arquitectura Híbrida (*Human-in-the-Loop*)**:

1. **Nivel Producto Específico (Arbitraje Curado sobre Watchlist):**
   * ¿Qué oportunidades concretas de importación (núcleo de hardware PC y "gangazos" puntuales fuera del sector) superan el margen neto mínimo y toleran el riesgo cambiario (TRM de quiebre), al cruzar precios de proveedores externos contra **precios de referencia observados/curados localmente en Colombia** y tarifas oficiales dinámicas de Mercado Libre?
2. **Nivel Macro / Señales de Demanda (Series Automáticas):**
   * ¿Qué búsquedas y subcategorías muestran mayor tracción diaria en Mercado Libre Colombia (`/trends/MCO`, `/trends/MCO/MCO1648`) para decidir qué referencias nuevas incorporar a la Watchlist?

---

## 🔹 Fase 1: Refuerzo de la base y exploración de la API de Mercado Libre *(Completada — Aprobada)*

* **Objetivo:** Dejar la base lista para acumular datos y averiguar qué entrega realmente la API de Mercado Libre Colombia.
* **Por qué va primero:** Todo el proyecto depende de datos de Mercado Libre, y el plan original asumía que ciertos campos existían sin verificarlo. Mejor descubrir ahora lo que no se puede obtener.

### Qué se construyó:
- [x] `AGENTS.md` con el contexto del proyecto, el stack y las reglas de trabajo.
- [x] Base de datos **SQLite** (`data/meli.db`, inicializada por `src/database.py`) con esquema inicial de 6 tablas: `ml_listings`, `source_products`, `product_matches`, `fx_rates`, `opportunities`, `orders`.
- [x] `config.yaml` con parámetros de negocio centralizados (y comisiones de respaldo documentadas tras consulta puntual a `/sites/MCO/listing_prices`).
- [x] Carpeta `tests/` con `pytest` configurado (`pytest.ini`, 12 pruebas pasando).
- [x] `src/meli_client.py`, `src/meli_auth.py` y `src/meli_probe.py`.
- [x] `notebooks/01_exploracion_api_meli.ipynb`.
- [x] `docs/api_meli_hallazgos.md`, `docs/api_meli_guia_tecnica.md` y `docs/bitacora_desarrollo.md`.

### Cómo se hizo:
1. [x] Se gestionó y creó la aplicación oficial en el DevCenter (`ELRAYOTECH Gestion Catalogo`) y se guardaron las credenciales de forma segura en `.env` vía flujo OAuth 2.0 (`Refresh Token`).
2. [x] Se verificó que `.env` esté ignorado en `.gitignore` y que ningún secreto exista en GitHub.
3. [x] Se probaron **cada endpoint por separado** (con y sin token): `/users/me`, `/sites/MCO/search`, `/products/search`, `/products/{id}`, `/products/{id}/items`, `/highlights/...`, `/trends/MCO`, `/trends/MCO/MCO1648`, `/sites/MCO/listing_prices`, `/categories/...` y `/orders/search`.
4. [x] Se verificó que los endpoints masivos de precios de competencia (`/sites/MCO/search`, `/products/{id}/items`, `buy_box_winner`) están restringidos (`403` / `null`) para apps estándar, mientras que `sold_quantity` sí está disponible en publicaciones propias (`/items/{my_id}`) y las órdenes reales históricas en `/orders/search`.
5. [x] Se guardaron ejemplos de respuestas crudas en `data/raw/` con timestamp UTC.
6. [x] Se documentaron los hallazgos completos en `docs/api_meli_hallazgos.md`.

* **Listo cuando:** Tienes el documento de hallazgos y sabes con certeza si la captura será por API, por scraping o mixta. *(Cumplido: **Arquitectura Híbrida** — API oficial para tendencias, catálogo técnico, tarifas dinámicas y órdenes/publicaciones propias + registro curado *Human-in-the-Loop* para precios competidores de referencia en Colombia).*
* **Decisión que depende de esta fase:** Se descarta el scraping masivo evasivo (muro `/gz/account-verification` y riesgo de bloqueo de cuenta) y se adopta la Arquitectura Híbrida tras aprobación del revisor final.

---

## 🔹 Fase 2: Captura diaria (TRM + Señales Meli) y Flujo de Precios de Referencia *(Completada — Aprobada)*

* **Objetivo:** Empezar a acumular series de tiempo reales de las fuentes viables (TRM oficial y señales de demanda/tarifas de Mercado Libre) y habilitar el flujo estructurado para registrar precios competidores de referencia en Colombia sin sobrescribir historial.
* **Por qué aquí:** Las tendencias diarias de Mercado Libre de hoy no se pueden recuperar mañana; la TRM histórica sí es recuperable y conviene dejarla automatizada. Al mismo tiempo, necesitamos el historial de precios observados en Colombia antes de cruzarlo con costos internacionales.

### Qué se construyó:
- [x] `src/currency.py`: Descarga histórica completa y captura diaria de la TRM oficial desde `datos.gov.co` (`8.404` registros en `fx_rates`).
- [x] `src/collect_meli.py`: Captura diaria por API oficial de:
  1. Tendencias diarias generales (`MCO`), de Computación (`MCO1648`) y radar multi-sector (`MCO1000`, `MCO1144`, `MCO1246`, `MCO175794`) $\rightarrow$ tabla `meli_trends`.
  2. Métricas de volumen/saturación de categorías foco y multi-sector (`MCO1693`, `MCO1694`, `MCO430796`, `MCO447778`, `MCO1648`, `MCO1000`, `MCO1246`, `MCO175794`) $\rightarrow$ `meli_category_snapshots`.
  3. Cotizaciones oficiales de comisión (`/sites/MCO/listing_prices`) para todas las categorías configuradas $\rightarrow$ `listing_fee_quotes`.
  4. Publicaciones propias (`ELRAYOTECH`, `/items/{my_id}`) $\rightarrow$ `ml_listings` + `ml_listing_snapshots`.
- [x] `src/reference_prices.py` + `src/capture_bridge.py` + `data/reference_prices.csv`: Flujo asistido (*Human-in-the-Loop*, CLI `wizard`/`add`/`import` + Bookmarklet Chrome 1-clic) para registrar precios competidores en Colombia con historial acumulativo y **señales estructuradas de demanda real y tráfico orgánico sin Ads** (`sold_badge_min`, `is_best_seller`, `competitor_uses_ads`).
- [x] `src/signals_report.py`: Reporte consolidado de tendencias Top 1–10 rotativas, saturación por categoría y puntaje orgánico sin Ads.
- [x] `src/daily_job.py` + `scripts/register_daily_task.ps1`: Orquestador diario con logs rotativos (`logs/daily_job.log`) y tarea programada Windows (`MeliArbitrageDailyJob`) + `32` pruebas unitarias pasando en `pytest`.

### Cómo se hizo:
1. [x] Se cargó el historial completo de la TRM en `fx_rates` y se automatizó la sincronización diaria.
2. [x] Se cargó la canasta piloto inicial de **14 referencias reales de hardware PC** (RAM, SSD, monitores, CPU, Wi-Fi 6) en `data/reference_prices.csv` y `data/meli.db`, enriquecida con `sold_badge_min` y `is_best_seller`.
3. [x] Se garantizó almacenamiento de payloads crudos en `data/raw/` (UTC) e inserción *append-only* en SQLite (**nunca sobrescribir historial**).
4. [x] Se amplió el radar diario en `config.yaml` a categorías multi-sector (`MCO1000`, `MCO1144`, `MCO1246`, `MCO175794`) y cotizaciones completas de comisiones por categoría.
5. [x] Se verificó ejecución autónoma continua de **10 días UTC consecutivos (`2026-12-06` a `2026-12-15`)** con `0` errores y rotación automática de tokens OAuth.

* **Listo cuando:**
  1. [x] Las capturas automáticas (TRM en `fx_rates`, tendencias `/trends/MCO` y categorías configuradas, snapshots de categorías y datos propios) corren de forma autónoma durante **5+ días seguidos** sin errores críticos (**10 días verificados**).
  2. [x] El flujo curado de precios de referencia (`reference_prices`) valida, guarda y conserva historial (sin sobrescritura) e incorpora señales de demanda comprobada y competencia sin Ads.

---

## 🔹 Fase 3: Calculadora de costo puesto en Colombia y TRM de quiebre *(Completada — Calibrada con ventas reales)*

* **Objetivo:** Que el sistema calcule con precisión cuánto cuesta realmente un producto puesto en destino y cuánto margen neto deja **bajo operación orgánica (`ads = 0` por defecto)**, consultando la tarifa real de Mercado Libre por sector/precio y aplicando el régimen DIAN exacto según origen y tope USD.
* **Por qué aquí:** Es el corazón financiero del proyecto. El punto de quiebre del dólar no se puede calcular sin esta calculadora; va antes que cualquier señal cambiaria o búsqueda automática de proveedores.

### Ajustes incorporados tras conclusiones de Fases 1 y 2:
1. **Comisiones multi-sector reales (confirmado empíricamente en Fase 2):** En `listing_fee_quotes` ya se midió que `MCO175794` (Herramientas) cobra `14.0% / 17.0%`, Computación (`MCO1648`/`MCO1694`) `15.5% / 18.5%` y `MCO1246` (Belleza) `16.5% / 19.5%`. Por tanto, `costing.py` consultará `/sites/MCO/listing_prices` por escenario (`Clásica` vs `Premium`), verificando además `fixed_fee` en precios bajos (`< $90.000`).
2. **Régimen aduanero DIAN por origen y tope `$200 USD` (hallazgo de `docs/proveedores_investigacion.md`):**
   * `US_UNDER_200` (EE. UU. TLC, FOB $\le \$200$ USD): `0% arancel + 0% IVA`.
   * `NON_US_UNDER_200` (China / AliExpress, FOB $\le \$200$ USD): `0% arancel + 19% IVA` sobre CIF.
   * `OVER_200` (cualquier origen $> \$200$ USD): `10% arancel + 19% IVA` sobre CIF.
   * Esto permite comparar en igualdad de condiciones proveedores de EE. UU. vs China (el `19% IVA` en China puede anular un descuento aparente).
3. **Modelo financiero orgánico sin Ads por defecto (`ad_spend_rate = 0.0`):** Prioriza rentabilidad sin pagar pauta, comparando margen en **Clásica** vs **Premium** y considerando envío Full/local.
4. **Control de rotación:** Un margen alto sin ventas reales no aprueba; el modelo expondrá los campos financieros listos para filtrarse por `sold_badge_min` y `organic_score` en Fase 4.

### La Fórmula Financiera (por escenario y régimen aduanero):
* **Costo puesto en USD ($K$):**
  $$K = \text{Precio\_USD} + \text{Tax\_Origen\_USD} + \text{Flete\_Intl\_USD} + \text{Impuestos\_Import\_USD}(K_{\text{CIF}}, \text{origen})$$
* **Utilidad neta (orgánica por defecto, con $c_{\text{ads}} = 0$):**
  $$U = P \cdot (1 - c_{\text{meli}} - r_{\text{ret}} - c_{\text{ads}} - r_{\text{prov}}) - F_{\text{fijo+envío}} - O_{\text{empaque+local}} - K \cdot \text{TRM}_{\text{ef}}$$
* **Margen neto:**
  $$M = \frac{U}{P}$$
* **TRM Efectiva de Quiebre** (dólar efectivo máximo para cumplir el margen mínimo $m_{\min}$):
  $$\text{TRM}_{\text{ef}}^* = \frac{P \cdot (1 - c_{\text{meli}} - r_{\text{ret}} - c_{\text{ads}} - r_{\text{prov}} - m_{\min}) - F_{\text{fijo+envío}} - O_{\text{empaque+local}}}{K}$$
* **TRM Oficial de Quiebre:**
  $$\text{TRM}^* = \frac{\text{TRM}_{\text{ef}}^*}{1 + \text{sobrecosto}}$$

Donde:
* $P$ = Precio objetivo de venta en Mercado Libre (COP).
* $c_{\text{meli}}$ = Comisión porcentual exacta según `(category_id, P, listing_type_id)` vía `/sites/MCO/listing_prices` + caché en `listing_fee_quotes`.
* $r_{\text{ret}}$ = Retenciones automáticas retenidas por Mercado Pago (`withholding_tax_rate = 0.01914` conservador: `1.50%` ReteFuente + `0.414%` ReteICA en pagos con tarjeta, `1.50%` en `account_money`).
* $c_{\text{ads}}$ = Tasa de pauta publicitaria (`0.0` por defecto bajo estrategia orgánica; parametrizable en simulaciones).
* $r_{\text{prov}}$ = Provisión por riesgo/devoluciones/garantía (`3%` en `config.yaml`).
* $F_{\text{fijo+envío}}$ = Cargo fijo de Meli en tickets bajos (`$0` verificado entre `$30k–$150k` en categorías foco) + costo de envío asumido por el vendedor (`/users/{id}/shipping_options/free`).
* $O_{\text{empaque+local}}$ = Empaque y transporte/casillero local en Colombia.
* $\text{TRM}_{\text{ef}}$ = TRM oficial $\times (1 + \text{sobrecosto tarjeta/medio de pago})$.

### Qué se construyó:
- [x] `src/costing.py`: Cálculo de Landed Cost multi-origen (EE. UU. vs China / `<= $200` vs `> $200`), consulta/caché de tarifa dinámica (`/sites/MCO/listing_prices`) y envíos (`/users/{id}/shipping_options/free`), retenciones reales, simulador Clásica vs Premium, margen neto, TRM de quiebre y `sync_meli_orders_to_db`.
- [x] `tests/test_costing.py`: `6` pruebas automáticas (`pytest`, total `38 passed`) cubriendo los 3 regímenes DIAN, prioridad API/SQLite/config, envíos, comparativa Clásica vs Premium e invariante exacto de TRM de quiebre.
- [x] `notebooks/02_calibracion_ventas_reales.ipynb`: Ejecutado y validado con las 3 ventas reales de hardware PC (`Monitor AOC 27"` y 2x `RAM Puskill 32GB`).

### Cómo se hizo:
1. [x] Se verificaron escalones de `/sites/MCO/listing_prices` (`$30k–$150k`) confirmando `fixed_fee = $0` y diferencias reales por sector (`MCO1656` 12.5%, `MCO175794` 14%, `MCO90069` 15%, `MCO1694`/`MCO1648` 15.5%, `MCO1246` 16.5%), además del costo exacto de envío en `/users/{id}/shipping_options/free`.
2. [x] Se importaron las 4 órdenes pagadas de `ELRAYOTECH` a `orders` (`sync_meli_orders_to_db`) y se cargaron los costos reales de compra en Amazon Global Direct (`2026-10-07`, TRM oficial `$3.216,01`, Monitor `$175.63 USD`, RAM `$175.99 USD`, `$0` envío/arancel bajo TLC $\le \$200$).
3. [x] Se descubrieron las retenciones reales en `/collections/{id}` (`1.50%` ReteFuente y `0.414%` ReteICA en tarjeta) y se incorporaron en `config.yaml` (`withholding_tax_rate: 0.01914`) y `src/costing.py`.
4. [x] Al comparar el modelo contra las 3 ventas reales de hardware en `notebooks/02_calibracion_ventas_reales.ipynb`, la diferencia fue de **`$0.00` a `$0.40 COP`**.

* **Listo cuando:** La calculadora consulta y guarda la tarifa aplicable por escenario multi-sector, distingue correctamente EE. UU. vs China (`<= $200` / `> $200` USD) y reproduce el margen real de las ventas históricas de Julián con una diferencia pequeña y explicable. *(Cumplido: error `$0.00–$0.40 COP` sobre las 3 ventas reales de hardware).*

---

## 🔹 Fase 4: Lado de costos, emparejamiento y primera Ficha de Oportunidad

* **Objetivo:** Que el sistema te muestre productos concretos para comprar, con su margen y proveedor óptimo, cruzando proveedores internacionales contra los precios de referencia locales.
* **Por qué aquí:** Ya se tienen las señales de demanda y precios de referencia (Fase 2) y la calculadora calibrada (Fase 3). Falta automatizar la oferta internacional y el vínculo entre ambas.

### Qué se construye:
- `src/sources/ebay.py`: Conector oficial vía **eBay Browse API** (`Client Credentials`, condición estricta `NEW`, incluyendo tienda oficial de Newegg en eBay y vendedores Top-Rated).
- `src/sources/amazon_watchlist.py`: Revisor de precios para tu **lista curada de ASINs** (captura asistida / Playwright o puente Chrome sin bloqueos) y tiendas US sin API pública (`B&H Photo`, `Walmart`, `Monoprice`).
- `src/sources/deals_feed.py`: Radar gratuito multi-tienda vía RSS (`Slickdeals`, `r/buildapcsales`, `DealNews`) cubriendo **Amazon, Newegg, B&H, Woot, Walmart y ofertas multi-sector**.
- `src/sources/china_watchlist.py` *(o módulo unificado en `src/sources/`)*: Seguimiento curado en **AliExpress Choice / Top Brand** y **Temu** (condición estricta `new`, aplicando automáticamente el **19% de IVA DIAN** en `costing.py` y bloqueando Temu en componentes internos críticos como RAM/SSD/CPU por riesgo de falsificaciones).
- `data/watchlist.csv`: Lista unificada de productos vigilados (hardware PC + candidatos multi-sector).
- `data/matches.csv` / tabla `product_matches`: Equivalencias **curadas manualmente por Julián** entre `source_products` y `reference_prices.product_key` (esquema migrado).
- `src/opportunities.py`: Cruza oferta internacional (EE. UU. y China), `reference_prices`, tarifa dinámica Meli y TRM para generar fichas orgánicas sin Ads.

### Cómo se hace:
1. Cubrir el abanico multi-proveedor en **solo producto nuevo (`condition = 'new'`)**:
   * **EE. UU. (0% IVA $\le \$200$ USD TLC):** Amazon US, eBay US Oficial (incluye Newegg en eBay), B&H Photo, Woot!, Walmart y Monoprice.
   * **China (+19% IVA DIAN en `costing.py`):** AliExpress Choice / Top Brand (accesorios, herramientas, gadgets, marcas chinas oficiales) y Temu (únicamente accesorios/hogar/multi-sector no crítico; excluido para RAM/SSD/CPU).
2. Para cada producto priorizado de la Watchlist (orientado por las tendencias de Fase 2 y tu conocimiento técnico), buscar el equivalente y emparejarlo por **número de parte, modelo y capacidad**, aprobado por Julián en `product_matches`.
3. Calcular para cada pareja el margen neto sin Ads y la TRM de quiebre usando los precios vigentes en `reference_prices` y el régimen DIAN exacto según país de origen.
4. Generar la **Ficha de Oportunidad** (en `opportunities` y `reports/`): producto, link de compra, proveedor y origen (`US`/`CN`), precio origen, costo puesto, precio de referencia en Meli, tarifa Meli aplicable, margen neto, TRM de quiebre, señal de demanda (`sold_badge_min` / `organic_score`) y nivel de confianza.

* **Listo cuando:** El sistema produce una lista de al menos 10 fichas para tu canasta vigilada y tú las revisas y apruebas o descartas.

---

## 🔹 Fase 5: Panel, alertas y reglas del dólar

* **Objetivo:** Que el sistema sirva en el día a día desde el celular y que las reglas del dólar estén respaldadas por datos.

### Qué se construye:
- `app/dashboard.py` en Streamlit: Tabla de oportunidades, actualización rápida de precios de referencia locales, botones de aprobar/rechazar y gráficos de TRM y tendencias.
- `src/telegram_bot.py`: Alertas al celular cuando una oportunidad supera el margen mínimo.
- `src/fx_rules.py`: Reglas del dólar.
- `notebooks/03_backtest_dolar.ipynb`.

### Cómo se hace:
1. Mostrar la distancia entre la TRM actual y la TRM de quiebre (margen de seguridad).
2. Incluir medias móviles de 20 y 50 días como **indicador informativo**, no orden ciega.
3. Realizar backtesting de las reglas del dólar comparadas contra una compra periódica fija.
4. Registrar el histórico de aprobaciones y rechazos de Julián para retroalimentar el sistema.

* **Listo cuando:** Recibes alertas reales en Telegram y puedes sustentar con datos empíricos si una regla del dólar aporta o no rentabilidad.

---

## 🔹 Fase 6: Automatización por partes y ampliación

* **Criterio de entrada:** Solo se inicia si las fases 1 a 5 demostraron alta efectividad y rentabilidad. Se ejecuta de menor a mayor riesgo:

1. Actualización automática de precios de tus publicaciones según costo y TRM del día.
2. Publicación de nuevos productos aprobados por ti vía API de Mercado Libre.
3. Seguimiento de pedidos y avisos de ventas.
4. Apoyo para impresión de etiquetas y despacho.
5. Ampliación: nuevos proveedores (Newegg, AliExpress Choice, Woot), nuevas categorías, emparejamiento automático con PLN, optimización de presupuesto (Problema de la Mochila), expansión del radar de "gangazos" fuera de tecnología y publicaciones en Facebook Marketplace.
6. **Compra automática: la última.** Con tope diario de capital y autorización previa.

---

## 📌 Supuestos Operativos Validados
* **Condición de producto:** Solo producto nuevo (cero reacondicionados ni usados).
* **Nicho inicial y expansión:** Sector de Computación y PC (`MCO1648`: piloto inicial con Memorias RAM `MCO1694`, SSDs, procesadores, monitores y periféricos) + radar multi-sector activo en tendencias/tarifas (`MCO` general, `MCO1000` Electrónica/Audio, `MCO1144` Videojuegos, `MCO1246` Belleza, `MCO175794` Herramientas) para detectar "gangazos" de alta rotación fuera de tecnología.
* **Estrategia comercial orgánico-primero:** Cero gasto en publicidad (`ads = 0`) por defecto; prioridad a productos con demanda comprobada (`sold_badge_min`, tendencias persistentes) y ventaja competitiva vía entrega local/Full frente a vendedores sin Full o `Compra Internacional`.
* **Proveedores iniciales (Fase 4, condición `NEW`):**
  * **EE. UU. (0% IVA/arancel $\le \$200$ USD TLC):** Amazon US, eBay US Oficial (incluyendo tienda oficial de Newegg), B&H Photo, Woot!, Walmart y Monoprice + radar RSS multi-tienda (`Slickdeals` / `r/buildapcsales`).
  * **China (+19% IVA DIAN $\le \$200$ USD):** AliExpress Choice / Top Brand y Temu (restringido a accesorios no críticos y gangazos multi-sector; bloqueado en RAM/SSD/CPU por riesgo de falsificaciones).
* **Canales:** Mercado Libre como canal central; Facebook Marketplace como tarea manual de apoyo publicitario.
* **Parámetros:** Margen mínimo y valores de respaldo centralizados en `config.yaml`; tarifas reales de Mercado Libre consultadas por escenario vía API en Fase 3.
