"""
Cliente oficial de la API de Mercado Libre Colombia (MCO).
Implementa el flujo completo de autenticación OAuth 2.0, renovación automática
mediante refresh_token, manejo de reintentos, control de errores HTTP 401/403/429
y soporte para endpoints de catálogo, búsqueda y usuarios de prueba.
"""

import os
import time
import logging
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlencode
import requests
from dotenv import load_dotenv, set_key

# Cargar variables de entorno
load_dotenv()

logger = logging.getLogger("meli_client")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


class MeliClient:
    """Cliente HTTP robusto para la API de Mercado Libre."""

    BASE_URL = "https://api.mercadolibre.com"
    AUTH_URL = "https://auth.mercadolibre.com.co/authorization"
    OAUTH_TOKEN_URL = "https://api.mercadolibre.com/oauth/token"

    def __init__(
        self,
        app_id: Optional[str] = None,
        secret_key: Optional[str] = None,
        redirect_uri: Optional[str] = None,
        access_token: Optional[str] = None,
        refresh_token: Optional[str] = None,
        timeout: int = 15,
        env_path: Optional[Path] = None,
    ):
        self.app_id = app_id or os.getenv("MELI_APP_ID", "")
        self.secret_key = secret_key or os.getenv("MELI_SECRET_KEY", "")
        self.redirect_uri = redirect_uri or os.getenv("MELI_REDIRECT_URI", "https://juliand10x.github.io/callback")
        self.access_token = access_token or os.getenv("MELI_ACCESS_TOKEN", "")
        self.refresh_token = refresh_token or os.getenv("MELI_REFRESH_TOKEN", "")
        self.timeout = timeout
        self.env_path = env_path
        self.session = requests.Session()

    def _persist_tokens(self) -> None:
        """Persiste los tokens renovados en .env si se configuró env_path."""
        if not self.env_path:
            return
        if self.access_token:
            set_key(str(self.env_path), "MELI_ACCESS_TOKEN", self.access_token)
        if self.refresh_token:
            set_key(str(self.env_path), "MELI_REFRESH_TOKEN", self.refresh_token)

    def get_authorization_url(self, state: Optional[str] = None) -> str:
        """Genera la URL oficial para que el usuario inicie sesión y autorice la app."""
        params = [
            ("response_type", "code"),
            ("client_id", self.app_id),
            ("redirect_uri", self.redirect_uri),
        ]
        if state:
            params.append(("state", state))

        return f"{self.AUTH_URL}?{urlencode(params)}"

    def exchange_code_for_token(self, code: str) -> Dict[str, Any]:
        """Intercambia el código temporal de autorización por un access_token y refresh_token."""
        payload = {
            "grant_type": "authorization_code",
            "client_id": self.app_id,
            "client_secret": self.secret_key,
            "code": code,
            "redirect_uri": self.redirect_uri,
        }
        response = self.session.post(self.OAUTH_TOKEN_URL, data=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        
        self.access_token = data.get("access_token", "")
        self.refresh_token = data.get("refresh_token", "")
        logger.info("Access token obtenido y actualizado exitosamente.")
        return data

    def refresh_access_token(self) -> Dict[str, Any]:
        """Renueva automáticamente el access_token usando el refresh_token."""
        if not self.refresh_token:
            raise ValueError("No hay refresh_token disponible para renovar el token.")

        payload = {
            "grant_type": "refresh_token",
            "client_id": self.app_id,
            "client_secret": self.secret_key,
            "refresh_token": self.refresh_token,
        }
        response = self.session.post(self.OAUTH_TOKEN_URL, data=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()

        self.access_token = data.get("access_token", "")
        self.refresh_token = data.get("refresh_token", "")
        self._persist_tokens()
        logger.info("Access token renovado automáticamente con éxito.")
        return data

    def _get_headers(self) -> Dict[str, str]:
        """Retorna las cabeceras estándar de autenticación."""
        headers = {
            "Accept": "application/json",
            "User-Agent": "MeliArbitrageBot/1.0",
        }
        if self.access_token:
            headers["Authorization"] = f"Bearer {self.access_token}"
        return headers

    def request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None,
        auto_refresh: bool = True,
        max_retries: int = 2,
    ) -> requests.Response:
        """
        Ejecuta una petición HTTP a la API de Mercado Libre con soporte para:
        - Reintento automático en caso de token expirado (HTTP 401).
        - Retroceso en caso de rate limiting (HTTP 429).
        """
        url = f"{self.BASE_URL}/{endpoint.lstrip('/')}"
        
        for attempt in range(max_retries + 1):
            headers = self._get_headers()
            response = self.session.request(
                method=method,
                url=url,
                headers=headers,
                params=params,
                json=json_data,
                timeout=self.timeout,
            )

            # Manejo de Rate Limiting (429)
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 2))
                logger.warning(f"Rate limit alcanzado (HTTP 429). Esperando {retry_after}s...")
                time.sleep(retry_after)
                continue

            # Manejo de Token Expirado (401)
            if response.status_code == 401 and auto_refresh and self.refresh_token:
                logger.warning("Token expirado (HTTP 401). Intentando renovación automática...")
                try:
                    self.refresh_access_token()
                    continue  # Reintentar la petición con el nuevo token
                except Exception as e:
                    logger.error(f"Fallo al renovar el token: {e}")
                    raise

            return response

        return response

    # ==========================================
    # Endpoints de Negocio y Catálogo
    # ==========================================

    def get_category(self, category_id: str) -> Dict[str, Any]:
        """Obtiene la información y árbol de una categoría (público)."""
        response = self.request("GET", f"/categories/{category_id}")
        response.raise_for_status()
        return response.json()

    def search_items(
        self,
        query: Optional[str] = None,
        category_id: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        site_id: str = "MCO",
    ) -> Dict[str, Any]:
        """Busca publicaciones en Mercado Libre por palabra clave y/o categoría."""
        params: Dict[str, Any] = {"limit": limit, "offset": offset}
        if query:
            params["q"] = query
        if category_id:
            params["category"] = category_id

        response = self.request("GET", f"/sites/{site_id}/search", params=params)
        response.raise_for_status()
        return response.json()

    def get_item(self, item_id: str) -> Dict[str, Any]:
        """Obtiene el detalle completo de una publicación por su ID."""
        response = self.request("GET", f"/items/{item_id}")
        response.raise_for_status()
        return response.json()

    def create_test_user(self, site_id: str = "MCO") -> Dict[str, Any]:
        """Crea un usuario de prueba oficial para operar en el entorno de desarrollo."""
        response = self.request("POST", "/users/test_user", json_data={"site_id": site_id})
        response.raise_for_status()
        return response.json()
