"""Shared storage API with local CSV and Supabase PostgreSQL backends."""
import json
import os
import re
from contextlib import contextmanager
from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
from filelock import FileLock, Timeout

import config
from utils.pin_security import hash_pin, is_hashed


class StorageError(Exception):
    """Raised with a friendly message when data cannot be read or saved."""


# ---------- Table definitions ----------
TABLES = {
    "users": {
        "file": "users.csv", "id_col": "user_id", "prefix": "U",
        "columns": [
            "user_id", "username", "full_name", "role", "department", "phone",
            "pin", "active", "created_at",
        ],
    },
    "customers": {
        "file": "customers.csv", "id_col": "customer_id", "prefix": "C",
        "columns": ["customer_id", "name", "phone", "email", "company", "created_at"],
    },
    "instruments": {
        "file": "instruments.csv", "id_col": "instrument_id", "prefix": "I",
        "columns": ["instrument_id", "customer_id", "serial_number", "instrument_type", "created_at"],
    },
    "jobs": {
        "file": "jobs.csv", "id_col": "job_id", "prefix": "J",
        "columns": ["job_id", "customer_id", "instrument_id", "serial_number", "reason_type",
                    "description", "status", "logged_by", "logged_at", "finished_at",
                    "finished_by", "email_sent_at", "next_service_date",
                    "service_interval_months"],
    },
    "status_log": {
        "file": "status_log.csv", "id_col": "log_id", "prefix": "L",
        "columns": ["log_id", "job_id", "serial_number", "old_status", "new_status",
                    "changed_by", "changed_at"],
    },
    "expected_visits": {
        "file": "expected_visits.csv", "id_col": "serial_number", "prefix": "V",
        "columns": ["serial_number", "customer_id", "expected_date", "updated_by", "updated_at"],
    },
    "attendance": {
        "file": "attendance.csv", "id_col": "att_id", "prefix": "A",
        "columns": ["att_id", "user_id", "username", "date", "sign_in_time", "sign_out_time",
                    "sign_in_ip", "sign_out_ip", "device", "sign_in_distance_m",
                    "sign_in_accuracy_m", "sign_out_distance_m", "sign_out_accuracy_m"],
    },
}

_LOCK_PATH = os.path.join(config.DATA_DIR, ".storage.lock")
_AUXILIARY_TABLES = ("app_settings", "estimates", "reminder_logs", "app_assets")
_POSTGRES_COLUMN_TYPES = {
    "users": {"created_at": "timestamp"},
    "customers": {"created_at": "timestamp"},
    "instruments": {"created_at": "timestamp"},
    "jobs": {
        "logged_at": "timestamp",
        "finished_at": "timestamp",
        "email_sent_at": "timestamp",
        "next_service_date": "date",
        "service_interval_months": "integer",
    },
    "status_log": {"changed_at": "timestamp"},
    "expected_visits": {"expected_date": "date", "updated_at": "timestamp"},
    "attendance": {
        "date": "date",
        "sign_in_time": "time",
        "sign_out_time": "time",
        "sign_in_distance_m": "float",
        "sign_in_accuracy_m": "float",
        "sign_out_distance_m": "float",
        "sign_out_accuracy_m": "float",
    },
    "app_assets": {"updated_at": "timestamp"},
}


# ---------- Time helpers (Africa/Accra) ----------
def now() -> datetime:
    return datetime.now(ZoneInfo(config.TIMEZONE))


def now_str() -> str:
    return now().strftime("%Y-%m-%d %H:%M:%S")


def today_str() -> str:
    return now().strftime("%Y-%m-%d")


# ---------- Internals ----------
@contextmanager
def _locked():
    """Only one save at a time, even across several users/browsers."""
    os.makedirs(config.DATA_DIR, exist_ok=True)
    try:
        with FileLock(_LOCK_PATH, timeout=15):
            yield
    except Timeout:
        raise StorageError("The system is busy saving another change. Please try again.")


def _path(table: str) -> str:
    return os.path.join(config.DATA_DIR, TABLES[table]["file"])


def _use_postgres() -> bool:
    backend = config.get_secret("STORAGE_BACKEND").strip().lower()
    if not backend:
        backend = "postgres" if config.get_secret("DATABASE_URL").strip() else "csv"
    if backend not in {"csv", "postgres"}:
        raise StorageError("STORAGE_BACKEND must be either 'csv' or 'postgres'.")
    return backend == "postgres"


def uses_postgres() -> bool:
    return _use_postgres()


def pin_for_storage(pin: str) -> str:
    """Hash PINs consistently for local and PostgreSQL storage."""
    value = str(pin).strip()
    if not value or is_hashed(value):
        return value
    return hash_pin(value)


def _postgres_value(table: str, column: str, value):
    value = _clean(value).strip()
    value_type = _POSTGRES_COLUMN_TYPES.get(table, {}).get(column)
    if not value_type:
        return value
    if not value:
        return None
    try:
        if value_type == "timestamp":
            return datetime.fromisoformat(value)
        if value_type == "date":
            return date.fromisoformat(value)
        if value_type == "time":
            return time.fromisoformat(value)
        if value_type == "integer":
            return int(value)
        if value_type == "float":
            return float(value)
    except (TypeError, ValueError) as exc:
        raise StorageError(
            f"Invalid {column} value for the {table} record."
        ) from exc
    raise StorageError(f"Unsupported PostgreSQL type mapping for {table}.{column}.")


def _ensure_postgres_initial_admin(connection) -> None:
    connection.execute("SELECT pg_advisory_xact_lock(%s)", (741624801,))
    has_users = connection.execute(
        "SELECT EXISTS (SELECT 1 FROM public.users LIMIT 1) AS has_users"
    ).fetchone()["has_users"]
    if has_users:
        return

    initial_pin = config.get_secret("INITIAL_ADMIN_PIN").strip()
    if not initial_pin.isdigit() or not (
        config.PIN_MIN_LENGTH <= len(initial_pin) <= config.PIN_MAX_LENGTH
    ):
        raise StorageError(
            "The PostgreSQL users table is empty. Set INITIAL_ADMIN_PIN in "
            "Streamlit secrets to a 4-8 digit PIN before creating the first administrator."
        )

    admin = config.DEFAULT_ADMIN
    next_id = connection.execute(
        "SELECT nextval('public.users_id_seq') AS value"
    ).fetchone()["value"]
    connection.execute(
        """
        INSERT INTO public.users
            (user_id, username, full_name, role, department, phone, pin, active, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            f"U{next_id:04d}",
            admin["username"],
            admin["full_name"],
            config.ROLE_ADMIN,
            "",
            "",
            pin_for_storage(initial_pin),
            "Yes",
            _postgres_value("users", "created_at", now_str()),
        ),
    )


@contextmanager
def _postgres_connection():
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise StorageError(
            "PostgreSQL support is missing. Install the project requirements first."
        ) from exc

    database_url = config.get_secret("DATABASE_URL").strip()
    if not database_url:
        raise StorageError("Set DATABASE_URL in Streamlit secrets to use PostgreSQL.")

    connection = None
    try:
        from psycopg.conninfo import conninfo_to_dict

        conninfo = conninfo_to_dict(database_url)
        sslmode = conninfo.get("sslmode", "require").lower()
        if sslmode not in {"require", "verify-ca", "verify-full"}:
            sslmode = "require"
        connection = psycopg.connect(
            database_url,
            row_factory=dict_row,
            prepare_threshold=None,
            connect_timeout=10,
            sslmode=sslmode,
        )
        with connection:
            yield connection
    except psycopg.errors.UniqueViolation:
        raise StorageError("A record with the same unique value already exists.") from None
    except psycopg.errors.ForeignKeyViolation:
        raise StorageError(
            "This record refers to related data that does not exist."
        ) from None
    except psycopg.Error as exc:
        raise StorageError(
            f"PostgreSQL operation failed ({type(exc).__name__}). Check the "
            "connection URI, SSL mode, schema, and database permissions."
        ) from None
    finally:
        if connection is not None:
            connection.close()


def _table_columns(table: str) -> list:
    try:
        return TABLES[table]["columns"]
    except KeyError as exc:
        raise StorageError(f"Unknown data table: {table}") from exc


def _clean(value) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return ""
    return str(value)


def _write_df(table: str, df: pd.DataFrame) -> None:
    """Write to a temp file then swap it in, so a crash never corrupts the real file."""
    path = _path(table)
    tmp = os.path.join(config.DATA_DIR, "~tmp_" + TABLES[table]["file"])
    try:
        df.to_csv(tmp, index=False, encoding="utf-8-sig")
        os.replace(tmp, path)
    except PermissionError:
        raise StorageError(
            f"Cannot save {TABLES[table]['file']}. If it is open in Excel, close it and try again."
        )
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _read_df(table: str) -> pd.DataFrame:
    path = _path(table)
    columns = TABLES[table]["columns"]
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        _write_df(table, pd.DataFrame(columns=columns))
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        df = pd.DataFrame(columns=columns)
    except PermissionError:
        raise StorageError(
            f"Cannot read {TABLES[table]['file']}. If it is open in Excel, close it and try again."
        )
    for col in columns:                      # add any missing columns
        if col not in df.columns:
            df[col] = ""
    extras = [c for c in df.columns if c not in columns]
    return df[columns + extras]


def _next_id(df: pd.DataFrame, id_col: str, prefix: str) -> str:
    if df.empty:
        return f"{prefix}0001"
    nums = pd.to_numeric(df[id_col].str.extract(r"(\d+)$")[0], errors="coerce").dropna()
    n = int(nums.max()) + 1 if not nums.empty else 1
    return f"{prefix}{n:04d}"


# ---------- Public functions (keep these names if you switch to SQLite) ----------
def init_storage() -> None:
    """Initialize local CSV files or validate the configured PostgreSQL schema."""
    if _use_postgres():
        expected = [*TABLES, *_AUXILIARY_TABLES]
        with _postgres_connection() as connection:
            for table in expected:
                exists = connection.execute(
                    "SELECT to_regclass(%s) IS NOT NULL AS table_exists",
                    (f"public.{table}",),
                ).fetchone()["table_exists"]
                if not exists:
                    raise StorageError(
                        f"PostgreSQL table '{table}' is missing. Apply "
                        "supabase/schema.sql before starting the app."
                    )
            _ensure_postgres_initial_admin(connection)
        return

    with _locked():
        for table, cfg in TABLES.items():
            path = _path(table)
            if not os.path.exists(path) or os.path.getsize(path) == 0:
                _write_df(table, pd.DataFrame(columns=cfg["columns"]))
        users = _read_df("users")
        if not users.empty:
            hashed_pins = users["pin"].map(pin_for_storage)
            if not hashed_pins.equals(users["pin"]):
                users["pin"] = hashed_pins
                _write_df("users", users)
    if read_table("users").empty:
        initial_pin = config.get_secret("INITIAL_ADMIN_PIN")
        if not initial_pin.isdigit() or not (
            config.PIN_MIN_LENGTH <= len(initial_pin) <= config.PIN_MAX_LENGTH
        ):
            raise StorageError(
                "The users table is empty. Set INITIAL_ADMIN_PIN in Streamlit "
                "secrets to a 4-8 digit PIN before creating the first administrator."
            )
        admin = config.DEFAULT_ADMIN
        append_row("users", {
            "username": admin["username"],
            "full_name": admin["full_name"],
            "role": config.ROLE_ADMIN,
            "pin": pin_for_storage(initial_pin),
            "active": "Yes",
        })


def read_table(table: str) -> pd.DataFrame:
    """Return the whole table as a DataFrame (all values are text)."""
    columns = _table_columns(table)
    if _use_postgres():
        from psycopg import sql

        with _postgres_connection() as connection:
            rows = connection.execute(
                sql.SQL("SELECT * FROM {} ORDER BY {}").format(
                    sql.Identifier(table), sql.Identifier(TABLES[table]["id_col"])
                )
            ).fetchall()
        return pd.DataFrame(rows, columns=columns).fillna("").astype(str)
    return _read_df(table)


def _append_postgres_row(connection, table: str, row: dict) -> dict:
    from psycopg import sql

    columns = _table_columns(table)
    cfg = TABLES[table]
    new = {column: _clean(row.get(column, "")) for column in columns}
    if table == "users":
        new["pin"] = pin_for_storage(new.get("pin", ""))
    if not new[cfg["id_col"]]:
        sequence = f"public.{table}_id_seq"
        next_value = connection.execute(
            "SELECT nextval(%s::regclass) AS value", (sequence,)
        ).fetchone()["value"]
        new[cfg["id_col"]] = f"{cfg['prefix']}{next_value:04d}"
    if "created_at" in new and not new["created_at"]:
        new["created_at"] = now_str()
    identifiers = sql.SQL(", ").join(sql.Identifier(column) for column in columns)
    placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in columns)
    saved = connection.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
            sql.Identifier(table), identifiers, placeholders
        ),
        tuple(_postgres_value(table, column, new[column]) for column in columns),
    ).fetchone()
    return {key: _clean(value) for key, value in saved.items()}


def append_row(table: str, row: dict) -> dict:
    """Add one row. The ID and created_at are filled in automatically. Returns the saved row."""
    columns = _table_columns(table)
    cfg = TABLES[table]
    new = {col: _clean(row.get(col, "")) for col in columns}
    if table == "users":
        new["pin"] = pin_for_storage(new.get("pin", ""))

    if _use_postgres():
        with _postgres_connection() as connection:
            return _append_postgres_row(connection, table, new)

    with _locked():
        df = _read_df(table)                 # reload right before writing
        new = {col: _clean(row.get(col, "")) for col in df.columns}
        if not new[cfg["id_col"]]:
            new[cfg["id_col"]] = _next_id(df, cfg["id_col"], cfg["prefix"])
        if "created_at" in new and not new["created_at"]:
            new["created_at"] = now_str()
        df = pd.DataFrame([new]) if df.empty else pd.concat([df, pd.DataFrame([new])], ignore_index=True)
        _write_df(table, df)
    return new


def append_job_with_status(job: dict, status_log: dict) -> dict:
    if _use_postgres():
        with _postgres_connection() as connection:
            saved_job = _append_postgres_row(connection, "jobs", job)
            log = dict(status_log)
            log["job_id"] = saved_job["job_id"]
            _append_postgres_row(connection, "status_log", log)
        return saved_job

    saved_job = append_row("jobs", job)
    log = dict(status_log)
    log["job_id"] = saved_job["job_id"]
    append_row("status_log", log)
    return saved_job


def transition_job_status(
    job_id: str,
    expected_old: str,
    updates: dict,
    changed_by: str,
) -> tuple[str, str]:
    if not _use_postgres():
        raise StorageError("Atomic job status updates require PostgreSQL.")

    from psycopg import sql

    columns = _table_columns("jobs")
    safe_updates = {
        key: _postgres_value("jobs", key, value)
        for key, value in updates.items()
        if key in columns
    }
    new_status = _clean(updates.get("status", ""))
    if not new_status:
        raise StorageError("A new job status is required.")

    with _postgres_connection() as connection:
        current = connection.execute(
            "SELECT status, serial_number FROM public.jobs "
            "WHERE job_id = %s FOR UPDATE",
            (str(job_id),),
        ).fetchone()
        if current is None:
            return "missing", ""
        if current["status"] == config.STATUS_FINISHED:
            return "finished", current["status"]
        if current["status"] != expected_old:
            return "changed", current["status"]

        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(key))
            for key in safe_updates
        )
        connection.execute(
            sql.SQL("UPDATE public.jobs SET {} WHERE job_id = %s").format(
                assignments
            ),
            (*safe_updates.values(), str(job_id)),
        )
        _append_postgres_row(connection, "status_log", {
            "job_id": str(job_id),
            "serial_number": current["serial_number"],
            "old_status": current["status"],
            "new_status": new_status,
            "changed_by": changed_by,
            "changed_at": now_str(),
        })

    return "updated", current["serial_number"]


def upsert_expected_visit(visit: dict) -> None:
    columns = _table_columns("expected_visits")
    new = {column: _clean(visit.get(column, "")) for column in columns}
    if not new["serial_number"]:
        raise StorageError("An instrument serial number is required.")
    if _use_postgres():
        update_columns = [column for column in columns if column != "serial_number"]
        assignments = ", ".join(
            f"{column} = EXCLUDED.{column}" for column in update_columns
        )
        placeholders = ", ".join(["%s"] * len(columns))
        values = tuple(
            _postgres_value("expected_visits", column, new[column])
            for column in columns
        )
        with _postgres_connection() as connection:
            connection.execute(
                f"""
                INSERT INTO public.expected_visits ({", ".join(columns)})
                VALUES ({placeholders})
                ON CONFLICT (serial_number) DO UPDATE SET {assignments}
                """,
                values,
            )
        return

    existing = read_table("expected_visits")
    if existing["serial_number"].eq(new["serial_number"]).any():
        update_row(
            "expected_visits",
            new["serial_number"],
            {key: value for key, value in new.items() if key != "serial_number"},
        )
    else:
        append_row("expected_visits", new)


def update_row(table: str, id_value: str, updates: dict) -> bool:
    """Change fields of the row whose ID matches. Returns False if no such row."""
    columns = _table_columns(table)
    id_col = TABLES[table]["id_col"]
    updates = dict(updates)
    if table == "users" and "pin" in updates:
        updates["pin"] = pin_for_storage(updates["pin"])
    if _use_postgres():
        from psycopg import sql

        safe_updates = {
            key: _postgres_value(table, key, value)
            for key, value in updates.items()
            if key in columns
        }
        if not safe_updates:
            with _postgres_connection() as connection:
                row = connection.execute(
                    sql.SQL("SELECT 1 FROM {} WHERE {} = %s").format(
                        sql.Identifier(table), sql.Identifier(id_col)
                    ),
                    (str(id_value),),
                ).fetchone()
            return row is not None
        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(key)) for key in safe_updates
        )
        with _postgres_connection() as connection:
            result = connection.execute(
                sql.SQL("UPDATE {} SET {} WHERE {} = %s").format(
                    sql.Identifier(table), assignments, sql.Identifier(id_col)
                ),
                (*safe_updates.values(), str(id_value)),
            )
        return result.rowcount > 0

    with _locked():
        df = _read_df(table)
        mask = df[id_col] == str(id_value)
        if not mask.any():
            return False
        for col, val in updates.items():
            if col in df.columns:
                df.loc[mask, col] = _clean(val)
        _write_df(table, df)
    return True


def update_user_account(user_id: str, username: str, updates: dict) -> bool:
    """Update an account by ID and username, avoiding collisions in legacy CSV data."""
    columns = _table_columns("users")
    safe_updates = {key: _clean(value) for key, value in updates.items() if key in columns}
    if "pin" in safe_updates:
        safe_updates["pin"] = pin_for_storage(safe_updates["pin"])
    if not safe_updates:
        return False

    if _use_postgres():
        from psycopg import sql

        assignments = sql.SQL(", ").join(
            sql.SQL("{} = %s").format(sql.Identifier(key)) for key in safe_updates
        )
        with _postgres_connection() as connection:
            result = connection.execute(
                sql.SQL(
                    "UPDATE users SET {} WHERE user_id = %s AND username = %s"
                ).format(assignments),
                (*safe_updates.values(), str(user_id), str(username)),
            )
        return result.rowcount > 0

    with _locked():
        df = _read_df("users")
        mask = (df["user_id"] == str(user_id)) & (df["username"] == str(username))
        if not mask.any():
            return False
        for column, value in safe_updates.items():
            df.loc[mask, column] = value
        _write_df("users", df)
    return True


def write_table(table: str, df: pd.DataFrame) -> None:
    """Replace the whole table (used rarely, e.g. admin import)."""
    columns = _table_columns(table)
    df = df.copy()
    for col in columns:
        if col not in df.columns:
            df[col] = ""
    df = df[columns].astype(str).replace({"nan": "", "None": "", "NaT": ""})
    if table == "users":
        df["pin"] = df["pin"].map(pin_for_storage)
    if _use_postgres():
        from psycopg import sql

        identifiers = sql.SQL(", ").join(sql.Identifier(col) for col in columns)
        placeholders = sql.SQL(", ").join(sql.Placeholder() for _ in columns)
        with _postgres_connection() as connection:
            connection.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(table)))
            if not df.empty:
                query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                    sql.Identifier(table), identifiers, placeholders
                )
                with connection.cursor() as cursor:
                    cursor.executemany(
                        query,
                        (
                            tuple(
                                _postgres_value(table, column, value)
                                for column, value in zip(columns, record)
                            )
                            for record in df.itertuples(index=False, name=None)
                        ),
                    )
        return
    with _locked():
        _write_df(table, df)


def read_app_setting(key: str, default=None):
    if not re.fullmatch(r"[a-z0-9_-]+", key):
        raise StorageError("Invalid application setting key.")
    if _use_postgres():
        with _postgres_connection() as connection:
            row = connection.execute(
                "SELECT value FROM app_settings WHERE key = %s", (key,)
            ).fetchone()
        return default if row is None else row["value"]

    path = Path(config.DATA_DIR) / f"{key}.json"
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise StorageError(f"Could not read application setting '{key}': {exc}") from exc


def write_app_setting(key: str, value) -> None:
    if not re.fullmatch(r"[a-z0-9_-]+", key):
        raise StorageError("Invalid application setting key.")
    if _use_postgres():
        from psycopg.types.json import Jsonb

        with _postgres_connection() as connection:
            connection.execute(
                """
                INSERT INTO app_settings (key, value) VALUES (%s, %s)
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
                """,
                (key, Jsonb(value)),
            )
        return

    path = Path(config.DATA_DIR) / f"{key}.json"
    tmp = path.with_suffix(path.suffix + ".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(value, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as exc:
        raise StorageError(f"Could not save application setting '{key}': {exc}") from exc
    finally:
        if tmp.exists():
            tmp.unlink()


def read_app_asset(key: str):
    if not re.fullmatch(r"[a-z0-9_-]+", key):
        raise StorageError("Invalid application asset key.")
    if not _use_postgres():
        return None
    with _postgres_connection() as connection:
        row = connection.execute(
            "SELECT content_type, data FROM app_assets WHERE asset_key = %s",
            (key,),
        ).fetchone()
    if row is None:
        return None
    return row["content_type"], bytes(row["data"])


def write_app_asset(key: str, content_type: str, data: bytes) -> None:
    if not re.fullmatch(r"[a-z0-9_-]+", key):
        raise StorageError("Invalid application asset key.")
    if content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise StorageError("Unsupported application asset content type.")
    if not _use_postgres():
        raise StorageError("Application assets can only be stored in PostgreSQL.")
    with _postgres_connection() as connection:
        connection.execute(
            """
            INSERT INTO app_assets (asset_key, content_type, data, updated_at)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (asset_key) DO UPDATE
            SET content_type = EXCLUDED.content_type,
                data = EXCLUDED.data,
                updated_at = EXCLUDED.updated_at
            """,
            (
                key,
                content_type,
                bytes(data),
                _postgres_value("app_assets", "updated_at", now_str()),
            ),
        )


def append_estimate(record: dict) -> None:
    if _use_postgres():
        from psycopg.types.json import Jsonb

        with _postgres_connection() as connection:
            connection.execute("INSERT INTO estimates (data) VALUES (%s)", (Jsonb(record),))
        return

    path = Path(config.DATA_DIR) / "estimates.xlsx"
    try:
        old = pd.read_excel(path, engine="openpyxl") if path.exists() else pd.DataFrame()
        pd.concat([old, pd.DataFrame([record])], ignore_index=True).to_excel(path, index=False)
    except (OSError, PermissionError, ValueError) as exc:
        raise StorageError(f"Could not save estimate history: {exc}") from exc


def read_estimates() -> pd.DataFrame:
    if _use_postgres():
        with _postgres_connection() as connection:
            rows = connection.execute(
                "SELECT data FROM estimates ORDER BY estimate_id"
            ).fetchall()
        return pd.DataFrame([row["data"] for row in rows]).fillna("")

    path = Path(config.DATA_DIR) / "estimates.xlsx"
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_excel(path, engine="openpyxl").fillna("")
    except (OSError, ValueError) as exc:
        raise StorageError(f"Could not read estimate history: {exc}") from exc


def read_reminder_logs(columns: list) -> pd.DataFrame:
    if _use_postgres():
        with _postgres_connection() as connection:
            rows = connection.execute(
                "SELECT data FROM reminder_logs ORDER BY log_id"
            ).fetchall()
        return pd.DataFrame([row["data"] for row in rows], columns=columns).fillna("")

    data_dir = Path(config.DATA_DIR)
    path = data_dir / "reminder_log.xlsx"
    if not path.exists():
        path = data_dir / "reminder_log.csv"
    if not path.exists():
        return pd.DataFrame(columns=columns)
    try:
        log = pd.read_excel(path, dtype=object, engine="openpyxl")
    except (OSError, ValueError) as exc:
        raise StorageError(f"Could not read reminder history: {exc}") from exc
    for column in columns:
        if column not in log.columns:
            log[column] = ""
    return log[columns]


def append_reminder_log(record: dict, columns: list) -> None:
    if _use_postgres():
        from psycopg.types.json import Jsonb

        with _postgres_connection() as connection:
            connection.execute(
                "INSERT INTO reminder_logs (data) VALUES (%s)", (Jsonb(record),)
            )
        return

    path = Path(config.DATA_DIR) / "reminder_log.xlsx"
    try:
        old = read_reminder_logs(columns)
        pd.concat([old, pd.DataFrame([record], columns=columns)], ignore_index=True).to_excel(
            path, index=False
        )
    except (OSError, PermissionError, ValueError) as exc:
        raise StorageError(f"Could not save reminder history: {exc}") from exc