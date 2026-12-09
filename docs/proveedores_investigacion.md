# 🌐 Investigación de Proveedores Internacionales, APIs de Precios y Reglas de Importación

**Fecha de investigación:** 2026-12-06 (`COT / UTC-5`)  
**Propósito:** Evaluar qué tiendas extranjeras ofrecen mejores precios y confiabilidad para importar hardware de PC (y oportunidades puntuales en otros sectores) hacia Colombia para revender en Mercado Libre, cómo extraer sus precios de forma viable y qué reglas tributarias aplican según el origen.

> **Nota de gobernanza (Regla 1):** Este documento es **investigación preparatoria** realizada mientras transcurre la ventana de 5 días de ejecución continua de la Fase 2. Sus conclusiones alimentarán directamente el modelo tributario de la **Fase 3 (`src/costing.py`)** y los conectores de la **Fase 4 (`src/sourcing.py`)**, sin adelantar código fuera de fase.

---

## 🇨🇴 1. Factor Decisivo para Colombia: Impuestos DIAN por Origen y Tope ($200 USD)

En arbitraje hacia Colombia, el precio en pantalla de la tienda extranjera **no basta**: el costo real depende del país de procedencia bajo la modalidad de **Tráfico Postal y Envíos Urgentes**:

| Escenario (Valor FOB sin flete) | País de Procedencia | Arancel | IVA | Impacto en Rentabilidad |
| :--- | :--- | :---: | :---: | :--- |
| **$\le \$200$ USD** | **Estados Unidos** (TLC EE. UU., Art. 428 lit. j E.T.) | **0%** | **0%** | **Zona dulce de arbitraje.** RAM, SSDs 1TB, CPUs medios y tarjetas Wi-Fi entran sin impuestos de nacionalización. |
| **$\le \$200$ USD** | **China / Sin TLC equivalente** (AliExpress, Temu) | **0%** | **19%** | Un componente aparentemente 15% más barato en China termina costando más tras sumar el 19% de IVA. |
| **$> \$200$ USD (hasta \$2.000 USD y 50 kg)** | Cualquier origen | **10%** *(general)* | **19%** | Aplica sobre valor en aduana (producto + flete + seguro + arancel). Común en GPUs, monitores 27" y kits DDR5 gama alta. |

*(Nota jurídica verificada: aunque a finales de 2025 el Decreto 1474 intentó reducir el umbral de minimis a \$50 USD para 2026, la Corte Constitucional suspendió sus efectos a comienzos de 2026, manteniéndose vigente el tope de **\$200 USD**).*

---

## 🛒 2. Matriz Evaluada de Proveedores Internacionales

### Nivel 1: Proveedores Principales Recomendados (Hardware Nuevo y Original)

1. **Amazon US (`amazon.com`)**
   * **Fortalezas:** Mayor confiabilidad en originalidad (comprando *"Sold by Amazon.com"* o tienda oficial de marca), **envío directo gratis a Colombia en compras > \$35 USD** elegibles y cálculo exacto de depósito aduanero (*Import Fees Deposit*: \$0 en < \$200 USD).
   * **Acceso técnico a precios:**
     * La API oficial (**Amazon Creators API / PA-API**) exige cuenta de Amazon Associates activa con **10 ventas calificadas en los últimos 30 días** y prohíbe almacenar precios > 24 horas para análisis competitivo.
     * **Alternativas viables:** **Keepa API** (desde **€49/mes**, entrega precio actual + histórico real para evitar falsos descuentos) o captura controlada vía navegador / puente Chrome en MVP.

2. **eBay US – Tiendas Oficiales / Top-Rated (`ebay.com`)**
   * **Fortalezas:** Acceso a liquidaciones y tiendas oficiales dentro de eBay (incluyendo la **tienda oficial de Newegg en eBay**, Antonline, WD, Acer, etc.) pagando con tarjeta colombiana o PayPal hacia casillero en Miami. Se filtrará estrictamente condición **`NEW`** (solo producto nuevo).
   * **Acceso técnico a precios:** **¡Tiene API oficial GRATUITA!** La **eBay Browse API** (`Client Credentials Grant`) ofrece **5.000 llamadas/día gratis** sobre listados activos (*Buy It Now*), con precio, condición y vendedor. *(Solo los datos históricos de vendidos requieren la API restringida Marketplace Insights).*

3. **B&H Photo Video (`bhphotovideo.com`)**
   * **Fortalezas:** Tienda neoyorquina de altísima reputación en SSDs, RAM, monitores y audio. A diferencia de Newegg o Best Buy, **acepta mucho mejor tarjetas internacionales** y ofrece envío directo DHL a Colombia (con impuestos prepagados) o envío doméstico gratis a casillero en Miami.
   * **Acceso técnico a precios:** No tiene API pública para consumidores. Se monitorea mediante agregadores (PCPartPicker / Google Shopping) o captura puntual vía navegador.

### Nivel 2: Proveedores Secundarios y Trucos de Compra

4. **Newegg (`newegg.com`)**
   * **Fortalezas:** Especialista #1 en hardware de PC en EE. UU. (ofertas *Shell Shocker* y combos de placa + RAM/CPU).
   * **Fricción real:** Suele rechazar tarjetas de crédito emitidas fuera de EE. UU. y direcciones de facturación colombianas.
   * **Solución práctica:** Comprar las ofertas de **Newegg a través de su tienda oficial dentro de eBay** o usando PayPal / medios aceptados hacia casillero en Miami. Su API oficial (`api.newegg.com`) es solo para vendedores propios, no para leer precios de terceros.

5. **Tiendas Directas de Fabricantes (WD/SanDisk, Crucial, Corsair, AMD)**
   * **Fortalezas:** 100% garantía de originalidad y descuentos directos de temporada (Black Friday, Prime Week counter-sales) sin intermediarios, enviando a casillero en Miami.

6. **Woot! (`woot.com`, filial de Amazon)**
   * **Fortalezas:** Liquidaciones relámpago (*flash deals*) de electrónica, periféricos y almacenamiento, pagando con la misma cuenta de Amazon hacia casillero en EE. UU. (filtrar únicamente ofertas en condición `New`).
   * **Acceso técnico:** Woot **cerró su Developer API pública** en 2026 (dirigiendo a redes de afiliados como CJ Affiliate); se vigila vía agregadores o navegador.

7. **Best Buy (`bestbuy.com`) y Adorama (`adorama.com`)**
   * **Fortalezas:** Best Buy ofrece **API oficial gratuita** (Products/Pricing API) y buenas ofertas en monitores/CPUs; Adorama compite fuerte con B&H.
   * **Fricción real:** Best Buy **cancela frecuentemente** pedidos con tarjetas no estadounidenses o dirigidos a direcciones de casilleros postales conocidos en Miami. Útil principalmente como referencia de mercado o si se cuenta con medio de pago aceptado.

8. **Micro Center (`microcenter.com`)**
   * **Diagnóstico:** Los mejores precios y combos CPU+RAM de EE. UU., pero **casi todo es retiro presencial en tienda física**. No viable para compra online automatizada hacia Colombia (solo si alguien viaja).

### Nivel 3: Plataformas Chinas (Uso Muy Acotado)

9. **AliExpress Choice (`aliexpress.com`)**
   * **Cuándo SÍ sirve:** Únicamente para periféricos livianos, cables, adaptadores PCIe/NVMe, herramientas o **marcas chinas directas consolidadas** (ej. *KingSpec, Asgard, Lexar* en tiendas *Top Brand / Choice*) donde el margen supere el 50% incluso sumando el **19% de IVA** de nacionalización y los 15–25 días de entrega.
   * **Cuándo NO sirve:** **Evitar comprar marcas occidentales (Kingston, Corsair, Samsung)** en vendedores genéricos por riesgo alto de chips reciclados o falsificaciones.
   * **Acceso técnico:** Cuenta con AliExpress Open Platform API (orientada a afiliados/dropshipping con aprobación previa).

10. **Temu (`temu.com`)**
    * **Veredicto para Hardware PC:** **DESCARTADO** para componentes internos críticos (RAM, SSD, CPU, fuentes) debido al altísimo riesgo de unidades con capacidad falsificada (*fake capacity*), chips reempaquetados, nula garantía práctica y ausencia total de API pública.
    * **Uso eventual futuro (Fase 6):** Únicamente para accesorios pasivos no críticos (soportes, organizadores, alfombrillas, hogar) u ofertas puntuales fuera de tecnología.

### Nivel 4: Plataformas de Alto Margen, B2B y Liquidaciones (Para Escalar el % de Profit)

Cuando se busca maximizar el **margen porcentual (80%–300%)** tanto en accesorios de tecnología como en otros sectores ("gangazos"), existen plataformas más allá del retail tradicional:

11. **Alibaba (`alibaba.com`) y 1688 (`1688.com`) — Proveedores Mayoristas / Fábrica:**
    * **`1688.com` (Mayorista interno de China):** Precios de fábrica entre **20% y 40% más bajos** que Alibaba. Requiere agente de compras / casillero en China porque opera en yuanes y en chino.
    * **`Alibaba.com`:** Interfaz en inglés con *Trade Assurance*. Ideal para comprar lotes medianos una vez validado un producto en Mercado Libre.
    * *Regla aduanera Colombia:* Superando USD \$1.000 FOB requiere importación formal con **Agencia de Aduanas**, RUT de importador, subpartida arancelaria de 10 dígitos y vistos buenos (ej. INVIMA / SIC según producto).

12. **Tiendas y Motores de Alto Margen en EE. UU. (Tecnología y Accesorios):**
    * **Monoprice (`monoprice.com`):** Cables especializados, soportes de monitor, adaptadores y audio a precios muy bajos de fabricante/marca propia, ideales para vender con alto margen en Colombia.
    * **Walmart (`walmart.com`):** Liquidaciones online (*Clearance*) en tecnología y hogar; cuenta con **Walmart API** para seguimiento de stock y precios.
    * **DailySteals / Meh.com / DealNews:** Motores de ofertas relámpago, *overstock* y mínimos históricos en EE. UU. (útil para cazar periféricos, audífonos TWS/ANC y cargadores GaN).
    * **Rakuten (Cashback Stacking):** Portal de reembolso en EE. UU. que suma un 2%–10% extra de retorno sobre compras elegibles (Newegg, Dell, Lenovo, Walmart, etc.), ampliando el margen neto real.

13. **Categorías de Accesorios Tech con Mayor Margen Porcentual (Complemento a RAM/SSD):**
    * **Energía y Carga:** Cargadores GaN multipuerto, bases Qi2 inalámbricas, hubs USB-C de escritorio y power banks de alta capacidad.
    * **Audio y Trabajo Remoto:** Audífonos ANC/TWS de marca emergente confiable y webcams.
    * **Ergonomía y Setup:** Brazos/soportes de monitor, cables trenzados especializados y accesorios de escritorio (bajo riesgo de garantía técnica frente a componentes internos).

---

## 🧠 3. El Atajo Inteligente: Agregadores de Precios (Comparar Muchas Tiendas a la Vez)

En lugar de programar y mantener scrapers frágiles para 8 sitios distintos, los datos de comparación multi-tienda se pueden consolidar por dos capas:

| Herramienta / Agregador | Tiendas que cubre | Costo / Acceso | Rol en Nuestro Proyecto |
| :--- | :--- | :--- | :--- |
| **eBay Browse API** | eBay + tienda oficial Newegg en eBay + tiendas certificadas | **Gratis** (5.000 calls/día, oficial) | Primer conector automático real de Fase 4. |
| **PCPartPicker** | Amazon, Newegg, B&H, Best Buy, Walmart, Adorama | Wrapper Python comunitario / Web | Comparador consolidado de precios de hardware PC por número de parte exacto. |
| **Slickdeals / r/buildapcsales** | Todas las tiendas de EE. UU. | **Gratis** (RSS / JSON feeds públicos) | Radar automático de *gangazos* y mínimos históricos en hardware y otros sectores. |
| **Keepa API** | Amazon US (precio actual + histórico + Buy Box) | **€49/mes** (prepago) | Recomendado cuando el volumen de compras justifique pagar suscripción para evitar falsos descuentos. |
| **SerpApi (Google Shopping)** | Múltiples tiendas globales | **100 búsquedas/mes gratis** (planes desde \$50/mes) | Útil para probar comparación amplia multi-tienda (hardware y productos fuera de tecnología) en JSON limpio. |
| **Puente Chrome 1-Clic / Browser** | Amazon, B&H, Newegg, cualquier web | **Gratis** (local) | Flujo *Human-in-the-Loop* inmediato en MVP sin pagar APIs de terceros ni depender de scraping masivo. |

---

## 🎯 4. Conclusión y Hoja de Ruta Recomendada para Proveedores

1. **En Fase 3 (`src/costing.py`):** Incorporar la diferenciación fiscal por origen (`USA_TLC` con 0% IVA hasta \$200 USD vs. `CHINA_NON_TLC` con 19% IVA desde \$1 USD, y regla > \$200 USD con 10% arancel + 19% IVA) y diferenciar envío directo Amazon (\$0 > \$35 USD) vs. casillero Miami por libra.
2. **En Fase 4 (`src/sourcing.py`):**
   * **Conector 1 (API oficial gratuita):** **eBay Browse API** (incluyendo ofertas nuevas de Newegg y tiendas oficiales dentro de eBay).
   * **Conector 2 (Amazon + Multi-tienda):** **Watchlist curada en Amazon US** (vía captura asistida / SerpApi free tier o Keepa cuando escale) + **feeds RSS públicos (Slickdeals / r/buildapcsales)** para cazar caídas bruscas de precio en B&H, Newegg, Woot y Amazon.
   * **Conector 3 (Opcional / Fase 6):** AliExpress Choice solo para accesorios livianos/herramientas y radar de productos estrella fuera de tecnología (descartando hardware interno de marcas occidentales en Temu/AliExpress).
