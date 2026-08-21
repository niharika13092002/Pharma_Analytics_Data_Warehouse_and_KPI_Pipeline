import os
import psycopg2

DB_PARAMS = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'port': int(os.environ.get('DB_PORT', 5432)),
    'dbname': os.environ.get('DB_NAME', 'pharma_dw'),
    'user': os.environ.get('DB_USER', 'admin'),
    'password': os.environ.get('DB_PASSWORD', 'Uppula@2002')
}

VIEWS = {
    'v_total_drugs': """
        CREATE OR REPLACE VIEW v_total_drugs AS
        SELECT COUNT(*) AS total_drugs FROM dim_drug;
    """,
    
    'v_total_manufacturers': """
        CREATE OR REPLACE VIEW v_total_manufacturers AS
        SELECT COUNT(*) AS total_manufacturers FROM dim_manufacturer;
    """,
    
    'v_drugs_by_manufacturer': """
        CREATE OR REPLACE VIEW v_drugs_by_manufacturer AS
        SELECT 
            m.manufacturer_name,
            COUNT(DISTINCT f.drug_id) AS drug_count,
            COUNT(f.label_id) AS label_count
        FROM dim_manufacturer m
        JOIN fact_drug_labels f ON m.manufacturer_id = f.manufacturer_id
        GROUP BY m.manufacturer_name
        ORDER BY drug_count DESC;
    """,
    
    'v_drugs_by_dosage_form': """
        CREATE OR REPLACE VIEW v_drugs_by_dosage_form AS
        SELECT 
            COALESCE(dosage_form, 'Unknown') AS dosage_form,
            COUNT(*) AS drug_count
        FROM dim_drug
        GROUP BY dosage_form
        ORDER BY drug_count DESC;
    """,
    
    'v_drugs_by_route': """
        CREATE OR REPLACE VIEW v_drugs_by_route AS
        SELECT 
            COALESCE(route, 'Unknown') AS route,
            COUNT(*) AS drug_count
        FROM dim_drug
        GROUP BY route
        ORDER BY drug_count DESC;
    """,
    
    'v_drugs_by_product_type': """
        CREATE OR REPLACE VIEW v_drugs_by_product_type AS
        SELECT 
            COALESCE(product_type, 'Unknown') AS product_type,
            COUNT(*) AS drug_count
        FROM dim_drug
        GROUP BY product_type
        ORDER BY drug_count DESC;
    """,
    
    'v_marketing_status_count': """
        CREATE OR REPLACE VIEW v_marketing_status_count AS
        SELECT 
            COALESCE(marketing_status, 'Unknown') AS marketing_status,
            COUNT(*) AS label_count
        FROM fact_drug_labels
        GROUP BY marketing_status
        ORDER BY label_count DESC;
    """,
    
    'v_labels_by_month': """
        CREATE OR REPLACE VIEW v_labels_by_month AS
        SELECT 
            TO_CHAR(label_date, 'YYYY-MM') AS label_month,
            COUNT(*) AS label_count
        FROM fact_drug_labels
        GROUP BY label_month
        ORDER BY label_month ASC;
    """
}

def main():
    print("Connecting to PostgreSQL to establish KPI Views...")
    try:
        conn = psycopg2.connect(**DB_PARAMS)
        with conn.cursor() as cur:
            for name, ddl in VIEWS.items():
                print(f"Creating view: {name}...")
                cur.execute(ddl)
            conn.commit()
        print("All KPI Views successfully created!")
    except Exception as e:
        print(f"Error creating views: {str(e)}")
    finally:
        conn.close()

if __name__ == '__main__':
    main()
