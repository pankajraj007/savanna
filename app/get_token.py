import os
from pathlib import Path

from dotenv import load_dotenv
from kiteconnect import KiteConnect
from kiteconnect.exceptions import KiteException, TokenException

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    # Prefer the project's .env values over stale exported shell variables.
    load_dotenv(PROJECT_ROOT / ".env", override=True)

    api_key = (os.getenv("ZERODHA_API_KEY") or "").strip()
    api_secret = (os.getenv("ZERODHA_API_SECRET") or "").strip()
    if not api_key or not api_secret:
        raise SystemExit("Set ZERODHA_API_KEY and ZERODHA_API_SECRET in the project .env first.")

    kite = KiteConnect(api_key=api_key)
    print("Open this Kite Connect login URL and sign in:\n")
    print(kite.login_url())

    request_token = input("\nPaste the request_token from the redirect URL: ").strip()
    if not request_token:
        raise SystemExit("No request_token was provided.")

    try:
        session = kite.generate_session(request_token, api_secret=api_secret)
    except TokenException as error:
        raise SystemExit(
            "Kite rejected the request_token. Log in again to obtain a fresh token, "
            "and check that the API key and secret belong to the same app."
        ) from error
    except KiteException as error:
        raise SystemExit(f"Kite token exchange failed: {error}") from error

    access_token = session.get("access_token")
    if not access_token:
        raise SystemExit("Kite's response did not contain an access_token.")

    print("\nExchange successful. Set this value as ZERODHA_ACCESS_TOKEN in .env:\n")
    print(access_token)


if __name__ == "__main__":
    main()