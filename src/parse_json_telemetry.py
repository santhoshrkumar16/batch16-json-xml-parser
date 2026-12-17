# ======================================================================
# Script Name : parse_json_telemetry.py
# Project     : Batch 16 - Python Task 4
# Objective   : Parse nested cold-chain JSON, validate temperatures,
#               and load flattened sensor readings into PostgreSQL.
# Created By  : Santhosh Kumar
# Created Date: 17-12-2026
#
# Comments:
# Reads shipment metadata and sensor arrays, classifies each temperature
# against the configured cold-chain range, and transactionally reloads
# the JSON staging table.
#
# PSEUDOCODE:
# Step 1: Import libraries and shared project functions.
# Step 2: Read database, file-path, and temperature configuration.
# Step 3: Configure console and file logging.
# Step 4: Connect to PostgreSQL and initialize staging tables.
# Step 5: Read and safely parse the incoming JSON file.
# Step 6: Extract shipment metadata and nested readings.
# Step 7: Flatten each sensor reading into a relational record.
# Step 8: Classify readings as SAFE or EXCURSION_BREACH.
# Step 9: Replace staging records inside one transaction.
# Step 10: Log row counts, excursion counts, and completion.
# ======================================================================

import json
import logging
from datetime import datetime

import pandas as pd

from common import (
    load_config, setup_logger, make_engine, initialize_schema,
    configured_path, replace_table
)


def main():
    started = datetime.now()
    config = load_config()
    logger = setup_logger(config)
    engine = None
    logger.info("parse_json_telemetry.py started at %s", started.strftime("%d/%m/%Y %H:%M:%S"))

    try:
        logger.info("step_1: Reading configuration file started")
        minimum = config.getfloat("compliance", "min_safe_temp_c")
        maximum = config.getfloat("compliance", "max_safe_temp_c")
        input_path = configured_path(config, "json_input_file")
        logger.info("step_1 completed successfully")

        logger.info("step_2: Connecting to PostgreSQL and initializing schema started")
        engine = make_engine(config)
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        initialize_schema(engine, config)
        logger.info("step_2 completed successfully")

        logger.info("step_3: Reading incoming JSON file started")
        try:
            with input_path.open("r", encoding="utf-8") as source:
                shipments = json.load(source)
        except json.JSONDecodeError:
            logger.exception("Invalid JSON syntax in %s", input_path)
            raise
        if not isinstance(shipments, list):
            raise ValueError("JSON root must be a list of shipment objects.")
        logger.info("step_3 completed successfully")

        logger.info("step_4: Flattening shipment readings started")
        records = []
        for shipment in shipments:
            carrier = shipment.get("carrier") or {}
            route = shipment.get("route") or {}
            for reading in shipment.get("readings") or []:
                temperature = float(reading["temp_celsius"])
                status = (
                    "EXCURSION_BREACH"
                    if temperature < minimum or temperature > maximum
                    else "SAFE"
                )
                records.append({
                    "shipment_id": shipment.get("shipment_id", "UNKNOWN"),
                    "carrier_name": carrier.get("name", "UNKNOWN"),
                    "origin_hub": route.get("origin_hub", "UNKNOWN"),
                    "destination_site": route.get("destination_site", "UNKNOWN"),
                    "sensor_timestamp": reading["timestamp"],
                    "temp_celsius": temperature,
                    "compliance_status": status
                })

        columns = [
            "shipment_id", "carrier_name", "origin_hub", "destination_site",
            "sensor_timestamp", "temp_celsius", "compliance_status"
        ]
        dataframe = pd.DataFrame(records, columns=columns)
        if dataframe.empty:
            raise ValueError("No sensor readings found in the JSON input.")
        logger.info("step_4 completed successfully")
        logger.info("JSON readings flattened: %d", len(dataframe))

        logger.info("step_5: Evaluating cold-chain compliance started")
        safe_count = int((dataframe["compliance_status"] == "SAFE").sum())
        breach_count = int((dataframe["compliance_status"] == "EXCURSION_BREACH").sum())
        logger.info("step_5 completed successfully")
        logger.info("Temperature classification: SAFE=%d, EXCURSION_BREACH=%d",
                    safe_count, breach_count)

        logger.info("step_6: Loading JSON records into PostgreSQL started")
        with engine.begin() as conn:
            replace_table(conn, "stg_json_cold_chain", dataframe, logger)
        logger.info("step_6 completed successfully")
        logger.info("JSON summary: total_rows=%d, safe=%d, excursions=%d",
                    len(dataframe), safe_count, breach_count)
        logger.info("parse_json_telemetry.py completed at %s",
                    datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    except Exception:
        logger.exception("JSON telemetry pipeline failed")
        raise
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
