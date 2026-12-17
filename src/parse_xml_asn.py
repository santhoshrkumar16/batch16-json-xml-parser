# ======================================================================
# Script Name : parse_xml_asn.py
# Project     : Batch 16 - Python Task 4
# Objective   : Parse supplier ASN XML line items, calculate line values,
#               and load flattened shipment records into PostgreSQL.
# Created By  : Santhosh Kumar
# Created Date: 17-12-2026
#
# Comments:
# Extracts ASN header attributes and nested Item elements, calculates
# each line valuation, and transactionally reloads the XML staging table.
#
# PSEUDOCODE:
# Step 1: Import libraries and shared project functions.
# Step 2: Read database and XML input-file configuration.
# Step 3: Configure console and file logging.
# Step 4: Connect to PostgreSQL and initialize staging tables.
# Step 5: Parse the supplier XML document with error handling.
# Step 6: Extract ASN ID, supplier name, and dispatch date.
# Step 7: Find all Item elements and extract their child values.
# Step 8: Convert numeric fields and calculate line-item totals.
# Step 9: Replace staging records inside one transaction.
# Step 10: Log loaded rows, shipment value, and completion.
# ======================================================================

import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from decimal import Decimal

import pandas as pd

from common import (
    load_config, setup_logger, make_engine, initialize_schema,
    configured_path, replace_table
)


def get_required_text(element, tag):
    value = element.findtext(tag, default="").strip()
    if not value:
        raise ValueError(f"Required XML element <{tag}> is missing or empty.")
    return value


def main():
    started = datetime.now()
    config = load_config()
    logger = setup_logger(config)
    engine = None
    logger.info("parse_xml_asn.py started at %s", started.strftime("%d/%m/%Y %H:%M:%S"))

    try:
        logger.info("step_1: Reading configuration file started")
        input_path = configured_path(config, "xml_input_file")
        logger.info("step_1 completed successfully")

        logger.info("step_2: Connecting to PostgreSQL and initializing schema started")
        engine = make_engine(config)
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        initialize_schema(engine, config)
        logger.info("step_2 completed successfully")

        logger.info("step_3: Parsing supplier ASN XML started")
        try:
            root = ET.parse(input_path).getroot()
        except ET.ParseError:
            logger.exception("Malformed XML document: %s", input_path)
            raise
        logger.info("step_3 completed successfully")

        logger.info("step_4: Extracting ASN header information started")
        asn_id = (root.get("asn_id") or "").strip()
        supplier_name = (root.get("supplier") or "").strip()
        header = root.find("ShipmentHeader")
        if not asn_id or not supplier_name or header is None:
            raise ValueError("ASN root attributes or ShipmentHeader are missing.")
        dispatch_date = (header.get("dispatch_date") or "").strip()
        if not dispatch_date:
            raise ValueError("ShipmentHeader dispatch_date is missing.")
        logger.info("step_4 completed successfully")

        logger.info("step_5: Flattening XML items and calculating line totals started")
        records = []
        for item in root.findall("./Items/Item"):
            drug_code = get_required_text(item, "drug_code")
            batch_no = get_required_text(item, "batch_no")
            shipped_vials = int(get_required_text(item, "shipped_vials"))
            unit_cost = Decimal(get_required_text(item, "unit_cost_usd"))
            if shipped_vials <= 0 or unit_cost < 0:
                raise ValueError(f"Invalid quantity or cost for {drug_code}.")
            line_total = (Decimal(shipped_vials) * unit_cost).quantize(Decimal("0.01"))
            records.append({
                "asn_id": asn_id,
                "supplier_name": supplier_name,
                "dispatch_date": dispatch_date,
                "drug_code": drug_code,
                "batch_no": batch_no,
                "shipped_vials": shipped_vials,
                "unit_cost_usd": float(unit_cost),
                "line_total_usd": float(line_total)
            })

        columns = [
            "asn_id", "supplier_name", "dispatch_date", "drug_code",
            "batch_no", "shipped_vials", "unit_cost_usd", "line_total_usd"
        ]
        dataframe = pd.DataFrame(records, columns=columns)
        if dataframe.empty:
            raise ValueError("No Item elements found in supplier ASN XML.")
        shipment_total = sum(Decimal(str(value)) for value in dataframe["line_total_usd"])
        logger.info("step_5 completed successfully")
        logger.info("XML items processed: %d, total ASN value=$%s",
                    len(dataframe), f"{shipment_total:,.2f}")

        logger.info("step_6: Loading XML ASN records into PostgreSQL started")
        with engine.begin() as conn:
            replace_table(conn, "stg_xml_supplier_asn", dataframe, logger)
        logger.info("step_6 completed successfully")
        logger.info("XML summary: total_rows=%d, total_asn_value=$%s",
                    len(dataframe), f"{shipment_total:,.2f}")
        logger.info("parse_xml_asn.py completed at %s",
                    datetime.now().strftime("%d/%m/%Y %H:%M:%S"))
    except Exception:
        logger.exception("XML ASN pipeline failed")
        raise
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
