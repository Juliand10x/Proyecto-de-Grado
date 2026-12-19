# ⏱️ Bitácora de Ingeniería y Línea de Tiempo del Proyecto
**Proyecto de Grado / Emprendimiento en Ciencia de Datos**  
**Autor:** Julián Duarte  
**Institución:** Universidad Externado de Colombia  
**Repositorio:** [Juliand10x/Proyecto-de-Grado](https://github.com/Juliand10x/Proyecto-de-Grado)

Este documento es el **diario de ingeniería vivo** del proyecto. Registra cronológicamente cada hito completado, las decisiones técnicas adoptadas, los contratiempos u obstáculos encontrados en el camino y la solución de ingeniería aplicada para superarlos.

---

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                LÍNEA DE TIEMPO DEL PROYECTO                            │
│                                                                                        │
│  23 Nov 2026           27 Nov 2026                     29 Nov 2026                     │
│  [Hito 0: Cimientos] ─> [Hito 1: Auditoría Meli] ────> [Hito 2: OpenPlatform & OAuth]  │
│  • Git & .venv          • SQLite (6 tablas)             • Bloqueo DevCenter Meli       │
│  • Roadmap inicial      • PolicyAgent 403 descubierto   • Catch-22 de soporte resuelto │
│  • Human-in-the-Loop    • MCO1694 RAM mapeada           • Formulario oficial radicado  │
│                         • 4 tests pytest                • Cliente OAuth auto-refresh   │
│                                                         • 8 tests pytest pasando       │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 🗓️ Hito 0: Concepción Estratégica, Cimientos y Entorno
* **Fecha:** 23 de Noviembre, 2026
* **Fase del Roadmap:** Fase 0 (Cimientos)
* **Objetivo:** Pasar de una idea informal de reventa a un **Sistema de Soporte a la Toma de Decisiones (DSS)** con rigor académico para la Universidad Externado.

### 🟢 Pasos Exitosos:
1. **Definición del Modelo de Negocio:**
   * Enfoque en arbitraje algorítmico transfronterizo: comprar en el exterior y revender en Mercado Libre Colombia (canal central para ganar reputación de vendedor y MercadoLíder) usando Facebook Marketplace únicamente como embudo de visibilidad gratuita.
   * Filosofía **Human-in-the-Loop**: el software actúa como analista que emite *Fichas de Oportunidad* accionables y Julián toma la decisión final de compra con base en su conocimiento técnico de hardware de PC.
   * Portafolio definido: 75% Hardware de PC (RAM, SSD, monitores) y 25% "Cazador de Productos Estrella" fuera de tecnología.
2. **Configuración del Entorno de Desarrollo:**
   * Entorno virtual `.venv` configurado con Python 3.11.
   * Instalación de librerías esenciales: `requests`, `pandas`, `openpyxl`, `matplotlib`, `seaborn`, `jupyterlab`, `python-dotenv`.
   * Estructura modular inicial de carpetas creada (`data/`, `src/`, `notebooks/`, `reports/`).
   * Repositorio Git vinculado y subido a GitHub: `git@github.com:Juliand10x/Proyecto-de-Grado.git`.

### 🔴 Contratiempos Encontrados y Soluciones:
* **Obstáculo 0.1: Fallo en el commit inicial por identidad de Git desconocida.**
  * *Síntoma:* Al ejecutar el primer commit, Git abortó con el error: `fatal: unable to auto-detect email address (got 'sduar@PortatilJD.(none)')`.
  * *Causa:* La máquina local no tenía configuradas las variables globales `user.name` y `user.email`.
  * *Solución de ingeniería:* Se configuró la identidad local en el repositorio para Julián Duarte (`Juliand10x@users.noreply.github.com`), permitiendo versionar de forma limpia y profesional.
* **Obstáculo 0.2: Ambigüedad en la estrategia de proveedores.**
  * *Síntoma:* El plan inicial se centraba casi exclusivamente en Amazon, dejando de lado la flexibilidad de precios del mercado global.
  * *Solución de ingeniería:* Se evolucionó la arquitectura a un **Motor Multi-Proveedor** que compara de forma simultánea Amazon US, Newegg, AliExpress Choice, eBay Refurbished y Woot, normalizando costos de flete y entrega.

---

## 🗓️ Hito 1: Rigor Metodológico, Base de Datos y Primera Auditoría Empírica
* **Fecha:** 27 de Noviembre, 2026
* **Fase del Roadmap:** Fase 1 (Refuerzo de la base y exploración de API)
* **Objetivo:** Blindar el proyecto contra errores costosos, establecer reglas de trabajo inquebrantables e inicializar el esquema de datos.

### 🟢 Pasos Exitosos:
1. **Gobernanza y Reglas de Trabajo ([AGENTS.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/AGENTS.md)):**
   * Se establecieron las 6 Reglas de Trabajo Obligatorias (1 fase a la vez, 1 commit por tarea, nada de claves en código, parámetros en `config.yaml`, pruebas en `pytest` y datos crudos inmutables).
2. **Centralización de Parámetros ([config.yaml](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/config.yaml)):**
   * Se configuraron todas las variables financieras (comisiones de Meli del 13%, margen neto mínimo del 20%, spread de tarjeta del 2%, flete de casillero por libra de \$18.000 COP y costo de empaque).
3. **Persistencia Relacional ([src/database.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/database.py)):**
   * Se creó e inicializó la base de datos SQLite `data/meli.db` con 6 tablas (`ml_listings`, `source_products`, `product_matches`, `fx_rates`, `opportunities`, `orders`), claves foráneas activas e índices de búsqueda.
4. **Pruebas Automatizadas Iniciales ([tests/test_database.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/tests/test_database.py)):**
   * Suite de pruebas con `pytest` verificando creación de tablas, inserción de publicaciones e integridad referencial.

### 🔴 Contratiempos Encontrados y Soluciones:
* **Obstáculo 1.1: Error de importación en `pytest`.**
  * *Síntoma:* `pytest` fallaba con `ModuleNotFoundError: No module named 'src'`.
  * *Causa:* El ejecutor de pruebas de Python en Windows no reconocía la carpeta raíz en el `sys.path`.
  * *Solución de ingeniería:* Se creó `src/__init__.py` y el archivo de configuración `pytest.ini` con `pythonpath = .`, resolviendo de forma permanente el descubrimiento de módulos.
* **Obstáculo 1.2: El Gran Hallazgo de la API de Mercado Libre (Bloqueo de PolicyAgent).**
  * *Síntoma:* Al ejecutar la auditoría empírica con `src/meli_probe.py`, los endpoints de búsqueda (`/sites/MCO/search`) y detalle de producto (`/items/{id}`) devolvieron `HTTP 403 Forbidden` con el mensaje:
    `"blocked_by": "PolicyAgent", "code": "PA_UNAUTHORIZED_RESULT_FROM_POLICIES"`.
  * *Causa:* Mercado Libre cerró las consultas públicas anónimas. El firewall interno exige obligatoriamente un `access_token` en la cabecera `Authorization`.
  * *Impacto positivo:* Este contratiempo validó por qué la Fase 1 era obligatoria: evitó construir código que hubiera fallado en producción.
  * *Resultado salvado:* El endpoint de categorías sí resultó ser abierto. Se mapeó exitosamente la categoría de **Memorias RAM (`MCO1694`)**, confirmando la existencia de **9.874 publicaciones activas** en Colombia en ese momento.
  * *Documentación:* Se redactó [docs/api_meli_hallazgos.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/docs/api_meli_hallazgos.md) y se creó el notebook interactivo [notebooks/01_exploracion_api_meli.ipynb](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/notebooks/01_exploracion_api_meli.ipynb).

---

## 🗓️ Hito 2: El Reto de OpenPlatform y la Construcción del Cliente OAuth
* **Fecha:** 29 de Noviembre, 2026
* **Fase del Roadmap:** Fase 1 (Tramitación de credenciales y cliente API)
* **Objetivo:** Tramitar las credenciales oficiales de desarrollador en Mercado Libre y construir el cliente de autenticación.

### 🔴 Contratiempos Encontrados y Soluciones:
* **Obstáculo 2.1: Botón "+ Crear nueva aplicación" deshabilitado.**
  * *Síntoma:* En el portal `developers.mercadolibre.com.co`, al intentar crear la app, el botón estaba bloqueado con el tooltip: *"No tenés permiso para crear aplicaciones. Contactá al equipo de OpenPlatform"*.
  * *Causa:* Nueva política de Mercado Libre (2024-2026) que restringe el registro automático a cuentas personales sin verificación previa.
* **Obstáculo 2.2: Bucle / Callejón sin salida en el formulario de soporte.**
  * *Síntoma:* Al intentar pedir soporte bajo la categoría "Autenticación", el formulario exigía obligatoriamente ingresar un `APP ID` existente que estuviera registrado en su base de datos. Como no teníamos aplicación, el formulario no permitía avanzar.
  * *Solución de ingeniería:* Julián logró localizar el formulario oficial directo: **"Application Creation Request — Mercado Libre"**.
* **Obstáculo 2.3: Definición del alcance y riesgo de rechazo en el formulario.**
  * *Causa:* Si se explicaba que la app era para "arbitraje comercial" o se compartía el repositorio de GitHub donde se habla de Amazon y scraping, el revisor humano de Mercado Libre rechazaría la solicitud de inmediato por términos de servicio.
  * *Solución de ingeniería:* 
    * Se identificó el usuario oficial de la cuenta como `ELRAYOTECH`.
    * Se seleccionó la modalidad **Personal use (In-house)** y **Manage product listings**.
    * Se redactó la justificación técnica en inglés orientada a la sincronización interna de catálogo, stock y precios del vendedor.
    * Se configuró la URL obligatoria `https://localhost/callback`.
    * Se dejó en blanco el campo opcional de demo para no exponer el repositorio antes de tiempo.
    * **Resultado:** Formulario radicado formalmente ante Mercado Libre (plazo de revisión: hasta 10 días hábiles).

### 🟢 Pasos Exitosos:
1. **Investigación de los 10 Enlaces Oficiales ([docs/api_meli_guia_tecnica.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/docs/api_meli_guia_tecnica.md)):**
   * Se descargaron y analizaron los 10 enlaces oficiales compartidos por Julián: ciclo OAuth 2.0 (token de 6 horas y `refresh_token`), manejo oficial de errores 403, usuarios test (`/users/test_user`), control de rate limits (HTTP 429) y directrices in-house.
2. **Construcción del Cliente Oficial ([src/meli_client.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/meli_client.py)):**
   * Generación de URL de login OAuth.
   * Intercambio de código de autorización por tokens.
   * **Mecanismo de Auto-Refresh Inteligente:** Si la API devuelve un HTTP 401 por token expirado, el cliente renueva el token automáticamente con el `refresh_token` y reintenta la consulta sin detener la ejecución.
   * Manejo automático de cuotas y pausas en HTTP 429 (`Retry-After`).
   * Métodos de consulta de catálogo y creación de usuarios de prueba.
3. **Suite de Pruebas Unitarias ([tests/test_meli_client.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/tests/test_meli_client.py)):**
   * 4 pruebas unitarias con mocks simulando respuestas de Mercado Libre y renovación de credenciales.
   * **Resultado de pruebas:** 8 pruebas de 8 pasando exitosamente en `pytest`.
   * **Control de versiones:** Sincronizado en GitHub con el commit `71d4e89`.

---

## 🗓️ Hito 3: Aprobación de App, Bloqueo WAF de CloudFront y Auditoría Real de la API
* **Fecha:** 5 de Diciembre, 2026
* **Fase del Roadmap:** Fase 1 (Cierre de exploración empírica con token real)
* **Objetivo:** Crear la aplicación en Mercado Libre DevCenter, completar la autorización OAuth 2.0 y verificar qué endpoints entrega realmente la API con un token autenticado.

### 🔴 Contratiempos Encontrados y Soluciones:
* **Obstáculo 3.1: El validador del DevCenter rechazaba `https://localhost/callback` y `mercadolibre.com.co`.**
  * *Síntoma:* El formulario web arrojaba *"La dirección debe ser válida"*.
  * *Solución inicial:* `https://127.0.0.1/callback` pasó el validador del formulario y permitió crear la app `ELRAYOTECH Gestion Catalogo` (`App ID: 259790917676548`) con scopes de `Publicación y sincronización`, `Métricas del negocio`, `Ventas y envíos` y `Usuarios`.
* **Obstáculo 3.2: Error `403 CloudFront` al abrir el enlace de autorización OAuth.**
  * *Síntoma:* Al intentar autorizar en Chrome con `redirect_uri=https://127.0.0.1/callback`, AWS CloudFront devolvió `403 ERROR - Request blocked`.
  * *Diagnóstico empírico:* Probando distintas variantes contra `auth.mercadolibre.com.co`, se demostró que el WAF de CloudFront bloquea automáticamente cualquier `redirect_uri` que contenga una dirección IP (`127.0.0.1`), mientras que un dominio real con HTTPS (`https://juliand10x.github.io/callback`) redirige con `HTTP 302` directo al login oficial de Mercado Libre.
  * *Solución de ingeniería:* Se actualizó el Redirect URI en DevCenter y en `.env` a `https://juliand10x.github.io/callback`, se corrigió `src/meli_client.py` para usar `urllib.parse.urlencode` y se completó exitosamente el flujo OAuth con `src/meli_auth.py`.
* **Obstáculo 3.3 (Hallazgo Central de Fase 1): `/sites/MCO/search` y `buy_box_winner` están restringidos incluso con token.**
  * *Síntoma:* Al correr `src/meli_probe.py` autenticado, `/sites/MCO/search` y `/products/{id}/items` devolvieron `HTTP 403` (`forbidden` / `PolicyAgent`), y `/products/{id}` devolvió `buy_box_winner: null`. Además, el scraping web directo redirige a `/gz/account-verification`.
  * *Impacto positivo:* Validar esto en la Fase 1 evitó construir toda la Fase 2 sobre un endpoint bloqueado.

### 🟢 Pasos Exitosos:
1. **Asistente OAuth con validación de `state` ([src/meli_auth.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/meli_auth.py)):**
   * Flujo interactivo completo que genera `state` criptográfico, intercambia el `code` y almacena `MELI_ACCESS_TOKEN` y `MELI_REFRESH_TOKEN` en `.env`.
   * **Pruebas:** 12 de 12 pruebas unitarias pasando en `pytest`.
2. **Mapeo Real de Endpoints Disponibles (`HTTP 200 OK`):**
   * **Tendencias v2:** `/trends/MCO` y `/trends/MCO/MCO1648` funcionan y entregan búsquedas en tendencia en Colombia y Computación.
   * **Tarifas oficiales dinámicas:** `/sites/MCO/listing_prices` funciona y reveló que, para las pruebas puntuales realizadas en Memorias RAM (`MCO1694`), Discos (`MCO430796`) y Computación (`MCO1648`) entre \$60k y \$200k COP, la comisión reportada fue **15.5% Clásica / 18.5% Premium** (con `fixed_fee: 0`). Se registró en `config.yaml` solo como valor de respaldo puntual, dejando la consulta dinámica por escenario para la Fase 3.
   * **Ventas reales para calibración:** `/orders/search?seller={id}` funciona y permite extraer las órdenes históricas de `ELRAYOTECH` para la Fase 3.
   * **Catálogo técnico:** `/products/search`, `/products/{id}` y `/sites/MCO/domain_discovery/search` funcionan para normalizar especificaciones.
3. **Revisión Crítica y Ajuste de Plan (Pre-Fase 2):**
   * Se aplicaron las 5 observaciones de revisión final sobre el plan:
     1. **Alcance de captura reescrito en `ROADMAP.md`:** Fase 2 separa explícitamente captura automática diaria (TRM + tendencias `/trends/MCO` y `/trends/MCO/MCO1648` + categorías/catálogo + propios) del flujo curado de precios competidores (`reference_prices`).
     2. **Criterios de "Listo cuando" actualizados:** 5 días de ejecución automática sin fallos críticos + flujo curado de precios de referencia verificado extremo a extremo.
     3. **Alcance científico clarificado:** Pregunta a nivel producto específico (arbitraje curado sobre Watchlist) vs. nivel macro/demanda (tendencias diarias).
     4. **Cifras financieras acotadas:** El `15.5%` / `18.5%` pasa a ser respaldo en `config.yaml`, y Fase 3 consultará `/sites/MCO/listing_prices` dinámicamente por escenario.
     5. **Consistencia horaria documentada:** Se estableció en `AGENTS.md`, `ROADMAP.md` y `docs/api_meli_hallazgos.md` que los archivos crudos usan UTC (`2026-12-06T01:00Z`), equivalente a la hora local Colombia de ejecución (`2026-12-05 20:00 COT / UTC-5`).

---

## 🗓️ Hito 4: Construcción del Pipeline Diario de Fase 2 (Arquitectura Híbrida)
* **Fecha:** 5 de Diciembre, 2026 (`COT / UTC-5`; registros crudos en `2026-12-06T01:45Z–01:49Z UTC`)
* **Fase del Roadmap:** Fase 2 (En ejecución — pendiente ventana de 5 días continuos + canasta piloto en `reference_prices`)
* **Objetivo:** Automatizar la recolección diaria de TRM oficial y señales viables de Mercado Libre, e implementar el flujo curado sin sobrescritura de precios de referencia en Colombia.

### 🟢 Pasos Exitosos:
1. **Ampliación del Esquema SQLite ([src/database.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/database.py)):**
   * Se añadieron 5 tablas *append-only* (`meli_trends`, `meli_category_snapshots`, `reference_prices`, `listing_fee_quotes`, `ml_listing_snapshots`).
2. **Motor Cambiario Oficial ([src/currency.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/currency.py)):**
   * Conectado a `datos.gov.co` (`32sa-8pi3.json`). Se descargó y persistió el histórico completo de la TRM (**8.400 registros** en `fx_rates`, última fecha `2026-12-05` a `$3.523,12 COP`).
3. **Colector Diario de Mercado Libre ([src/collect_meli.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/collect_meli.py)):**
   * Se añadió persistencia automática de `access_token` y `refresh_token` rotados en `.env` dentro de `MeliClient`.
   * Primera corrida real ejecutada con éxito: **100 tendencias** (`MCO` y `MCO1648`), **5 snapshots de categorías**, **12 cotizaciones de tarifas** y **2 publicaciones propias** sincronizadas en `data/meli.db`.
4. **Flujo Curado de Precios de Referencia ([src/reference_prices.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/reference_prices.py), [src/capture_bridge.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/capture_bridge.py)):**
   * Plantilla `data/reference_prices.csv` + CLI (`import`, `add`, `list`, `wizard` pre-llenado desde el catálogo oficial de Meli).
   * Puente de captura 1-clic con Bookmarklet en Chrome (`127.0.0.1:8765`) como respaldo local inmediato.
   * **Canasta piloto cargada (Propuesta 2 vía Chrome DevTools):** Tras habilitar `Allow remote debugging` en Chrome (`127.0.0.1:9222`), se verificaron e insertaron **14 referencias reales de hardware PC (condición Nuevo: 6 Memorias RAM, 4 SSDs NVMe 1TB, 2 Monitores, 1 Procesador Ryzen y 1 Tarjeta Wi-Fi 6)** en `data/reference_prices.csv` y `data/meli.db`.
5. **Orquestador Diario y Automatización ([src/daily_job.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/daily_job.py), [scripts/register_daily_task.ps1](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/scripts/register_daily_task.ps1)):**
   * Tarea programada `MeliArbitrageDailyJob` registrada en Windows + logs rotativos en `logs/daily_job.log`.
   * **Pruebas:** **30 de 30 pruebas unitarias pasando** en `pytest`.
6. **Investigación Preparatoria de Proveedores, Alto Margen y Reglas DIAN ([docs/proveedores_investigacion.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/docs/proveedores_investigacion.md)):**
   * Realizada entre el **6 y 9 de Diciembre, 2026** mientras corre la ventana de 5 días de la Fase 2 (sin violar la Regla 1).
   * Se evaluaron tiendas de EE. UU. (Amazon US, eBay Browse API gratuita, B&H Photo, Newegg/tienda en eBay, Woot, Best Buy, Monoprice, Walmart, DailySteals, DealNews), mayoristas B2B/China (1688, Alibaba, AliExpress Choice, Temu), cashback (*Rakuten*) y agregadores (PCPartPicker, Keepa, SerpApi, Slickdeals RSS).
   * Hallazgo fiscal crítico para Fase 3: envíos $\le \$200$ USD desde **EE. UU. (TLC)** pagan **0% IVA / 0% arancel**, mientras que envíos $\le \$200$ USD desde **China** (AliExpress/Temu) **sí pagan 19% de IVA** (y > \$200 USD pagan 10% arancel + 19% IVA). Temu descartado para hardware PC crítico por riesgo de falsificaciones.
7. **Seguimiento Automático y Cierre de Fase 2 (10 Días Continuos — Corte 14–15 de Diciembre, 2026):**
   * `MeliArbitrageDailyJob` superó la meta de 5 días continuos alcanzando **10 días UTC consecutivos (`2026-12-06` a `2026-12-15`)** con `LastTaskResult = 0` y `0` errores en `logs/daily_job.log` (el parámetro `-StartWhenAvailable` recuperó automáticamente una noche con el equipo apagado el 10 de diciembre).

---

## 🗓️ Hito 5: Cierre de Fase 2, Radar Multi-Sector, Señales Orgánicas sin Ads y Revisión de Fase 3
* **Fecha:** 14 de Diciembre, 2026 (`21:30–21:40 COT / UTC-5`; registros UTC `2026-12-15T02:34Z`)
* **Fase del Roadmap:** Fase 2 (**Completada y aprobada**) $\rightarrow$ Revisión pre-ejecución de Fase 3
* **Objetivo:** Auditar la ventana de captura automática, incorporar señales estructuradas de demanda real y ventaja orgánica sin pagar publicidad, ampliar la captura a categorías multi-sector y ajustar el diseño de Fase 3 con la evidencia recogida.

### 🔍 Hallazgos Empíricos al Cierre de Fase 2:
1. **Diferencia real de comisiones por sector (`/sites/MCO/listing_prices` a `$150.000 COP`):**
   * **Herramientas (`MCO175794`):** `14.0%` Clásica / `17.0%` Premium.
   * **Computación (`MCO1648`, `MCO1693`, `MCO1694`, `MCO430796`, `MCO447778`):** `15.5%` Clásica / `18.5%` Premium.
   * **Belleza y Cuidado Personal (`MCO1246`):** `16.5%` Clásica / `19.5%` Premium.
   * *Conclusión:* Confirma que no se puede asumir una comisión única en Fase 3; cada oportunidad debe cotizar su categoría y precio exacto.
2. **Dinámica de tendencias y demanda orgánica:** En `MCO1648` los puestos `1–10` rotan diariamente (incluyendo `"productos full"` en Top 4, lo que valida que Full atrae tráfico orgánico sin Ads), mientras los puestos `11–50` actúan como cola persistente.

### 🟢 Mejoras Aplicadas para Pulir la Fase 2:
1. **Expansión Multi-Sector ([config.yaml](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/config.yaml), [src/collect_meli.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/collect_meli.py)):**
   * Se corrigió `collect_fee_quotes` (antes tomaba solo `tracked_cats[:2]`) para cotizar todas las `fee_quote_categories`.
   * Se agregaron categorías radar fuera de PC (`MCO1000` Electrónica/Audio, `MCO1144` Videojuegos, `MCO1246` Belleza y Cuidado Personal, `MCO175794` Herramientas), capturando **300 tendencias diarias** y **8 categorías**.
2. **Demanda Real y Tráfico Orgánico sin Ads ([src/database.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/database.py), [src/reference_prices.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/reference_prices.py), [src/capture_bridge.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/capture_bridge.py)):**
   * Se añadieron las columnas estructuradas `sold_badge_min`, `is_best_seller` y `competitor_uses_ads` en `reference_prices` (con migración segura en `init_db`, actualización de CSV y detección automática en el Bookmarklet Chrome).
   * Se creó [src/signals_report.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/signals_report.py) para rankear oportunidades por tracción comprobada (`+25` a `+1000` vendidos), baja saturación de categoría (`MCO1693` ~5.2k vs `MCO447778` ~74k) y ventaja orgánica sin Ads frente a competidores sin Full o `Compra Internacional`.
3. **Pruebas y verificación:** `pytest` ampliado a **32 pruebas unitarias pasando (100%)** y corrida real verificada (`2026-12-15T02:34Z`) con `30` cotizaciones nuevas de tarifas y `200` tendencias multi-sector nuevas guardadas.

---

## 🗓️ Hito 6: Construcción y Calibración del Motor Financiero (Cierre de Fase 3)
* **Fecha:** 14–19 de Diciembre, 2026 (`COT / UTC-5`; respaldo crudo en `2026-12-15T04:01Z–04:12Z UTC`)
* **Fase del Roadmap:** Fase 3 (**Completada y calibrada**)
* **Objetivo:** Construir el motor de *Landed Cost* (DIAN multi-origen), comisiones y envíos dinámicos de Mercado Libre y TRM de quiebre analítica, y calibrarlo contra las ventas reales de `ELRAYOTECH`.

### 🔍 Hallazgos Empíricos de la Calibración Real:
1. **Tarifas por escalón (`$30k–$150k COP`) y categoría:** `fixed_fee` resultó `$0` en todas las categorías foco probadas; la comisión Clásica varía por sector (`12.5%` en Monitores `MCO1656`, `14.0%` en Herramientas `MCO175794`, `15.0%` en `MCO90069`, `15.5%` en Computación/RAM `MCO1648`/`MCO1694`, `16.5%` en Belleza `MCO1246`).
2. **Costo exacto de Mercado Envíos (`/users/{id}/shipping_options/free`):** Reprodujo al peso exacto lo cobrado por Mercado Libre en las órdenes reales (`$8.200 COP` en RAM de `575 g`, `$8.500 COP` en Intercomunicador de `1.192 g` y `$15.200 COP` en Monitor 27" de `6.120 g`), por debajo del supuesto inicial de `$18.000 COP`.
3. **Retenciones automáticas ocultas (`/collections/{id}`):** Al comparar `total_amount - sale_fee - envio` contra `net_received_amount`, se detectaron retenciones reales de **`1.50%` ReteFuente** en pagos con `account_money` y **`1.914%`** (`1.50%` ReteFuente + `0.414%` ReteICA) en pago con tarjeta (`Diners`). Se parametrizó `withholding_tax_rate: 0.01914` en `config.yaml`.

### 🟢 Pasos Exitosos:
1. **Calculadora Financiera ([src/costing.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/costing.py)):** Implementa los 3 regímenes DIAN (`US_UNDER_200`, `NON_US_UNDER_200`, `OVER_200`), consulta/caché de `/sites/MCO/listing_prices` y `/users/{id}/shipping_options/free`, comparativa Clásica vs Premium (`ads = 0.0` orgánico por defecto), TRM de quiebre analítica y sincronización de órdenes.
2. **Calibración contra 3 Ventas Reales de Hardware (`2026-10-07`, TRM oficial `$3.216,01 COP`):**
   * **Monitor AOC 27" (`$175.63 USD` $\rightarrow$ venta `$950.000 COP`):** utilidad real `$221.742,61` (`23.34%`) | modelo calibrado `$221.742,61` (**error `$0.00 COP`**) | margen conservador futuro `20.03%` | `TRM* = $3.217,36`.
   * **RAM Puskill 32GB Venta 1 (`$175.99 USD` $\rightarrow$ venta `$791.920 COP`):** utilidad real `$71.808,48` (`9.07%`) | modelo `$71.808,88` (**error `$0.40 COP`**).
   * **RAM Puskill 32GB Venta 2 (`$175.99 USD` $\rightarrow$ venta `$851.314 COP`):** utilidad real `$121.084,98` (`14.22%`) | modelo `$121.085,31` (**error `$0.33 COP`**).
3. **Notebook ejecutado y pruebas:** [notebooks/02_calibracion_ventas_reales.ipynb](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/notebooks/02_calibracion_ventas_reales.ipynb) ejecutado completo con gráficos de sensibilidad a la TRM, y **38 pruebas unitarias pasando (100%)** en `pytest` (incluyendo [tests/test_costing.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/tests/test_costing.py)).

4. **Limpieza pre-Fase 4 aplicada (`2026-12-19`):**
   * Se excluyó de `orders` la venta del intercomunicador de moto (`2000020102154810`), ya que correspondió a una compra errónea con reembolso parcial del proveedor que distorsionaría la calibración histórica (`ignored_order_ids` en `config.yaml`).
   * Se migró el esquema en `src/database.py` (`product_matches` con `reference_product_key` hacia `reference_prices` y `source_products` con `origin_country` y `condition = 'new'`).
   * Se amplió el catálogo de proveedores de Fase 4 en `config.yaml` y `ROADMAP.md` incluyendo **AliExpress Choice**, **Temu** (solo accesorios/multi-sector no crítico), **B&H Photo**, **Woot!**, **Walmart**, **Monoprice** y radar RSS, además de Amazon y eBay.

---

## 🗓️ Hito 7: Conectores Multi-Proveedor y Primeras 14 Fichas de Oportunidad (Fase 4)
* **Fecha:** 19 de Diciembre, 2026 (`14:37–14:43 COT / UTC-5`; respaldo crudo `2026-12-19T19:37Z–19:42Z UTC`)
* **Fase del Roadmap:** Fase 4 (**Construida — pendiente revisión/aprobación de fichas por Julián**)
* **Objetivo:** Implementar el lado de oferta internacional multi-proveedor (`Amazon US`, `eBay Browse API`, `B&H Photo`, `Walmart`, `Newegg`, `AliExpress Choice`, `Temu` no-crítico y radar RSS en vivo) y cruzarlo con `reference_prices` + `costing.py`.

### 🟢 Pasos Exitosos:
1. **Arquitectura de Proveedores ([src/sources/](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/sources/__init__.py)):**
   * [ebay.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/sources/ebay.py): Cliente OAuth 2.0 `Client Credentials` para **eBay Browse API** (`conditionIds:{1000}` únicamente nuevo).
   * [amazon_watchlist.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/sources/amazon_watchlist.py): Importador curado de [data/watchlist.csv](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/data/watchlist.csv) y [data/matches.csv](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/data/matches.csv) con validación `new` y bloqueo de Temu en RAM/SSD/CPU.
   * [deals_feed.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/sources/deals_feed.py): Radar gratuito vía RSS (`Slickdeals` + `DealNews`), capturando **48 ofertas nuevas $\le \$200$ USD** en vivo (incluyendo `Xbox Wireless Controller $42`, `TALIX 140W Power Bank $35`, `DeWalt $19.95`, `LEGO`).
2. **Motor de Oportunidades ([src/opportunities.py](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/src/opportunities.py)) y Primer Reporte ([reports/oportunidades_actuales.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/reports/oportunidades_actuales.md)):**
   * Se incorporaron 2 referencias multi-sector nuevas (`console-gamestick-m15-4k` en `MCO1144` con comisión verificada del `18.0%`, y `shaver-vgr-v332` en `MCO1246` con `16.5%`), completando **16 referencias locales** y **14 Fichas de Oportunidad** evaluadas a la TRM oficial de `$3.445,69 COP`.
   * Destacado viable con alta demanda: **SSD Crucial P3 Plus 1TB** (`$140 USD` Amazon US $\rightarrow$ `$1.329.900 COP` Meli, `+1000` vendidos, **`41.7%` margen neto sin Ads**, `TRM* = $5.469`). El filtro bloqueó automáticamente ítems `> $200 USD` penalizados por `10% arancel + 19% IVA` (`Samsung 990 Pro`, `Ryzen 5 5600X`) y paquetes de bajo ticket desde China afectados por `19% IVA` + casillero individual.
3. **Pruebas:** Suite ampliada a **46 pruebas unitarias pasando (100%)** en `pytest`.

---

## 📊 Resumen Estadístico al Día de Hoy

* **Fases del Roadmap:** Fase 0 (100%), Fase 1 (100%), Fase 2 (100%), Fase 3 (100%), Fase 4 (**Construida: 14 fichas + 48 ofertas RSS en vivo; pendiente revisión humana de Julián**).
* **Pruebas Automatizadas:** **46 pruebas unitarias** creadas, **46 pasando (100%)**.
* **Tablas en Base de Datos (`data/meli.db`):** 11 tablas relacionales e históricas (`16` referencias locales, `14` productos proveedor en `source_products`, `14` matches aprobados, `14` oportunidades pendientes de aprobación, `3` órdenes calibradas).
* **Commits en Git:** Sincronizado en la rama `main` de GitHub.
