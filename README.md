# 📊 Sistema de Soporte a la Toma de Decisiones para Arbitraje en Mercado Libre Colombia

**Proyecto de Grado / Emprendimiento en Ciencia de Datos**  
**Autor:** Julián Duarte  
**Universidad:** Universidad Externado de Colombia  

---

## 🎯 Visión del Proyecto
Desarrollar un sistema analítico de recomendación (*Decision Support System - DSS*) bajo el paradigma **Human-in-the-Loop**, diseñado para identificar, comparar y evaluar oportunidades de arbitraje comercial transfronterizo hacia **Mercado Libre Colombia (MCO)**.

El sistema asume el rol de **Copiloto Analítico**: monitorea el mercado local, compara en tiempo real tiendas internacionales (**Amazon US y eBay Oficial**), normaliza costos logísticos (*Landed Cost*), evalúa el riesgo cambiario (TRM) y genera **Fichas de Oportunidad** para que el emprendedor tome decisiones de inversión fundamentadas en datos reales.

---

## 🧭 Reglas de Desarrollo Obligatorias (Ver [AGENTS.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/AGENTS.md))
1. **Una fase a la vez:** Cada fase tiene un criterio de "Listo cuando" que debe cumplirse estrictamente antes de pasar a la siguiente.
2. **Un commit por tarea terminada.**
3. **Cero credenciales en código:** Uso estricto de `.env` (ignorado en `.gitignore`).
4. **Parámetros centralizados en `config.yaml`:** Comisiones, márgenes e impuestos viven en configuración, no en código.
5. **Pruebas automáticas (`pytest`):** Cálculos financieros protegidos con suites de pruebas.
6. **Datos crudos inmutables:** Guardados con timestamp en `data/raw/` antes de cualquier transformación.

---

## 🗺️ Hoja de Ruta (Plan Maestro)
Consultar [ROADMAP.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/ROADMAP.md) para el detalle de cada fase y [docs/bitacora_desarrollo.md](file:///c:/Users/sduar/Documents/Universidad/Mercado%20Libre/docs/bitacora_desarrollo.md) para la línea de tiempo técnica:
* **Fase 1 (Completada):** Refuerzo de la base, esquema SQLite, cliente OAuth 2.0 y auditoría empírica de la API de Mercado Libre.
* **Fase 2 (En curso — código implementado):** Captura diaria automática de TRM (`datos.gov.co`, 8.400 registros históricos) y señales Meli (tendencias, categorías, tarifas, propios) + flujo curado de precios de referencia competidores en Colombia (`reference_prices`). En validación de 5 días seguidos.
* **Fase 3:** Calculadora de costo puesto en Colombia, calibración con ventas reales y TRM de quiebre.
* **Fase 4:** Lado de costos (Amazon/eBay), emparejamiento curado y Ficha de Oportunidad.
* **Fase 5:** Panel en Streamlit, alertas en Telegram y reglas del dólar con backtesting.
* **Fase 6:** Automatización progresiva, nuevos proveedores y ampliación de catálogo.

---

## 🗂️ Estructura del Repositorio
```text
├── config.yaml          # Parámetros de negocio (comisiones verificadas, márgenes, costos)
├── requirements.txt     # Dependencias de Python
├── pytest.ini           # Configuración de pruebas unitarias
├── ROADMAP.md           # Plan maestro de implementación por fases
├── README.md            # Documentación general del repositorio
├── AGENTS.md            # Reglas de desarrollo y directrices técnicas
├── .env.example         # Plantilla de variables de entorno
├── .gitignore           # Archivos y carpetas excluidas de Git
├── data/
│   ├── raw/             # Respuestas crudas con timestamp ISO UTC (JSON)
│   ├── processed/       # Datasets limpios
│   ├── reference_prices.csv # Plantilla curada de precios de referencia locales
│   ├── watchlist.csv      # Catálogo vigilado multi-proveedor (EE. UU. y China)
│   ├── matches.csv        # Equivalencias curadas proveedor <-> Mercado Libre
│   └── meli.db          # Base de datos SQLite (11 tablas relacionales e históricas)
├── docs/                # Documentación técnica y bitácora
│   ├── bitacora_desarrollo.md     # Línea de tiempo cronológica, hitos y contratiempos
│   ├── api_meli_hallazgos.md      # Resultados de la auditoría empírica a la API Meli
│   ├── api_meli_guia_tecnica.md   # Arquitectura OAuth 2.0 y directrices OpenPlatform
│   └── proveedores_investigacion.md # Comparativa de proveedores, APIs y reglas DIAN
├── notebooks/           # Notebooks Jupyter para experimentación y auditoría
│   ├── 01_exploracion_api_meli.ipynb
│   └── 02_calibracion_ventas_reales.ipynb
├── reports/             # Fichas de oportunidad y reportes ejecutivos
│   └── oportunidades_actuales.md # Último reporte generado con Fichas + radar RSS
├── scripts/             # Automatización local (Task Scheduler)
│   └── register_daily_task.ps1
├── src/                 # Código fuente modular
│   ├── __init__.py
│   ├── database.py      # DDL e inicialización de SQLite
│   ├── meli_client.py   # Cliente OAuth 2.0 con auto-refresh y rate-limit handling
│   ├── meli_auth.py     # Asistente CLI de autorización inicial OAuth con state
│   ├── meli_probe.py    # Auditoría empírica endpoint por endpoint
│   ├── currency.py      # Motor de TRM oficial (datos.gov.co) en fx_rates
│   ├── collect_meli.py  # Captura diaria de tendencias, categorías, tarifas y propios
│   ├── reference_prices.py # Registro curado append-only de precios competidores + wizard
│   ├── capture_bridge.py   # Puente local 1-clic (Bookmarklet Chrome) de respaldo
│   ├── signals_report.py   # Reporte de tendencias orgánicas, saturación y ventaja sin Ads
│   ├── costing.py          # [Fase 3] Landed Cost DIAN, tarifas Meli y TRM de quiebre
│   ├── sources/            # [Fase 4] Conectores multi-proveedor (eBay, Watchlist, RSS)
│   │   ├── __init__.py
│   │   ├── ebay.py
│   │   ├── amazon_watchlist.py
│   │   └── deals_feed.py
│   ├── opportunities.py    # [Fase 4] Motor de Fichas de Oportunidad sin Ads
│   └── daily_job.py     # Orquestador diario con logging rotativo
└── tests/               # Pruebas unitarias automatizadas con pytest
    ├── test_smoke.py
    ├── test_database.py
    ├── test_meli_client.py
    ├── test_meli_auth.py
    ├── test_currency.py
    ├── test_collect_meli.py
    ├── test_reference_prices.py
    ├── test_capture_bridge.py
    ├── test_signals_report.py
    ├── test_costing.py
    ├── test_sources.py
    ├── test_opportunities.py
    └── test_daily_job.py
```

---

## 🚀 Instalación y Puesta en Marcha

1. **Activar el entorno virtual:**
   ```powershell
   .venv\Scripts\Activate.ps1
   ```

2. **Instalar dependencias actualizadas:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Ejecutar pruebas unitarias:**
   ```powershell
   pytest
   ```
