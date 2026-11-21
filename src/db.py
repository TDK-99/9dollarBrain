"""PostgreSQL connection to TiDB Cloud Starter (PostgreSQL-compatible mode)."""

import os

import psycopg2
from dotenv import load_dotenv

load_dotenv()

ENVIRONMENTS = ("PROD", "DEV", "BACK")
DB_PORT = 5432
# Default CA bundle path on Fedora/macOS. On Ubuntu (e.g. GitHub runners)
# set DB_SSL_ROOT_CERT=/etc/ssl/certs/ca-certificates.crt.
DEFAULT_SSL_ROOT_CERT = "/etc/ssl/cert.pem"


def _require_env(key: str) -> str:
    """Return the value of an environment variable, failing loudly if missing.

    The error names the key only, never a value.
    """
    value = os.getenv(key)
    if not value:
        raise RuntimeError(f"Missing environment variable: {key}")
    return value


def get_connection(env: str, dbname: str | None = None):
    """Open a psycopg2 connection to the given environment.

    Args:
        env: One of PROD, DEV, BACK (case-insensitive). Selects the
            DB_<ENV>_HOST / DB_<ENV>_USER / DB_<ENV>_PASS variables.
        dbname: Name of the database to connect to. If omitted, it is not
            sent and the server/libpq default applies (libpq defaults to
            the user name).
    """
    env = env.upper()
    if env not in ENVIRONMENTS:
        raise ValueError(f"Unknown environment {env!r}, expected one of {ENVIRONMENTS}")

    params = {
        "host": _require_env(f"DB_{env}_HOST"),
        "port": DB_PORT,
        "user": _require_env(f"DB_{env}_USER"),
        "password": _require_env(f"DB_{env}_PASS"),
        "sslmode": "verify-full",
        "sslrootcert": os.getenv("DB_SSL_ROOT_CERT", DEFAULT_SSL_ROOT_CERT),
    }
    if dbname:
        params["dbname"] = dbname

    return psycopg2.connect(**params)
