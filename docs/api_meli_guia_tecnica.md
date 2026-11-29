# 📘 Guía Técnica y Arquitectura de Integración: API Mercado Libre Colombia

Este documento compila y sintetiza los lineamientos técnicos oficiales de Mercado Libre extraídos de la documentación de desarrolladores de OpenPlatform, adaptados específicamente a nuestro proyecto de grado / emprendimiento.

---

## 🔐 1. Flujo de Autenticación y Autorización (OAuth 2.0)

Mercado Libre utiliza el flujo **Authorization Code Grant (Server Side)** con expiración estricta de credenciales:

```
[Usuario / Navegador] ──(1. Login & Autorización)──> [Mercado Libre Auth Server]
                                                            │ (2. Retorna code a redirect_uri)
                                                            ▼
[Nuestro Código Python] <──(3. POST /oauth/token con code)──┘
        │
        ├──> Recibe: access_token (vida útil: 6 horas / 21.600s)
        └──> Recibe: refresh_token (permanente para renovación offline)
```

### Renovación Automática del Token:
Cuando el `access_token` expira (HTTP 401/403), el sistema ejecuta un POST con `grant_type=refresh_token`:
```bash
POST https://api.mercadolibre.com/oauth/token
grant_type=refresh_token&client_id=$APP_ID&client_secret=$SECRET_KEY&refresh_token=$REFRESH_TOKEN
```
Esto entrega un nuevo `access_token` y un nuevo `refresh_token`, permitiendo que el sistema funcione de forma desatendida 24/7 sin intervención humana.

---

## 🛑 2. Diagnóstico y Manejo del Error HTTP 403 (Forbidden)

De acuerdo con la documentación oficial de Mercado Libre (`/es_ar/error-403`), existen 4 causas fundamentales para un 403:

| Causa Oficial | Código / Payload | Significado y Solución en Nuestro Proyecto |
| :--- | :--- | :--- |
| **PolicyAgent Firewall** | `PA_UNAUTHORIZED_RESULT_FROM_POLICIES` | Petición sin token en endpoints restringidos (`/search`, `/items`). **Solución:** Incluir cabecera `Authorization: Bearer <TOKEN>`. |
| **Invalid Scopes** | `error: "Invalid scopes", code: "FORBIDDEN"` | El token no tiene los permisos funcionales requeridos (ej. intentar escribir teniendo solo `read`). |
| **Access Denied** | `error: "access_denied", code: "FORBIDDEN"` | Intentar acceder a un recurso privado de otro vendedor sin su consentimiento OAuth. |
| **Aplicación Inactiva** | `code: "APP_STATUS_BLOCKED"` | La app fue deshabilitada o aún no ha sido aprobada en el DevCenter. |

---

## 🧪 3. Entorno de Pruebas y Usuarios Test (`/users/test_user`)

Mercado Libre permite generar **usuarios de prueba oficiales** para operar directamente en el entorno de producción sin gastar dinero real, sin comisiones y sin arriesgar la reputación de tu cuenta:

* **Endpoint de creación:**
  ```http
  POST https://api.mercadolibre.com/users/test_user
  Authorization: Bearer <TU_ACCESS_TOKEN>
  Content-Type: application/json

  {
    "site_id": "MCO"
  }
  ```
* **Qué permite un usuario test:**
  * Crear publicaciones ficticias de prueba.
  * Simular compras entre usuarios test.
  * Probar pagos y cambios de estado de órdenes (Fase 6).

---

## ⚡ 4. Buenas Prácticas y Políticas de Consumo (Rate Limits)

Para evitar penalizaciones o bloqueos de IP por parte de Mercado Libre:

1. **Gestión de Límites de Consulta (Rate Limiting):**
   * Inspeccionar las cabeceras de respuesta `X-RateLimit-Limit` y `X-RateLimit-Remaining`.
   * Si la API retorna **HTTP 429 (Too Many Requests)**, el cliente debe aplicar retroceso exponencial (*Exponential Backoff con Jitter*) antes de reintentar.
2. **Caché Local de Consultas Estáticas:**
   * Las categorías (`/categories/MCO1694`) y atributos estáticos no cambian a diario; deben consultarse con caché local en SQLite para no consumir cuotas innecesarias.
3. **Control de Mensajes y Contacto:**
   * Prohibido el envío de mensajes repetitivos o automáticos a compradores fuera de los motivos oficiales permitidos por la plataforma.
4. **Seguridad de Red (IP Whitelisting):**
   * El DevCenter permite configurar las IPs autorizadas para consumir la API, blindando la aplicación contra accesos no autorizados.

---

## 🏢 5. Integraciones In-House (Desarrollo Interno)

Al haber solicitado la aplicación bajo la modalidad **In-House / Personal Use**:
* La aplicación pertenece y opera exclusivamente bajo la cuenta del vendedor titular (`ELRAYOTECH`).
* No requiere pasar por el proceso de certificación comercial para terceros.
* Los permisos funcionales otorgados son suficientes para la lectura de catálogo, consulta de ítems y actualización de precios propios.
