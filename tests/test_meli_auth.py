"""
Pruebas unitarias para el asistente OAuth (src/meli_auth.py) y utilidades de auditoría.
"""

import pytest
from src.meli_auth import parse_callback_input


def test_parse_callback_url_valid_state():
    """Extrae correctamente el código cuando la URL y el state coinciden."""
    url = "https://127.0.0.1/callback?code=TG-123456-abc&state=my_secure_state"
    code = parse_callback_input(url, expected_state="my_secure_state")
    assert code == "TG-123456-abc"


def test_parse_callback_url_invalid_state():
    """Rechaza la URL si el parámetro state no coincide."""
    url = "https://127.0.0.1/callback?code=TG-123456-abc&state=wrong_state"
    with pytest.raises(ValueError, match="state"):
        parse_callback_input(url, expected_state="my_secure_state")


def test_parse_callback_url_oauth_error():
    """Lanza un error claro si Mercado Libre devuelve error en el redirect."""
    url = "https://127.0.0.1/callback?error=access_denied&error_description=User+denied"
    with pytest.raises(ValueError, match="access_denied"):
        parse_callback_input(url, expected_state="my_secure_state")


def test_parse_callback_raw_code():
    """Acepta el código directamente si el usuario pega solo el string del code."""
    code = parse_callback_input("TG-999999-xyz", expected_state="unused")
    assert code == "TG-999999-xyz"
