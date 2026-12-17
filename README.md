# Batch 16 - Python Task 4: Parsing JSON & XML Feeds

**Submitted by:** Santhosh Kumar

## Purpose
Parse nested cold-chain JSON telemetry and supplier ASN XML, flatten the records,
validate temperatures, calculate line-item valuations, and load both datasets
into PostgreSQL staging tables.

## Setup in Windows / VS Code
1. In pgAdmin 4, create database `pharma_ops_db`.
2. Edit `config/settings.ini` with your PostgreSQL username and password.
3. In the VS Code terminal, from this project root:
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
4. Run the JSON parser:
   ```powershell
   python src/parse_json_telemetry.py
   ```
5. Run the XML parser:
   ```powershell
   python src/parse_xml_asn.py
   ```

## Expected results
- `stg_json_cold_chain`: 4 rows; 2 SAFE and 2 EXCURSION_BREACH.
- `stg_xml_supplier_asn`: 3 rows.
- Total ASN value: USD 162,600.00.

The parsers initialize the schema and transactionally truncate/reload their
respective staging tables, making repeated runs idempotent.

## Security
`config/settings.ini` and runtime log files are ignored by Git. Commit only
`config/settings.example.ini`, which contains placeholder credentials.


## Logging format
The scripts automatically create `logs/json_xml_parser.log` and append their
execution messages in the required format: a script start line with a
`DD/MM/YYYY HH:MM:SS` timestamp, numbered step messages, and a script
completion line with a timestamp. No timestamp or log-level prefix is added
to individual step lines. The same log file is shared by both scripts.
