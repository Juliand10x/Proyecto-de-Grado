# 🚀 Plan Maestro de Implementación: Arbitraje Comercial Basado en Datos
**Proyecto de Grado / Emprendimiento Tecnológico en Ciencia de Datos**  
**Autor:** Julián Duarte  
**Institución:** Universidad Externado de Colombia  
**Versión:** 4.1 (Ajustado tras Auditoría Empírica de Fase 1 y Revisión Final)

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

## 🔹 Fase 1: Refuerzo de la base y exploración de la API de Mercado Libre *(Completada — en revisión)*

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

## 🔹 Fase 2: Captura diaria (TRM + Señales Meli) y Flujo de Precios de Referencia

* **Objetivo:** Empezar a acumular series de tiempo reales de las fuentes viables (TRM oficial y señales de demanda/tarifas de Mercado Libre) y habilitar el flujo estructurado para registrar precios competidores de referencia en Colombia sin sobrescribir historial.
* **Por qué aquí:** Las tendencias diarias de Mercado Libre de hoy no se pueden recuperar mañana; la TRM histórica sí es recuperable y conviene dejarla automatizada. Al mismo tiempo, necesitamos el historial de precios observados en Colombia antes de cruzarlo con costos internacionales.

### Qué se construye:
- `src/currency.py`: Descarga histórica completa y captura diaria de la TRM oficial desde `datos.gov.co` en la tabla `fx_rates`.
- `src/collect_meli.py`: Captura diaria por API oficial de:
  1. Tendencias en Colombia (`/trends/MCO`) y en Computación (`/trends/MCO/MCO1648`) $\rightarrow$ nueva tabla `meli_trends`.
  2. Métricas de volumen de categorías foco (`/categories/MCO1694`, `MCO430796`, `MCO1648`, etc.).
  3. Especificaciones de catálogo (`/products/{id}`) y cotizaciones de comisión (`/sites/MCO/listing_prices`) para productos vigilados.
  4. Publicaciones propias (`/items/{my_id}` en `ml_listings`) y órdenes propias (`/orders/search`).
- `src/reference_prices.py` + `data/reference_prices.csv` (y tabla `reference_prices` en `data/meli.db`): Flujo asistido (*Human-in-the-Loop*) para registrar precios de referencia competidores observados en Colombia (producto, precio mínimo observado, precio promedio/líder, si usa Full, fecha y notas) con validación e historial acumulativo (sin sobrescritura).
- Ampliación de esquema en `src/database.py` (tablas `meli_trends`, `reference_prices`, `listing_fee_quotes`) + pruebas unitarias en `tests/`.
- Programador de tareas diario (Windows Task Scheduler / APScheduler) con `logging` de ejecuciones y errores.

### Cómo se hace:
1. Cargar el historial completo de la TRM en `fx_rates` y dejar programada la actualización diaria.
2. Empezar la captura de tendencias y el registro de precios de referencia con una **canasta piloto de hardware de PC** (memorias RAM DDR4/DDR5, ~10-15 referencias), auditando a mano la calidad de cada registro. *(No se asume que las tendencias o el catálogo equivalen a un censo de publicaciones de RAM).*
3. Guardar siempre las respuestas crudas en `data/raw/` (UTC) e insertar nuevas filas con timestamp en SQLite (**nunca sobrescribir historial**).
4. Agregar `logging` estructurado para detectar caídas de red, tokens vencidos o fallos de validación.
5. Una vez estable la canasta piloto, ampliar a SSDs, monitores portátiles y periféricos de Computación (`MCO1648`).

* **Listo cuando:**
  1. Las capturas automáticas (TRM en `fx_rates`, tendencias `/trends/MCO` y `/trends/MCO/MCO1648`, categorías y datos propios) corren de forma autónoma durante **5 días seguidos** sin errores críticos, dejando respaldo crudo en `data/raw/` y series coherentes en `data/meli.db`.
  2. El flujo curado de precios de referencia (`reference_prices`) valida, guarda y conserva historial (sin sobrescritura) para la canasta piloto inicial de hardware PC.

---

## 🔹 Fase 3: Calculadora de costo puesto en Colombia y TRM de quiebre

* **Objetivo:** Que el sistema calcule con precisión cuánto cuesta realmente un producto puesto en destino y cuánto margen neto deja, consultando la tarifa real aplicable de Mercado Libre por escenario.
* **Por qué aquí:** Es el corazón financiero del proyecto. El punto de quiebre del dólar no se puede calcular sin esta calculadora; va antes que cualquier señal cambiaria.

### La Fórmula Financiera:
* **Utilidad neta:**
  $$U = P \cdot (1 - c) - F - O - K \cdot \text{TRM}_{\text{ef}}$$
* **Margen neto:**
  $$M = \frac{U}{P}$$
* **TRM Efectiva de Quiebre** (dólar efectivo máximo para cumplir el margen mínimo $m_{\min}$):
  $$\text{TRM}_{\text{ef}}^* = \frac{P \cdot (1 - c - m_{\min}) - F - O}{K}$$
* **TRM Oficial de Quiebre:**
  $$\text{TRM}^* = \frac{\text{TRM}_{\text{ef}}^*}{1 + \text{sobrecosto}}$$

Donde:
* $P$ = Precio de venta en Mercado Libre (COP).
* $c$ = Comisión porcentual exacta de Mercado Libre para ese escenario `(category_id, P, listing_type_id)`, consultada vía `/sites/MCO/listing_prices` y persistida (usando `config.yaml` solo como respaldo offline).
* $F$ = Costos fijos por venta en pesos (cargo fijo reportado por `listing_prices` + costo de envío gratis asumido según tabla logística).
* $O$ = Otros costos en pesos independientes del dólar (empaque, courier local, provisión de riesgo/garantía, retenciones si aplican).
* $K$ = Costo del producto puesto en Colombia expresado **en dólares** (precio compra origen + sales tax + flete internacional en USD + arancel proporcional).
* $\text{TRM}_{\text{ef}}$ = TRM oficial $\times (1 + \text{sobrecosto tarjeta/medio de pago})$.

### Qué se construye:
- `src/costing.py`: Funciones de consulta/caché de tarifa dinámica (`/sites/MCO/listing_prices`), costo puesto, margen y TRM de quiebre analítica.
- `tests/test_costing.py`: Pruebas automáticas (`pytest`) con casos conocidos y distintos rangos de precio/categoría.
- `notebooks/02_calibracion_ventas_reales.ipynb`.

### Cómo se hace:
1. Confirmar con fuentes oficiales (DIAN y courier/Amazon Direct) aranceles e IVA vigentes en importaciones pequeñas (< $200 USD / TLC y > $200 USD).
2. Cargar en la tabla `orders` tus **ventas reales históricas** (apoyados en `/orders/search` y tus comprobantes bancarios/de envío) con todos los costos reales que pagaste.
3. Consultar y guardar la tarifa real de `/sites/MCO/listing_prices` para cada escenario en lugar de asumir un porcentaje fijo universal.
4. Correr la calculadora sobre esas ventas reales y comparar margen calculado vs. margen real; calibrar `config.yaml` hasta que la diferencia sea mínima y explicable.
5. Parametrizar la tasa real de sobrecosto de tu medio de pago.

* **Listo cuando:** La calculadora consulta y guarda la tarifa aplicable por escenario y reproduce el margen real de tus ventas pasadas con una diferencia pequeña y explicable.

---

## 🔹 Fase 4: Lado de costos, emparejamiento y primera Ficha de Oportunidad

* **Objetivo:** Que el sistema te muestre productos concretos para comprar, con su margen y proveedor óptimo, cruzando proveedores internacionales contra los precios de referencia locales.
* **Por qué aquí:** Ya se tienen las señales de demanda y precios de referencia (Fase 2) y la calculadora calibrada (Fase 3). Falta automatizar la oferta internacional y el vínculo entre ambas.

### Qué se construye:
- `src/sources/amazon_watchlist.py`: Revisa precios de una **lista de ASINs** preseleccionada.
- `src/sources/ebay.py`: Consulta la API oficial de eBay (solo producto nuevo).
- `data/watchlist.csv`: Lista de productos vigilados (hardware PC + eventuales candidatos puntuales).
- `data/matches.csv` / tabla `product_matches`: Equivalencias **curadas manualmente por Julián** entre el producto proveedor y el precio de referencia en Colombia (`reference_prices`).
- `src/opportunities.py`: Cruza oferta internacional, `reference_prices`, tarifa dinámica Meli y TRM para generar fichas.

### Cómo se hace:
1. Comenzar con **dos proveedores**: Amazon (Watchlist) y eBay (solo nuevo).
2. Para cada producto priorizado de la Watchlist (orientada por las tendencias de Fase 2 y tu conocimiento técnico de hardware PC), buscar el equivalente y emparejarlo por **número de parte, modelo y capacidad**, aprobado por Julián.
3. Calcular para cada pareja el margen neto y la TRM de quiebre usando los precios de referencia vigentes en `reference_prices`.
4. Generar la **Ficha de Oportunidad**: producto, link de compra, precio en origen, costo puesto, precio de referencia sugerido en Meli, tarifa Meli aplicable, margen neto, TRM de quiebre y nivel de confianza.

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
* **Nicho inicial:** Sector de Computación y PC (`MCO1648`: piloto inicial con Memorias RAM `MCO1694`, ampliando luego a SSDs, monitores y periféricos), manteniendo flexibilidad para evaluar oportunidades puntuales ("gangazos") en otros sectores.
* **Proveedores iniciales:** Amazon US y eBay Oficial.
* **Canales:** Mercado Libre como canal central; Facebook Marketplace como tarea manual de apoyo publicitario.
* **Parámetros:** Margen mínimo y valores de respaldo centralizados en `config.yaml`; tarifas reales de Mercado Libre consultadas por escenario vía API en Fase 3.
