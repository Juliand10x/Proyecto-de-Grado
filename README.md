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
* **Fase 1 (Completada — en revisión):** Refuerzo de la base, esquema SQLite, cliente OAuth 2.0 y auditoría empírica de la API de Mercado Libre.
  * *Conclusión clave:* La API entrega tendencias (`/trends/MCO`), catálogo técnico (`/products/search`), cotizaciones dinámicas de comisión (`/sites/MCO/listing_prices`) y ventas propias (`/orders/search`), pero restringe precios de competidores (`403` en `/sites/MCO/search` y `buy_box_winner: null`). Se adopta una **Arquitectura Híbrida (*Human-in-the-Loop*)** sin scraping evasivo.
* **Fase 2 (Siguiente tras aprobación):** Captura diaria automática de TRM (`datos.gov.co`) y señales Meli (tendencias, catálogo, propios) + flujo curado de precios de referencia competidores en Colombia (`reference_prices`).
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
│   ├── raw/             # Respuestas crudas con timestamp ISO (JSON, CSV)
│   ├── processed/       # Datasets limpios
│   └── meli.db          # Base de datos SQLite (6 tablas relacionales)
├── docs/                # Documentación técnica y bitácora
│   ├── bitacora_desarrollo.md    # Línea de tiempo cronológica, hitos y contratiempos
│   ├── api_meli_hallazgos.md     # Resultados de la auditoría empírica a la API Meli
│   └── api_meli_guia_tecnica.md  # Arquitectura OAuth 2.0 y directrices OpenPlatform
├── notebooks/           # Notebooks Jupyter para experimentación y auditoría
│   └── 01_exploracion_api_meli.ipynb
├── reports/             # Fichas de oportunidad y reportes ejecutivos
├── src/                 # Código fuente modular
│   ├── __init__.py
│   ├── database.py      # DDL e inicialización de SQLite
│   ├── meli_client.py   # Cliente OAuth 2.0 con auto-refresh y rate-limit handling
│   ├── meli_auth.py     # Asistente CLI de autorización inicial OAuth con state
│   └── meli_probe.py    # Auditoría empírica endpoint por endpoint
└── tests/               # Pruebas unitarias automatizadas con pytest
    ├── test_smoke.py
    ├── test_database.py
    ├── test_meli_client.py
    └── test_meli_auth.py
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
