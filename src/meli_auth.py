"""
Asistente interactivo OAuth 2.0 para autorizar la aplicación de Mercado Libre
por primera vez y guardar MELI_ACCESS_TOKEN y MELI_REFRESH_TOKEN en el archivo .env local.
"""

import os
import secrets
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from dotenv import load_dotenv, set_key

from src.meli_client import MeliClient

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def parse_callback_input(user_input: str, expected_state: str) -> str:
    """
    Extrae el parámetro 'code' desde la URL completa de redirección
    o acepta el código directo, validando el parámetro 'state' si está presente.
    """
    raw = user_input.strip()
    if not raw:
        raise ValueError("No se ingresó ninguna URL ni código de autorización.")

    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        params = parse_qs(parsed.query)
        if "error" in params:
            error_desc = params.get("error_description", [""])[0]
            raise ValueError(f"Mercado Libre devolvió error OAuth: {params['error'][0]} ({error_desc})")

        returned_state = params.get("state", [None])[0]
        if returned_state != expected_state:
            raise ValueError(
                "El parámetro 'state' devuelto no coincide con el enviado; "
                "posible sesión antigua o solicitud inválida."
            )

        code = params.get("code", [None])[0]
        if not code:
            raise ValueError("La URL pegada no contiene el parámetro 'code'.")
        return code

    return raw


def run_auth_flow() -> None:
    """Ejecuta el flujo guiado de autorización OAuth 2.0 y guarda los tokens en .env."""
    load_dotenv(ENV_PATH, override=True)

    app_id = os.getenv("MELI_APP_ID", "").strip()
    secret_key = os.getenv("MELI_SECRET_KEY", "").strip()
    redirect_uri = os.getenv("MELI_REDIRECT_URI", "https://127.0.0.1/callback").strip()

    if not app_id or "aqui" in app_id.lower():
        raise RuntimeError("Configura MELI_APP_ID en tu archivo .env antes de continuar.")
    if not secret_key or "aqui" in secret_key.lower():
        raise RuntimeError("Pega tu MELI_SECRET_KEY real en tu archivo .env antes de continuar.")

    client = MeliClient(app_id=app_id, secret_key=secret_key, redirect_uri=redirect_uri)
    state = secrets.token_urlsafe(16)
    auth_url = client.get_authorization_url(state=state)

    print("\n" + "=" * 70)
    print("🔐 AUTORIZACIÓN INICIAL DE MERCADO LIBRE (ELRAYOTECH)")
    print("=" * 70)
    print("1. Abre este enlace en tu navegador (con tu sesión de ELRAYOTECH abierta):\n")
    print(f"   {auth_url}\n")
    print("2. Haz clic en 'Permitir'. El navegador te redirigirá a https://127.0.0.1/callback?code=...")
    print("   (Es normal si el navegador dice que no puede cargar la página).")
    print("3. Copia TODA la URL de la barra de direcciones y pégala aquí abajo.\n")

    user_input = input("Pega la URL completa (o solo el code): ")
    code = parse_callback_input(user_input, expected_state=state)

    token_data = client.exchange_code_for_token(code)

    set_key(str(ENV_PATH), "MELI_ACCESS_TOKEN", token_data["access_token"])
    if token_data.get("refresh_token"):
        set_key(str(ENV_PATH), "MELI_REFRESH_TOKEN", token_data["refresh_token"])

    print("\n✅ ¡Tokens guardados exitosamente en .env (nunca se imprimen ni se suben a Git)!")
    print(f"   - user_id autorizado: {token_data.get('user_id')}")
    print(f"   - expira en: {token_data.get('expires_in')} segundos (auto-renovable con refresh_token)")
    print(f"   - scope otorgado: {token_data.get('scope')}")


if __name__ == "__main__":
    run_auth_flow()
