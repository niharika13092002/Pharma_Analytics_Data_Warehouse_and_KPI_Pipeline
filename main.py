import os
import sys
import time
import psycopg2
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="Pharma Data Warehouse API", description="REST API serving analytical metrics for drug labels")

# Enable CORS for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_PARAMS = {
    'host': os.environ.get('DB_HOST', 'localhost'),
    'port': int(os.environ.get('DB_PORT', 5432)),
    'dbname': os.environ.get('DB_NAME', 'pharma_dw'),
    'user': os.environ.get('DB_USER', 'admin'),
    'password': os.environ.get('DB_PASSWORD', 'Uppula@2002')
}

@app.on_event("startup")
def startup_event():
    # Wait for database to start up and initialize schema/views
    retries = 20
    conn = None
    while retries > 0:
        try:
            print("Connecting to database to verify schema/views...")
            conn = psycopg2.connect(**DB_PARAMS)
            break
        except Exception as e:
            print(f"Database not ready yet... {e}")
            time.sleep(3)
            retries -= 1
            
    if conn:
        try:
            # Let's run table setup first (imported from etl)
            from etl import setup_database
            setup_database(conn)
            
            # Let's run view setup (imported from create_views)
            from create_views import VIEWS
            with conn.cursor() as cur:
                for name, ddl in VIEWS.items():
                    print(f"Creating/verifying view: {name}...")
                    cur.execute(ddl)
                conn.commit()
            print("Database tables and views verified successfully on startup!")
        except Exception as e:
            print(f"Failed to initialize database on startup: {e}")
        finally:
            conn.close()

def get_db_connection():
    try:
        conn = psycopg2.connect(**DB_PARAMS)
        return conn
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database connection error: {str(e)}")

@app.get("/api/kpis")
def get_kpis():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT total_drugs FROM v_total_drugs;")
            total_drugs = cur.fetchone()[0]
            
            cur.execute("SELECT total_manufacturers FROM v_total_manufacturers;")
            total_manufacturers = cur.fetchone()[0]
            
            cur.execute("SELECT COUNT(*) FROM fact_drug_labels;")
            total_labels = cur.fetchone()[0]
            
            return {
                "total_drugs": total_drugs,
                "total_manufacturers": total_manufacturers,
                "total_labels": total_labels
            }
    finally:
        conn.close()

@app.get("/api/manufacturer-ranking")
def get_manufacturer_ranking(limit: int = 10):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT manufacturer_name, drug_count, label_count FROM v_drugs_by_manufacturer LIMIT %s;", (limit,))
            rows = cur.fetchall()
            return [
                {"manufacturer_name": r[0], "drug_count": r[1], "label_count": r[2]}
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/dosage-forms")
def get_dosage_forms(limit: int = 10):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT dosage_form, drug_count FROM v_drugs_by_dosage_form LIMIT %s;", (limit,))
            rows = cur.fetchall()
            return [
                {"dosage_form": r[0], "drug_count": r[1]}
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/routes")
def get_routes():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT route, drug_count FROM v_drugs_by_route;")
            rows = cur.fetchall()
            return [
                {"route": r[0], "drug_count": r[1]}
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/product-types")
def get_product_types():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT product_type, drug_count FROM v_drugs_by_product_type;")
            rows = cur.fetchall()
            return [
                {"product_type": r[0], "drug_count": r[1]}
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/marketing-status")
def get_marketing_status():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT marketing_status, label_count FROM v_marketing_status_count;")
            rows = cur.fetchall()
            return [
                {"marketing_status": r[0], "label_count": r[1]}
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/monthly-trends")
def get_monthly_trends():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT label_month, label_count FROM v_labels_by_month;")
            rows = cur.fetchall()
            return [
                {"label_month": r[0], "label_count": r[1]}
                for r in rows
            ]
    finally:
        conn.close()

@app.get("/api/recent-drugs")
def get_recent_drugs(limit: int = 20):
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT 
                    f.setid,
                    d.drug_name,
                    d.active_ingredient,
                    d.dosage_form,
                    d.route,
                    d.product_type,
                    m.manufacturer_name,
                    f.marketing_status,
                    f.label_date
                FROM fact_drug_labels f
                JOIN dim_drug d ON f.drug_id = d.drug_id
                JOIN dim_manufacturer m ON f.manufacturer_id = m.manufacturer_id
                ORDER BY f.label_date DESC, f.scraped_at DESC
                LIMIT %s;
            """, (limit,))
            rows = cur.fetchall()
            return [
                {
                    "setid": str(r[0]),
                    "drug_name": r[1],
                    "active_ingredient": r[2],
                    "dosage_form": r[3],
                    "route": r[4],
                    "product_type": r[5],
                    "manufacturer": r[6],
                    "marketing_status": r[7],
                    "label_date": str(r[8])
                }
                for r in rows
            ]
    finally:
        conn.close()

@app.post("/api/run-scraper")
def run_scraper():
    import subprocess
    try:
        result = subprocess.run(
            [sys.executable, "scraper.py"],
            capture_output=True,
            text=True,
            timeout=180
        )
        success = (result.returncode == 0)
        return {
            "success": success,
            "status": "Completed" if success else "Failed",
            "output": result.stdout + "\n" + result.stderr
        }
    except Exception as e:
        return {
            "success": False,
            "status": "Exception occurred",
            "output": str(e)
        }

@app.post("/api/run-etl")
def run_etl():
    import subprocess
    try:
        result = subprocess.run(
            [sys.executable, "etl.py"],
            capture_output=True,
            text=True,
            timeout=180
        )
        success = (result.returncode == 0)
        return {
            "success": success,
            "status": "Completed" if success else "Failed",
            "output": result.stdout + "\n" + result.stderr
        }
    except Exception as e:
        return {
            "success": False,
            "status": "Exception occurred",
            "output": str(e)
        }

# Create static directory if not exists
os.makedirs("static", exist_ok=True)

# Mount static files at the root
app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == '__main__':
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

