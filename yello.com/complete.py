# c.py
import time
import json
import random
import csv
import requests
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
KEYWORDS       = "business"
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
    print("\n" + "="*60)
    print("   ONE-TIME CAPTCHA")
    print("   Solve it → press ENTER")
    print("="*60 + "\n")
    input("   >>> Press ENTER after solving <<< ")
    driver.switch_to.default_content()
    time.sleep(3)

def perform_search(driver):
    driver.get("https://www.yell.com/")
    wait = WebDriverWait(driver, 20)

    kw = wait.until(EC.element_to_be_clickable((By.ID, "search_keyword")))
    kw.clear(); kw.send_keys(KEYWORDS)

    loc = driver.find_element(By.ID, "search_location")
    loc.clear(); loc.send_keys(LOCATION); loc.send_keys(Keys.RETURN)

    print(f"[INFO] Searching '{KEYWORDS}' in '{LOCATION}'...")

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
    """Fetch detail page using requests (JS not needed for email/website)."""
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

        # Email
        email = None
        mail = soup.find("a", href=lambda h: h and h.startswith("mailto:"))
        if mail:
            email = mail["href"][7:].strip()

        # Website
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

def extract_data_from_page(driver, session):
    soup = BeautifulSoup(driver.page_source, "html.parser")
    cards = soup.select("article.businessCapsule")
    results = []

    print(f"[INFO] Found {len(cards)} businesses.\n")

    for idx, card in enumerate(cards, 1):
        item = {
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

        # --- Detail page via requests (no JS, no CAPTCHA) ---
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

        # --- Print ---
        print(f"{idx}. {item['business_name']}")
        print(f"   Addr: {item['street_address']}")
        print(f"   Post: {item['postcode']}")
        print(f"   Phone: {item['phone_number']}")
        print(f"   Email: {item['email_address']}")
        print(f"   Web: {item['website_url']}")
        print("-" * 50)

        results.append(item)

    return results

# ================= MAIN =================
def main():
    driver = None
    all_data = []
    session = requests.Session()

    try:
        driver = init_driver()
        perform_search(driver)

        page_num = 1
        while True:
            print(f"\n{'='*20} PAGE {page_num} {'='*20}")
            page_data = extract_data_from_page(driver, session)
            all_data.extend(page_data)

            if not click_next_page(driver):
                print("[INFO] No more pages.")
                break
            page_num += 1

        # === SAVE CSV ===
        csv_file = "yell_data.csv"
        keys = ["business_name", "street_address", "postcode", "phone_number", "email_address", "website_url"]
        with open(csv_file, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(all_data)

        print(f"\n[SUCCESS] {len(all_data)} records → {csv_file}")

    except Exception as e:
        print(f"\n[ERROR] {e}")
    finally:
        if driver:
            driver.quit()

if __name__ == "__main__":
    main()