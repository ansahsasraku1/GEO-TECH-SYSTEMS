"""Import the existing local mock data into an empty Supabase PostgreSQL database."""
import argparse
import json
from datetime import date, datetime
from pathlib import Path

import pandas as pd

import config
from utils import storage
from utils.pin_security import hash_pin, is_hashed


DATA_DIR = Path(config.DATA_DIR)


def _json_safe(value):
    if value is None:
        return ""
    if isinstance(value, (datetime, date, pd.Timestamp)):
        return value.isoformat()
    if hasattr(value, "item"):
        value = value.item()
    if pd.isna(value):
        return ""
    return value


def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="cp1252")


def _source_tables() -> dict:
    result = {}
    for table, cfg in storage.TABLES.items():
        path = DATA_DIR / cfg["file"]
        if not path.exists():
            result[table] = pd.DataFrame(columns=cfg["columns"])
            continue
        df = _read_csv(path)
        extra_columns = [column for column in df.columns if column not in cfg["columns"]]
        if extra_columns:
            raise ValueError(f"{path.name} has unsupported columns: {', '.join(extra_columns)}")
        for column in cfg["columns"]:
            if column not in df:
                df[column] = ""
        result[table] = df[cfg["columns"]].fillna("").astype(str)
    return result


def _source_estimates() -> list:
    path = DATA_DIR / "estimates.xlsx"
    if not path.exists():
        return []
    records = pd.read_excel(path, engine="openpyxl").to_dict(orient="records")
    return [
        {str(key): _json_safe(value) for key, value in record.items()}
        for record in records
    ]


def _source_settings():
    path = DATA_DIR / "estimate_settings.json"
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as file:
        settings = json.load(file)
    if not isinstance(settings, dict):
        raise ValueError("estimate_settings.json must contain a JSON object.")
    return settings


def _source_reminder_logs() -> list:
    path = DATA_DIR / "reminder_log.xlsx"
    if not path.exists():
        path = DATA_DIR / "reminder_log.csv"
    if not path.exists():
        return []
    records = pd.read_excel(path, engine="openpyxl").to_dict(orient="records")
    return [
        {str(key): _json_safe(value) for key, value in record.items()}
        for record in records
    ]


def _normalize_record(table: str, row: dict) -> dict:
    record = {column: str(row.get(column, "") or "") for column in storage.TABLES[table]["columns"]}
    id_column = storage.TABLES[table]["id_col"]
    if not record[id_column]:
        raise ValueError(f"{table} contains a row without its '{id_column}' value.")
    if table == "users" and record["pin"] and not is_hashed(record["pin"]):
        record["pin"] = hash_pin(record["pin"])
    return record


def migrate(dry_run: bool = False) -> None:
    tables = _source_tables()
    estimates = _source_estimates()
    settings = _source_settings()
    reminder_logs = _source_reminder_logs()

    counts = {name: len(frame) for name, frame in tables.items()}
    counts.update({
        "estimates": len(estimates),
        "estimate_settings": int(settings is not None),
        "reminder_logs": len(reminder_logs),
    })

    with storage._postgres_connection() as connection:
        from psycopg import sql

        for table in (*storage.TABLES, "app_settings", "estimates", "reminder_logs"):
            result = connection.execute(
                sql.SQL("SELECT COUNT(*) AS count FROM {}").format(
                    sql.Identifier("public", table)
                )
            ).fetchone()
            if result["count"]:
                raise RuntimeError(
                    f"Target table '{table}' is not empty. Import is all-or-nothing; "
                    "use a fresh database or back it up and empty it first."
                )
        if dry_run:
            print("Dry run: source rows ready to import (target tables are empty).")
            for table, count in counts.items():
                print(f"{table}: {count}")
            return

        from psycopg.types.json import Jsonb

        for table, frame in tables.items():
            columns = storage.TABLES[table]["columns"]
            query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                sql.Identifier(table),
                sql.SQL(", ").join(sql.Identifier(column) for column in columns),
                sql.SQL(", ").join(sql.Placeholder() for _ in columns),
            )
            records = [
                _normalize_record(table, row)
                for row in frame.to_dict(orient="records")
            ]
            if records:
                with connection.cursor() as cursor:
                    cursor.executemany(
                        query,
                        [tuple(record[column] for column in columns) for record in records],
                    )
            prefix_len = len(storage.TABLES[table]["prefix"])
            max_id = max(
                (
                    int(record[storage.TABLES[table]["id_col"]][prefix_len:])
                    for record in records
                    if record[storage.TABLES[table]["id_col"]][prefix_len:].isdigit()
                ),
                default=0,
            )
            connection.execute(
                "SELECT setval(%s::regclass, %s, %s)",
                (f"public.{table}_id_seq", max(max_id, 1), max_id > 0),
            )

        if settings is not None:
            connection.execute(
                "INSERT INTO app_settings (key, value) VALUES (%s, %s)",
                ("estimate_settings", Jsonb(settings)),
            )
        for record in estimates:
            connection.execute("INSERT INTO estimates (data) VALUES (%s)", (Jsonb(record),))
        for record in reminder_logs:
            connection.execute("INSERT INTO reminder_logs (data) VALUES (%s)", (Jsonb(record),))

    print("Import complete. Source files were left unchanged.")
    for table, count in counts.items():
        print(f"{table}: {count}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run", action="store_true",
        help="check source files and target table emptiness without importing data",
    )
    args = parser.parse_args()
    migrate(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
