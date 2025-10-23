# c.py
import time
import csv
import random
import requests
import pandas as pd
from urllib.parse import urljoin
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    WebDriverException, ElementClickInterceptedException
)
from bs4 import BeautifulSoup

# ================= CONFIG =================
EXCEL_FILE     = "keywords.xlsx"   # ← Your Excel file
LOCATION       = "RG21"
HEADLESS       = False
# =========================================

def init_driver():
    opts = webdriver.ChromeOptions()
    if not HEADLESS:
        opts.add_argument("--start-maximized")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)

    driver = webdriver.Chrome(options=opts)
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": """
            Object.defineProperty(navigator, 'webdriver', {get: () => false});
            window.navigator.chrome = {runtime: {}};
            Object.defineProperty(navigator, 'languages', {get: () => ['en-US']});
            Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3]});
            Object.defineProperty(navigator, 'cookieEnabled', {get: () => true});
        """
    })
    return driver

def wait_for_human_captcha(driver):
    print("\n" + "="*70)
    print("   CAPTCHA REQUIRED")
    print("   Solve it in the browser → press ENTER here")
    print("="*70 + "\n")
    input("   >>> Press ENTER after solving <<< ")
    driver.switch_to.default_content()
    time.sleep(3)

def perform_search(driver, keyword):
    driver.get("https://www.yell.com/")
    wait = WebDriverWait(driver, 20)

    kw = wait.until(EC.element_to_be_clickable((By.ID, "search_keyword")))
    kw.clear(); kw.send_keys(keyword)

    loc = driver.find_element(By.ID, "search_location")
    loc.clear(); loc.send_keys(LOCATION); loc.send_keys(Keys.RETURN)

    print(f"[INFO] Searching '{keyword}' in '{LOCATION}'...")

    try:
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "article.businessCapsule")))
        print("[OK] Results loaded.")
    except TimeoutException:
        wait_for_human_captcha(driver)

def click_next_page(driver):
    try:
        next_btn = driver.find_element(By.CSS_SELECTOR, "a[rel='next'], a.pagination--next, a[data-qa='pagination-next']")
        if next_btn.is_enabled():
            driver.execute_script("arguments[0].scrollIntoView(true);", next_btn)
            time.sleep(1)
            next_btn.click()
            time.sleep(3)
            print("[INFO] Next page...")
            return True
    except:
        pass
    return False

def get_detail_page_data(url, session):
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "text/html",
            "Referer": "https://www.yell.com/"
        }
        resp = session.get(url, headers=headers, timeout=10)
        if resp.status_code != 200:
            return None, None

        soup = BeautifulSoup(resp.text, "html.parser")
        email = None
        mail = soup.find("a", href=lambda h: h and h.startswith("mailto:"))
        if mail:
            email = mail["href"][7:].strip()

        website = None
        web = (
            soup.select_one("a[itemprop='url']") or
            soup.select_one("a.btn-dsCta") or
            soup.select_one("a[data-tracking*='WL']")
        )
        if web and web.get("href"):
            website = web["href"].strip()

        return email, website
    except:
        return None, None

def extract_data_from_page(driver, session, keyword, start_num):
    soup = BeautifulSoup(driver.page_source, "html.parser")
    cards = soup.select("article.businessCapsule")
    results = []
    current_num = start_num

    print(f"[INFO] Found {len(cards)} businesses for '{keyword}' on this page.\n")

    for card in cards:
        current_num += 1
        item = {
            "keyword": keyword,
            "business_name": "N/A",
            "street_address": "N/A",
            "postcode": "N/A",
            "phone_number": "N/A",
            "email_address": "N/A",
            "website_url": "N/A"
        }

        # --- Card data ---
        name = card.select_one("h2.businessCapsule--name")
        if name:
            item["business_name"] = name.get_text(strip=True)

        addr = card.select_one("[itemprop='streetAddress']")
        if addr:
            item["street_address"] = addr.get_text(strip=True)

        pc = card.select_one("[itemprop='postalCode']")
        if pc:
            item["postcode"] = pc.get_text(strip=True)

        phone = card.select_one("[itemprop='telephone']") or card.select_one("span.business--telephoneNumber")
        if phone:
            item["phone_number"] = phone.get_text(strip=True)

        web = card.select_one("a[data-test='localBusiness--website']")
        if web and web.get("href"):
            item["website_url"] = web["href"].strip()

        # --- Detail page ---
        if item["email_address"] == "N/A" or item["website_url"] == "N/A":
            link = card.select_one("a.businessCapsule--title") or card.select_one("h2 a")
            if link and link.get("href"):
                href = link["href"]
                detail_url = urljoin("https://www.yell.com", href)
                email, website = get_detail_page_data(detail_url, session)
                if email:
                    item["email_address"] = email
                if website:
                    item["website_url"] = website
                time.sleep(random.uniform(0.5, 1.0))

        # --- Print with global number ---
        print(f"{current_num}. [{keyword}] {item['business_name']}")
        print(f"   Addr: {item['street_address']}")
        print(f"   Post: {item['postcode']}")
        print(f"   Phone: {item['phone_number']}")
        print(f"   Email: {item['email_address']}")
        print(f"   Web: {item['website_url']}")
        print("-" * 60)

        results.append(item)

    return results, current_num

# ================= MAIN =================
def main():
    driver = None
    all_data = []
    session = requests.Session()
    global_counter = 0

    # === READ KEYWORDS FROM EXCEL ===
    try:
        df = pd.read_excel(EXCEL_FILE)
        keywords = df["keyword"].dropna().astype(str).tolist()
        print(f"[INFO] Loaded {len(keywords)} keywords from {EXCEL_FILE}")
    except Exception as e:
        print(f"[ERROR] Could not read Excel file: {e}")
        return

    try:
        driver = init_driver()

        for idx, keyword in enumerate(keywords, 1):
            print(f"\n{'='*30} KEYWORD {idx}/{len(keywords)}: '{keyword}' {'='*30}")
            perform_search(driver, keyword)

            page_num = 1
            while True:
                print(f"\n--- PAGE {page_num} for '{keyword}' ---")
                page_data, global_counter = extract_data_from_page(driver, session, keyword, global_counter)
                all_data.extend(page_data)

                if not click_next_page(driver):
                    print(f"[INFO] No more pages for '{keyword}'.")
                    break
                page_num += 1

            time.sleep(2)  # Be gentle between keywords

        # === SAVE TO CSV ===
        csv_file = "yell_data.csv"
        keys = ["keyword", "business_name", "street_address", "postcode", "phone_number", "email_address", "website_url"]
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(all_data)

        print(f"\n[SUCCESS] Total {len(all_data)} records saved to {csv_file}")
        print(f"           Last number: {global_counter}")

    except Exception as e:
        print(f"\n[ERROR] {e}")
    finally:
        if driver:
            driver.quit()

if __name__ == "__main__":
    main()