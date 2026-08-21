import os
import json
import logging
import psycopg2
from uuid import UUID
from datetime import datetime

# Setup error logging
os.makedirs('logs', exist_ok=True)
logging.basicConfig(
    filename='logs/etl_errors.log',
    level=logging.ERROR,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# DB connection parameters
DB_PARAMS = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'port': int(os.environ.get('DB_PORT', 5432)),
    'dbname': os.environ.get('DB_NAME', 'pharma_dw'),
    'user': os.environ.get('DB_USER', 'admin'),
    'password': os.environ.get('DB_PASSWORD', 'Uppula@2002')
}

def parse_date(date_str):
    if not date_str:
        raise ValueError("Empty date string")
    
    # Try different date formats
    for fmt in ('%b %d, %Y', '%m/%d/%Y', '%Y-%m-%d'):
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unable to parse date string: {date_str}")

def validate_record(record):
    errors = []
    
    # Check setid
    setid = record.get('setid')
    if not setid:
        errors.append("Missing setid")
    else:
        try:
            UUID(setid)
        except ValueError:
            errors.append(f"Invalid UUID setid: {setid}")
            
    # Check drug_name
    if not record.get('drug_name') or not record.get('drug_name').strip():
        errors.append("Missing drug_name")
        
    # Check manufacturer
    if not record.get('manufacturer') or not record.get('manufacturer').strip():
        errors.append("Missing manufacturer")
        
    # Check active_ingredient
    if not record.get('active_ingredient') or not record.get('active_ingredient').strip():
        errors.append("Missing active_ingredient")
        
    # Check label_date
    label_date_str = record.get('label_date')
    parsed_date = None
    if not label_date_str:
        errors.append("Missing label_date")
    else:
        try:
            parsed_date = parse_date(label_date_str)
        except ValueError as e:
            errors.append(f"Invalid label_date format: {str(e)}")
            
    return errors, parsed_date

def setup_database(conn):
    with conn.cursor() as cur:
        # Create dim_manufacturer
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dim_manufacturer (
                manufacturer_id SERIAL PRIMARY KEY,
                manufacturer_name VARCHAR(255) NOT NULL UNIQUE
            );
        """)
        
        # Create dim_drug
        cur.execute("""
            CREATE TABLE IF NOT EXISTS dim_drug (
                drug_id SERIAL PRIMARY KEY,
                drug_name VARCHAR(255) NOT NULL,
                active_ingredient VARCHAR(512) NOT NULL,
                dosage_form VARCHAR(255),
                route VARCHAR(255),
                product_type VARCHAR(255),
                CONSTRAINT unique_drug_definition UNIQUE (drug_name, active_ingredient, dosage_form, route, product_type)
            );
        """)
        
        # Create fact_drug_labels
        cur.execute("""
            CREATE TABLE IF NOT EXISTS fact_drug_labels (
                label_id SERIAL PRIMARY KEY,
                setid UUID NOT NULL,
                drug_id INTEGER REFERENCES dim_drug(drug_id),
                manufacturer_id INTEGER REFERENCES dim_manufacturer(manufacturer_id),
                marketing_status VARCHAR(255),
                label_date DATE NOT NULL,
                scraped_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT unique_label_fact UNIQUE (setid, drug_id, manufacturer_id, label_date)
            );
        """)
        
        conn.commit()
    print("Database schema successfully verified/created.")

def load_record(conn, record, parsed_date):
    with conn.cursor() as cur:
        # 1. Load Manufacturer
        manufacturer_name = record['manufacturer'].strip()
        cur.execute("""
            INSERT INTO dim_manufacturer (manufacturer_name)
            VALUES (%s)
            ON CONFLICT (manufacturer_name) 
            DO UPDATE SET manufacturer_name = EXCLUDED.manufacturer_name
            RETURNING manufacturer_id;
        """, (manufacturer_name,))
        manufacturer_id = cur.fetchone()[0]

        # 2. Load Drug
        drug_name = record['drug_name'].strip()
        active_ingredient = record['active_ingredient'].strip()
        dosage_form = record.get('dosage_form', '').strip() or None
        route = record.get('route', '').strip() or None
        product_type = record.get('product_type', '').strip() or None

        cur.execute("""
            INSERT INTO dim_drug (drug_name, active_ingredient, dosage_form, route, product_type)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (drug_name, active_ingredient, dosage_form, route, product_type)
            DO UPDATE SET drug_name = EXCLUDED.drug_name
            RETURNING drug_id;
        """, (drug_name, active_ingredient, dosage_form, route, product_type))
        drug_id = cur.fetchone()[0]

        # 3. Load Label Fact
        setid = record['setid']
        marketing_status = record.get('marketing_status', '').strip() or None
        scraped_at_str = record.get('scraped_at')
        scraped_at = datetime.fromisoformat(scraped_at_str) if scraped_at_str else datetime.now()

        cur.execute("""
            INSERT INTO fact_drug_labels (setid, drug_id, manufacturer_id, marketing_status, label_date, scraped_at)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT (setid, drug_id, manufacturer_id, label_date)
            DO NOTHING;
        """, (setid, drug_id, manufacturer_id, marketing_status, parsed_date, scraped_at))

def find_latest_raw_file():
    if not os.path.exists('raw'):
        return None
    files = [f for f in os.listdir('raw') if f.startswith('drugs_') and f.endswith('.json')]
    if not files:
        return None
    # Sort files by name which has YYYYMMDD format
    files.sort(reverse=True)
    return os.path.join('raw', files[0])

def main():
    raw_file = find_latest_raw_file()
    if not raw_file:
        print("No raw scraped drug JSON files found under raw/ directory.")
        return
        
    print(f"Reading raw data from {raw_file}...")
    with open(raw_file, 'r', encoding='utf-8') as f:
        try:
            records = json.load(f)
        except Exception as e:
            print(f"Failed to parse JSON file {raw_file}: {str(e)}")
            return
            
    print(f"Loaded {len(records)} records. Connecting to PostgreSQL...")
    try:
        conn = psycopg2.connect(**DB_PARAMS)
    except Exception as e:
        print(f"Failed to connect to PostgreSQL: {str(e)}")
        return

    try:
        # Setup tables
        setup_database(conn)
        
        # ETL execution
        total_read = len(records)
        valid_count = 0
        rejected_count = 0
        
        for idx, rec in enumerate(records):
            errors, parsed_date = validate_record(rec)
            
            if errors:
                rejected_count += 1
                error_msg = f"Record validation failed for SetID {rec.get('setid', 'UNKNOWN')}: {', '.join(errors)}"
                logging.error(error_msg)
                # Print first few validation errors for immediate visibility
                if rejected_count <= 5:
                    print(f"  [Validation Error] {error_msg}")
                elif rejected_count == 6:
                    print("  [Validation Error] Further validation errors will be logged only...")
                continue
                
            try:
                load_record(conn, rec, parsed_date)
                valid_count += 1
            except Exception as e:
                rejected_count += 1
                conn.rollback()
                error_msg = f"Database load failed for SetID {rec.get('setid')}: {str(e)}"
                logging.error(error_msg)
                print(f"  [Database Load Error] {error_msg}")
                continue
                
            # Commit in batches of 50
            if idx % 50 == 0:
                conn.commit()
                
        # Final commit
        conn.commit()
        
        print("\n=== ETL Pipeline execution summary ===")
        print(f"Total read:        {total_read}")
        print(f"Successfully loaded: {valid_count}")
        print(f"Rejected / Errors:   {rejected_count}")
        print(f"Error logs written to logs/etl_errors.log")
        
    finally:
        conn.close()

if __name__ == '__main__':
    main()
