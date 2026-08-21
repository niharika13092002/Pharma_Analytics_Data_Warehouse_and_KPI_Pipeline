import os
import re
import json
import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime

# Set up headers to mimic a browser request
HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

def clean_text(text):
    if not text:
        return ""
    # Replace non-breaking spaces and clean whitespace
    text = text.replace('\xa0', ' ').replace('\r', '').replace('\n', ' ')
    return re.sub(r'\s+', ' ', text).strip()

def extract_duns_and_name(labeler_text):
    # Matches name and optional DUNS number in format: "Name (123456789)"
    labeler_text = clean_text(labeler_text.replace("Labeler -", ""))
    match = re.search(r'^(.*?)\s*\((\d+)\)\s*$', labeler_text)
    if match:
        name = match.group(1).strip()
        duns = match.group(2).strip()
        return name, duns
    return labeler_text, None

def parse_active_ingredient(cell_text):
    # Splits name and UNII code, e.g., "METFORMIN HYDROCHLORIDE (UNII: 786Z46389E)" -> "METFORMIN HYDROCHLORIDE"
    cell_text = clean_text(cell_text)
    if not cell_text:
        return ""
    # Take text before first parenthesis
    parts = cell_text.split('(')
    return parts[0].strip()

def scrape_drug_details(setid, default_date):
    url = f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={setid}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        if response.status_code != 200:
            print(f"[{setid}] Failed to fetch page. Status code: {response.status_code}")
            return []
    except Exception as e:
        print(f"[{setid}] Request error: {str(e)}")
        return []

    soup = BeautifulSoup(response.text, 'html.parser')
    
    # 1. Scrape Marketing Status
    marketing_status = ""
    status_span = soup.find(id='marketing-status')
    if status_span:
        marketing_status = clean_text(status_span.get_text())
    else:
        # Fallback search in list item
        for li in soup.find_all('li'):
            if li.strong and 'marketing status' in li.strong.get_text().lower():
                marketing_status = clean_text(li.get_text().replace(li.strong.get_text(), ""))
                break

    # 2. Scrape Published / Label Date
    label_date = default_date
    modal_table = soup.find('table', class_='modal')
    if modal_table:
        rows = modal_table.find_all('tr')
        if len(rows) > 1:
            cells = rows[1].find_all('td')
            if cells:
                label_date = clean_text(cells[0].get_text())

    # 3. Scrape Manufacturer (Labeler)
    manufacturer = ""
    duns_code = ""
    for table in soup.find_all('table', class_='formTableMorePetite'):
        heading = table.find('span', class_='formHeadingTitle')
        if heading and 'labeler' in heading.get_text().lower():
            parent_td = heading.parent
            if parent_td:
                manufacturer, duns_code = extract_duns_and_name(parent_td.get_text())
                break

    # 4. Scrape Products (Multiple contentTablePetite representing products)
    products = []
    product_tables = soup.find_all('table', class_='contentTablePetite')
    
    for idx, p_table in enumerate(product_tables):
        # Find Title
        title_td = p_table.find('td', class_='contentTableTitle')
        if not title_td:
            continue
        
        drug_name = ""
        strong_tag = title_td.find('strong')
        if strong_tag:
            drug_name = clean_text(strong_tag.get_text())
        else:
            drug_name = clean_text(title_td.get_text())
            
        full_product_name = ""
        span_reg = title_td.find('span', class_='contentTableReg')
        if span_reg:
            full_product_name = clean_text(span_reg.get_text())
        else:
            full_product_name = drug_name

        # Extract fields from nested elements
        product_type = ""
        route = ""
        active_ingredient = ""
        
        # Search for formLabels
        for label_td in p_table.find_all('td', class_='formLabel'):
            label_text = clean_text(label_td.get_text()).lower()
            sibling = label_td.find_next_sibling()
            if sibling:
                val = clean_text(sibling.get_text())
                if 'product type' in label_text:
                    product_type = val
                elif 'route' in label_text:
                    route = val

        # Extract Active Ingredient
        # Find inside this product table the subtable or section containing Active Ingredient
        active_ing_header = p_table.find(text=lambda text: text and 'active ingredient' in text.lower())
        if active_ing_header:
            # Climb up to the active ingredient table
            ai_table = active_ing_header.find_parent('table')
            if ai_table:
                # The data row is usually the one with formItem cells
                rows = ai_table.find_all('tr')
                # Index 2 is usually the first data row (after the subheader containing Ingredient Name)
                if len(rows) > 2:
                    cells = rows[2].find_all('td', class_='formItem')
                    if cells:
                        active_ingredient = parse_active_ingredient(cells[0].get_text())

        # Fallback active ingredient if not found in table
        if not active_ingredient:
            active_ingredient = drug_name

        # Derive Dosage Form: strip generic name / active ingredient from full product name
        dosage_form = full_product_name
        # Clean both to compare
        norm_ai = active_ingredient.lower()
        norm_dn = drug_name.lower()
        norm_fpn = full_product_name.lower()
        
        for prefix in [norm_ai, norm_dn]:
            if prefix and norm_fpn.startswith(prefix):
                derived = full_product_name[len(prefix):].strip()
                # Clean leading commas, semicolons, spaces, dashes
                derived = re.sub(r'^[,\-\s;]+', '', derived)
                if derived:
                    dosage_form = derived
                    break

        products.append({
            'drug_name': drug_name,
            'active_ingredient': active_ingredient,
            'dosage_form': dosage_form,
            'route': route,
            'product_type': product_type,
            'manufacturer': manufacturer,
            'duns_code': duns_code,
            'marketing_status': marketing_status,
            'label_date': label_date,
            'setid': setid,
            'scraped_at': datetime.now().isoformat()
        })
        
    return products

def main():
    print("Starting DailyMed API listing fetch...")
    # Fetch 100 labels to get a rich dataset
    api_url = "https://dailymed.nlm.nih.gov/dailymed/services/v2/spls.json?pagesize=100"
    try:
        response = requests.get(api_url, headers=HEADERS, timeout=20)
        if response.status_code != 200:
            print(f"API List request failed with status: {response.status_code}")
            return
        data = response.json()
    except Exception as e:
        print(f"Error fetching API list: {str(e)}")
        return

    items = data.get('data', [])
    print(f"Found {len(items)} labels in API response. Starting HTML scrape...")

    all_scraped_data = []
    
    for i, item in enumerate(items):
        setid = item.get('setid')
        pub_date = item.get('published_date', '')
        print(f"[{i+1}/{len(items)}] Scraping details for setid: {setid}")
        
        products = scrape_drug_details(setid, pub_date)
        if products:
            print(f"  -> Extracted {len(products)} products.")
            all_scraped_data.extend(products)
        else:
            print("  -> No products extracted (or fetch error).")
        
        # Polite throttling
        time.sleep(0.1)

    # Make raw directory if not exists
    os.makedirs('raw', exist_ok=True)
    
    # Save raw JSON
    today_str = datetime.now().strftime("%Y%m%d")
    output_filename = f"raw/drugs_{today_str}.json"
    with open(output_filename, 'w', encoding='utf-8') as f:
        json.dump(all_scraped_data, f, indent=4)
        
    print(f"\nScraping complete. Saved {len(all_scraped_data)} product entries to {output_filename}")

if __name__ == '__main__':
    main()
