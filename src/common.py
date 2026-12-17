import configparser
import logging
from pathlib import Path

from sqlalchemy import URL, create_engine, text

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "settings.ini"


def load_config():
    config = configparser.ConfigParser()
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            "Copy config/settings.example.ini to config/settings.ini and set your PostgreSQL credentials."
        )
    config.read(CONFIG_PATH)
    return config


def setup_logger(config):
    """
    Create the log directory and log file automatically.

    Required format:
    script_name.py started at DD/MM/YYYY HH:MM:SS
    step_1: ...
    step_1 completed successfully.
    script_name.py completed at DD/MM/YYYY HH:MM:SS
    """
    log_path = ROOT / config["paths"]["log_file"]
    log_path.parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("json_xml_parser")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    # Close previous handlers before replacing them (useful when both scripts
    # are run in the same Python session).
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)

    # No automatic timestamp/level prefix: each script writes the exact
    # requirement-style messages, including its own start/end timestamps.
    formatter = logging.Formatter("%(message)s")

    file_handler = logging.FileHandler(log_path, mode="a", encoding="utf-8")
    console_handler = logging.StreamHandler()
    for handler in (file_handler, console_handler):
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


def make_engine(config):
    db = config["database"]
    url = URL.create(
        "postgresql+psycopg2",
        username=db["user"], password=db["password"],
        host=db["host"], port=db.getint("port"),
        database=db["dbname"]
    )
    return create_engine(url, pool_pre_ping=True)


def initialize_schema(engine, config):
    sql_path = ROOT / config["paths"]["sql_init_file"]
    statements = [
        part.strip() for part in sql_path.read_text(encoding="utf-8").split(";")
        if part.strip()
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.exec_driver_sql(statement)


def configured_path(config, key):
    return ROOT / config["paths"][key]


def replace_table(conn, table_name, dataframe, logger):
    # table_name is a fixed constant in the calling script, not external input.
    conn.execute(text(f"TRUNCATE TABLE {table_name} RESTART IDENTITY"))
    dataframe.to_sql(table_name, con=conn, if_exists="append", index=False, method="multi")
    logger.info("Persisted %d rows into %s", len(dataframe), table_name)
