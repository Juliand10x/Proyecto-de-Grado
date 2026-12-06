"""
Pruebas unitarias para el cliente de la API de Mercado Libre (src/meli_client.py).
Utiliza mocks para validar el flujo OAuth 2.0, refresh token y manejo de errores.
"""

from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse
import pytest
import requests
from src.meli_client import MeliClient


@pytest.fixture
def meli_client():
    """Instancia del cliente con credenciales de prueba."""
    return MeliClient(
        app_id="123456789",
        secret_key="secret_xyz",
        redirect_uri="https://juliand10x.github.io/callback",
        access_token="APP_USR-test-token",
        refresh_token="TG-test-refresh",
    )


def test_get_authorization_url(meli_client):
    """Verifica la construcción de la URL de autorización OAuth."""
    url = meli_client.get_authorization_url(state="secure_state_123")
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    assert url.startswith("https://auth.mercadolibre.com.co/authorization")
    assert qs["client_id"] == ["123456789"]
    assert qs["redirect_uri"] == ["https://juliand10x.github.io/callback"]
    assert qs["response_type"] == ["code"]
    assert qs["state"] == ["secure_state_123"]


def test_exchange_code_for_token(meli_client):
    """Valida el intercambio de código por tokens."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "access_token": "NEW_ACCESS_TOKEN",
        "refresh_token": "NEW_REFRESH_TOKEN",
        "expires_in": 21600,
        "user_id": 987654321,
    }

    with patch.object(meli_client.session, "post", return_value=mock_response) as mock_post:
        tokens = meli_client.exchange_code_for_token("test_auth_code")
        assert tokens["access_token"] == "NEW_ACCESS_TOKEN"
        assert meli_client.access_token == "NEW_ACCESS_TOKEN"
        assert meli_client.refresh_token == "NEW_REFRESH_TOKEN"
        mock_post.assert_called_once()


def test_auto_refresh_on_401(meli_client):
    """Valida que ante un HTTP 401 el cliente refresque el token y reintente la petición."""
    # Primer request retorna 401 (token expirado)
    expired_resp = MagicMock()
    expired_resp.status_code = 401

    # Segundo request (reintento) retorna 200 (éxito)
    success_resp = MagicMock()
    success_resp.status_code = 200
    success_resp.json.return_value = {"id": "MCO123456", "title": "Memoria RAM"}

    # Mock para refresh_access_token
    refresh_resp = MagicMock()
    refresh_resp.status_code = 200
    refresh_resp.json.return_value = {
        "access_token": "REFRESHED_TOKEN",
        "refresh_token": "NEXT_REFRESH_TOKEN",
    }

    with patch.object(meli_client.session, "request", side_effect=[expired_resp, success_resp]) as mock_req, \
         patch.object(meli_client.session, "post", return_value=refresh_resp) as mock_post:

        resp = meli_client.request("GET", "/items/MCO123456", auto_refresh=True)

        assert resp.status_code == 200
        assert mock_req.call_count == 2
        assert mock_post.call_count == 1
        assert meli_client.access_token == "REFRESHED_TOKEN"


def test_get_category_public_endpoint(meli_client):
    """Verifica que el método de categoría construya la URL correcta."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"id": "MCO1694", "name": "Memorias RAM"}

    with patch.object(meli_client, "request", return_value=mock_resp) as mock_req:
        data = meli_client.get_category("MCO1694")
        assert data["name"] == "Memorias RAM"
        mock_req.assert_called_once_with("GET", "/categories/MCO1694")
