# c.py
import time
import json
import random
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    WebDriverException, ElementNotInteractableException
)
from bs4 import BeautifulSoup

# ================= CONFIG =================
KEYWORDS       = "business"
LOCATION       = "RG21"
MAX_BUSINESSES = 10
HEADLESS       = False          # MUST stay False for manual CAPTCHA
# =========================================

def init_driver():
    """Chrome with anti-bot bypass + stable settings."""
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
        """
    })
    return driver

def wait_for_human_captcha(driver):
    """Only ONE manual CAPTCHA – after the search."""
    print("\n" + "="*60)
    print("   ONE-TIME CAPTCHA")
    print("   Solve the challenge in the browser (click Verify, etc.)")
    print("   When the page reloads → press ENTER here")
    print("="*60 + "\n")
    input("   >>> Press ENTER after CAPTCHA is solved <<< ")
    driver.switch_to.default_content()
    time.sleep(3)
    print("[OK] Continuing without further CAPTCHAs.\n")

def perform_search(driver):
    driver.get("https://www.yell.com/")
    wait = WebDriverWait(driver, 20)

    kw = wait.until(EC.element_to_be_clickable((By.ID, "search_keyword")))
    kw.clear(); kw.send_keys(KEYWORDS)

    loc = driver.find_element(By.ID, "search_location")
    loc.clear(); loc.send_keys(LOCATION); loc.send_keys(Keys.RETURN)

    print(f"[INFO] Searching '{KEYWORDS}' in '{LOCATION}'...")

    # Wait for results OR CAPTCHA
    try:
        wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "article.businessCapsule")))
        print("[OK] Results loaded.")
    except TimeoutException:
        wait_for_human_captcha(driver)

def safe_get(driver, url, retries=3):
    """Robust driver.get() with retry."""
    for attempt in range(retries):
        try:
            driver.get(url)
            time.sleep(2)
            return True
        except WebDriverException as e:
            if "net::ERR" in str(e) and attempt < retries-1:
                print(f"[WARN] Network error, retry {attempt+1}/{retries}...")
                time.sleep(5)
            else:
                print(f"[ERROR] Failed to load {url}: {e}")
                return False
    return False

def extract_data(driver):
    soup = BeautifulSoup(driver.page_source, "html.parser")
    cards = soup.select("article.businessCapsule")[:MAX_BUSINESSES]
    results = []

    print(f"[INFO] Found {len(cards)} listings. Extracting...\n")

    for idx, card in enumerate(cards, 1):
        item = {
            "business_name": "N/A",
            "street_address": "N/A",
            "postcode": "N/A",
            "phone_number": "N/A",
            "email_address": "N/A",
            "website_url": "N/A"
        }

        # --- From listing card ---
        name = card.select_one("h2.businessCapsule--name")
        if name:
            item["business_name"] = name.get_text(strip=True)

        # Street address
        addr = card.select_one("[itemprop='streetAddress']")
        if addr:
            item["street_address"] = addr.get_text(strip=True)

        # Postal code
        pc = card.select_one("[itemprop='postalCode']")
        if pc:
            item["postcode"] = pc.get_text(strip=True)

        # Phone number
        phone = card.select_one("[itemprop='telephone']")
        if phone:
            item["phone_number"] = phone.get_text(strip=True)

        # --- Detail page (NO CAPTCHA) ---
        # Extract detail page link
        link = (
            card.select_one("a.businessCapsule--title")  # ✅ Correct structure
            or card.select_one("h2 a")                   # fallback if structure changes
        )

        # Extract business link
        link = (
            card.select_one("a.businessCapsule--title")
            or card.select_one("h2 a")
        )

        if link and link.get("href"):
            href = link["href"].strip()
            detail_url = "https://www.yell.com" + href if not href.startswith("http") else href

            # --- Try to get website directly from listing card first ---
            web = card.select_one("a[data-test='localBusiness--website']")
            if web and web.get("href"):
                item["website_url"] = web["href"].strip()
            else:
                # --- Only visit detail page if no website found on card ---
                driver.execute_cdp_cmd("Emulation.setScriptExecutionDisabled", {"value": True})

                if safe_get(driver, detail_url):
                    detail_soup = BeautifulSoup(driver.page_source, "html.parser")

                    # ---- EMAIL ----
                    mail = detail_soup.find("a", href=lambda h: h and h.startswith("mailto:"))
                    if mail:
                        item["email_address"] = mail["href"][7:].strip()

                    # ---- WEBSITE ----
                    web = (
                        detail_soup.select_one("a[itemprop='url']")  # ✅ primary selector
                        or detail_soup.select_one("a.businessCard--callToAction")
                        or detail_soup.select_one("a.btn-dsCta")
                        or detail_soup.select_one("a[data-tracking*='WL']")  # fallback by data attribute
                    )
                    if web and web.get("href"):
                        item["website_url"] = web["href"].strip()

                driver.execute_cdp_cmd("Emulation.setScriptExecutionDisabled", {"value": False})
                driver.back()
                time.sleep(1)



        # --- Print ---
        print(f"{idx}. {item['business_name']}")
        print(f"   Addr: {item['street_address']}")
        print(f"   Post: {item['postcode']}")
        print(f"   Phone: {item['phone_number']}")
        print(f"   Email: {item['email_address']}")
        print(f"   Web: {item['website_url']}")
        print("-" * 50)

        results.append(item)
        time.sleep(random.uniform(1, 2))  # gentle delay

    return results

# ================= MAIN =================
def main():
    driver = None
    try:
        driver = init_driver()
        perform_search(driver)
        data = extract_data(driver)

        with open("yell_data.json", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        print(f"\n[SUCCESS] Saved {len(data)} records → yell_data.json")

    except Exception as e:
        print(f"\n[ERROR] {e}")
    finally:
        if driver:
            print("\n[INFO] Closing browser...")
            driver.quit()

if __name__ == "__main__":
    main()