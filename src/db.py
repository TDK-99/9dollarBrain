"""MySQL connection to TiDB Cloud Starter (MySQL-compatible mode)."""

import os

import pymysql

ENVIRONMENTS = ("PROD", "DEV", "BACK")
DB_PORT = 4000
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


def get_connection(env: str, dbname: str | None):
    """Open a pymysql connection to the given environment.

    Environment variables must already be loaded (e.g. with
    dotenv.load_dotenv()) before calling this function. The session runs in UTC,
    so CURRENT_TIMESTAMP stores UTC times. Autocommit is off: callers commit.

    Args:
        env: One of PROD, DEV, BACK (case-insensitive). Selects the
            DB_<ENV>_HOST / DB_<ENV>_USER / DB_<ENV>_PASS variables.
        dbname: Database to use (e.g. "second_brain"), or None for none.
    """
    env = env.upper()
    if env not in ENVIRONMENTS:
        raise ValueError(f"Unknown environment {env!r}, expected one of {ENVIRONMENTS}")

    connection = pymysql.connect(
        host=_require_env(f"DB_{env}_HOST"),
        port=DB_PORT,
        user=_require_env(f"DB_{env}_USER"),
        password=_require_env(f"DB_{env}_PASS"),
        database=dbname,
        ssl={"ca": os.getenv("DB_SSL_ROOT_CERT", DEFAULT_SSL_ROOT_CERT)},
        ssl_verify_cert=True,
        ssl_verify_identity=True,
        init_command="SET time_zone = '+00:00'",
        charset="utf8mb4",
    )
    print(f"Connected to {env} (db={dbname})")
    return connection
