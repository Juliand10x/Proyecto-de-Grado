# 🔍 Hallazgos de Auditoría: API de Mercado Libre Colombia (MCO)

**Última actualización:** 2026-12-05 (hora local Colombia `UTC-5`; respuestas crudas almacenadas en `UTC` `2026-12-06T01:00Z`)  
**Entorno de prueba:** Python 3.11 / `MeliClient` OAuth 2.0 (`ELRAYOTECH`, App ID `259790917676548`)  
**Objetivo de Fase 1:** Verificar empíricamente qué datos entrega realmente la API de Mercado Libre Colombia (sin token y con token OAuth 2.0 real) para decidir la arquitectura de captura antes de construir la Fase 2.

---

## 🚨 Hallazgos Críticos de la Auditoría Autenticada

### 1. El buscador general y precios de competidores están restringidos
Incluso con un `access_token` OAuth 2.0 válido y permisos funcionales activos (`Publicación y sincronización`, `Métricas del negocio`, `Ventas y envíos`, `Usuarios`), Mercado Libre bloquea los endpoints masivos de monitoreo de competencia para aplicaciones estándar/In-House:

* `GET /sites/MCO/search` $\rightarrow$ **`HTTP 403 forbidden`** (bloqueado con y sin token, independientemente del `User-Agent`).
* `GET /products/{id}/items` $\rightarrow$ **`HTTP 403 PolicyAgent`** (`PA_UNAUTHORIZED_RESULT_FROM_POLICIES`).
* `GET /highlights/MCO/category/{id}` $\rightarrow$ **`HTTP 403 PolicyAgent`**.
* `GET /products/{id}` $\rightarrow$ **`HTTP 200 OK`**, pero el campo `buy_box_winner` llega sistemáticamente en **`null`** (se verificó en productos de RAM, SSD y celulares).
* **Web scraping directo con `requests`:** Tanto `listado.mercadolibre.com.co/...` como `/p/MCO...` redirigen (`HTTP 302`) a `/gz/account-verification` (muro de inicio de sesión y verificación anti-bot).

### 2. Lo que SÍ entrega la API oficial con `HTTP 200 OK` (Activos de Alto Valor)
A cambio, la API autenticada entrega información estructural, de demanda macro, comisiones reales y métricas propias de altísimo valor:

* **Tendencias reales de búsqueda en Colombia:** `/trends/MCO` (general, para el futuro radar de productos estrella) y `/trends/MCO/MCO1648` (específico de Computación: ej. `"pasta termica"`, `"pantalla portatil"`, `"memoria ram teamgroup t force 32gb 3200mhz"`, `"rtx 5050"`).
* **Catálogo maestro y especificaciones técnicas:** `/products/search?status=active&site_id=MCO&q=...` y `/products/{id}` entregan marca, modelo, familia, atributos técnicos y `domain_id`.
* **Comisiones oficiales dinámicas en COP:** `/sites/MCO/listing_prices?price=...&category_id=...` devuelve la comisión y cargo fijo oficial para una combinación puntual de categoría, precio y tipo de publicación.
  * *Hallazgo financiero clave:* En las consultas puntuales realizadas para Memorias RAM (`MCO1694`), Discos (`MCO430796`) y Computación (`MCO1648`) a precios de prueba (\$60.000, \$90.000, \$100.000 y \$200.000 COP), la tarifa reportada fue **15.5% en Clásica** y **18.5% en Premium** (con `fixed_fee: 0` en ese rango). **Importante:** estas cifras no deben asumirse como regla universal para toda categoría, precio o modalidad; sirven solo como referencia de respaldo en `config.yaml`, y en la Fase 3 la calculadora consultará `/sites/MCO/listing_prices` por cada escenario evaluado (validando contra las órdenes reales si existen costos fijos, envío o retenciones adicionales).
* **Árbol completo de categorías y atributos:** `/sites/MCO/categories`, `/categories/{id}`, `/categories/{id}/attributes`, `/sites/MCO/domain_discovery/search`.
* **Datos propios del vendedor (`ELRAYOTECH`):** `/users/me`, `/users/{id}/items/search`, `/items/{my_item_id}` (sí incluye `sold_quantity` propio) y **`/orders/search?seller={my_id}`** (permite recuperar las ventas reales históricas para calibrar la Fase 3).

---

## 📊 Matriz Completa de Endpoints Auditados

| Endpoint | Sin Token | Con Token OAuth | Qué devuelve realmente |
| :--- | :---: | :---: | :--- |
| `/users/me` | — | **200 OK** | Perfil completo de la cuenta, reputación y transacciones históricas. |
| `/users/{otro_id}` | — | **200 OK** | Perfil público, país y ubicación del vendedor externo. |
| `/users/{my_id}/items/search` | — | **200 OK** | Listado de IDs de publicaciones propias activas. |
| `/items/{my_item_id}` | **403** | **200 OK** | Detalle completo propio (`price`, `original_price`, `sold_quantity`, `available_quantity`, `listing_type_id`). |
| `/orders/search?seller={my_id}` | — | **200 OK** | Órdenes reales de venta históricas (precio pagado, título, fechas) para calibrar Fase 3. |
| `/sites/MCO/categories` | **403** | **200 OK** | Todas las categorías raíz de Mercado Libre Colombia. |
| `/categories/{id}` y `/attributes` | **200 OK** | **200 OK** | Subcategorías, volumen total de ítems y atributos requeridos. |
| `/sites/MCO/domain_discovery/search` | — | **200 OK** | Predicción oficial de categoría y atributos técnicos desde texto. |
| `/trends/MCO` y `/trends/MCO/{cat_id}` | **404*** | **200 OK** | Top búsquedas en tendencia en Colombia y en Computación (`MCO1648`). |
| `/products/search` | — | **200 OK** | Catálogo oficial de productos (`MCO...`), `domain_id` y nombres. |
| `/products/{id}` | — | **200 OK** | Especificaciones técnicas completas; **`buy_box_winner` viene `null`**. |
| `/sites/MCO/listing_prices` | — | **200 OK** | Tarifas y comisiones oficiales exactas por categoría y precio. |
| `/sites/MCO/search` | **403** | **403 Forbidden** | Bloqueado para aplicaciones estándar/In-House. |
| `/products/{id}/items` | — | **403 PolicyAgent** | Bloqueado por políticas de acceso (`PA_UNAUTHORIZED_RESULT_FROM_POLICIES`). |
| `/highlights/MCO/category/{id}` | — | **403 PolicyAgent** | Bloqueado por políticas de acceso. |

*\*Nota: el endpoint v1 `/sites/MCO/trends/search` devolvió 404; el endpoint vigente v2 es `/trends/MCO` y `/trends/MCO/{category_id}`.*

---

## 🌳 Categorías Mapeadas para Computación (`MCO1648`)

* **`MCO1648` Computación** (2.611.024 ítems)
  * `MCO441358` Componentes de PC (222.804 ítems)
    * `MCO1694` Memorias RAM (9.874 ítems)
    * `MCO430796` Discos y Accesorios (15.676 ítems)
    * `MCO1693` Procesadores (4.196 ítems)
    * `MCO430916` Fuentes de Alimentación (31.065 ítems)
    * `MCO455814` Tarjetas (44.484 ítems)
  * `MCO430598` Almacenamiento (79.097 ítems)
  * `MCO1700` Conectividad y Redes (309.190 ítems)
  * `MCO447778` Accesorios para PC Gaming (72.642 ítems)
  * `MCO430918` Cables y Hubs USB (128.251 ítems)

---

## 📁 Registro de Datos Crudos Guardados (`data/raw/`)

> **Nota sobre reproducibilidad y zona horaria:** Por la Regla 6 y `.gitignore`, los archivos de `data/raw/` residen únicamente en el entorno local (no se suben a GitHub). Sus nombres usan timestamp ISO en **UTC** (sufijo `Z`): la auditoría ejecutada el **2026-12-05 entre las 20:00 y 20:13 hora Colombia (`UTC-5`)** corresponde a **`2026-12-06T01:00Z`–`01:13Z` UTC**.

Principales archivos crudos almacenados localmente:
* `meli_raw_users_me_20261206T010050Z.json`
* `meli_raw_search_ram_cat_20261206T010050Z.json`
* `meli_raw_site_categories_20261206T010051Z.json`
* `meli_raw_trends_mco_20261206T010052Z.json`
* `meli_raw_trends_computacion_20261206T010052Z.json`
* `meli_raw_products_search_ram_20261206T010221Z.json`
* `meli_raw_product_detail_MCO55918889_20261206T010221Z.json`
* `meli_raw_product_items_MCO55918889_20261206T010221Z.json`
* `meli_raw_own_item_MCO4696963296_20261206T010221Z.json`
* `meli_raw_listing_prices_ram_20261206T010221Z.json`
* `meli_raw_orders_me_20261206T010221Z.json`

---

## 🧭 Decisión Arquitectónica Derivada de Fase 1 (Para Aprobación del Revisor)

Dado que la API oficial **sí** entrega tendencias, catálogo técnico, comisiones exactas y órdenes/publicaciones propias, pero **no** expone los precios de competidores terceros (`403` en `/sites/MCO/search` y `buy_box_winner: null`), y que el scraping HTTP directo activa verificación de cuenta anti-bot:

**Arquitectura Híbrida Recomendada (Cero riesgo de bloqueo para `ELRAYOTECH`):**
1. **Automatizado 100% por API oficial:**
   * Captura diaria de tendencias (`/trends/MCO` y `/trends/MCO/MCO1648`) para detectar demanda local.
   * Consulta de especificaciones de catálogo (`/products/search` y `/products/{id}`).
   * Consulta de tarifas y comisiones oficiales reales (`/sites/MCO/listing_prices`).
   * Captura diaria de TRM oficial (`datos.gov.co`) y registro de tus ventas propias (`/orders/search`).
2. **Precios de referencia local en Colombia (Human-in-the-Loop):**
   * En vez de evadir muros anti-bot con scrapers frágiles, los precios de la competencia en Colombia para los 15–30 productos vigilados de la *Watchlist* (y cualquier "gangazo" puntual de otro sector) se ingresan o actualizan de forma asistida por Julián en una tabla/CSV o panel de Streamlit, manteniendo la operación 100% dentro de los Términos de Uso de Mercado Libre.
