import asyncio
import time
import re
import logging
import sqlite3
import os
import phonenumbers
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager

# ==========================================
# CONFIGURATION (Yahan apna Token dalo)
# ==========================================
BOT_TOKEN = "9218085984:AAHVuu-n1CAXy2G8aIMb2tIbxbJZ5CMXgJo"
SITE_URL = "https://d3hsq7.com/?tpl=c&step=phone&pid=plan1&ev=CompleteRegistration"

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

def init_db():
    conn = sqlite3.connect('bot_users.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, username TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, phone TEXT, code TEXT, date TEXT)''')
    conn.commit()
    conn.close()

def save_user(user_id, username):
    conn = sqlite3.connect('bot_users.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, username))
    conn.commit()
    conn.close()

def save_history(user_id, phone, code):
    conn = sqlite3.connect('bot_users.db')
    c = conn.cursor()
    c.execute("INSERT INTO history (user_id, phone, code, date) VALUES (?, ?, ?, datetime('now'))", (user_id, phone, code))
    conn.commit()
    conn.close()

# ==========================================
# BROWSER AUTOMATION (WITH EXACT ERROR RETURN)
# ==========================================
def get_pairing_code_from_browser(phone_number: str):
    chrome_options = Options()
    chrome_options.add_argument("--headless=new") 
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    # Server par binary path set karna (jo humne step 1 me install kiya)
    chrome_options.binary_location = "/usr/bin/chromium" if os.path.exists("/usr/bin/chromium") else "/usr/bin/google-chrome"

    driver = None
    screenshot_path = f"error_{int(time.time())}.png"
    
    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        driver.get(SITE_URL)
        wait = WebDriverWait(driver, 15)
        
        # Input field dhoondo
        try:
            input_field = wait.until(EC.presence_of_element_located((By.XPATH, "//input[@type='tel' or @type='text' or contains(@placeholder, 'phone') or contains(@placeholder, 'number')]")))
        except:
            return None, "Input field nahi mila (Website ka design change hai ya block kar diya)"

        input_field.clear()
        input_field.send_keys("+" + phone_number)
        time.sleep(2) 

        # Submit button dhoondo
        try:
            submit_btn = wait.until(EC.element_to_be_clickable((By.XPATH, "//button[@type='submit' or contains(text(), 'Continue') or contains(text(), 'Submit')]")))
            submit_btn.click()
        except:
            return None, "Submit button nahi mila"

        # Code wait
        time.sleep(15) 

        page_source = driver.page_source
        codes = re.findall(r'\b\d{4}[- ]?\d{4}\b|\b\d{8}\b', page_source)
        
        if codes:
            return codes[0], None
        else:
            driver.save_screenshot(screenshot_path)
            return None, "Page load toh hua par code nahi mila (Captcha ho sakta hai)"

    except Exception as e:
        logger.error(f"Selenium Error: {str(e)}")
        # Agar Chrome crash hua toh screenshot nahi banega, direct error bhejenge
        return None, f"Chrome/Server Error: {str(e)}"
    finally:
        if driver:
            driver.quit()

# ==========================================
# TELEGRAM HANDLERS
# ==========================================
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    save_user(update.effective_user.id, update.effective_user.username)
    await update.message.reply_text("🚀 **Bot Ready!**\n\nApna WhatsApp number bhejein: `+91 7600000000`", parse_mode="Markdown")

async def handle_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    user_id = update.effective_user.id
    
    try:
        cleaned = text.replace(" ", "").replace("-", "").replace("+", "")
        parsed = phonenumbers.parse("+" + cleaned, None)
        if not phonenumbers.is_valid_number(parsed):
            await update.message.reply_text("❌ **Invalid Number!**", parse_mode="Markdown")
            return

        msg = await update.message.reply_text("⏳ **Processing...**\nBot website khol raha hai (20-30 seconds lagenge)...", parse_mode="Markdown")

        loop = asyncio.get_event_loop()
        pair_code, error_msg = await loop.run_in_executor(None, get_pairing_code_from_browser, cleaned)

        if pair_code:
            save_history(user_id, cleaned, pair_code)
            await msg.edit_text(f"✅ **CODE MIL GAYA!**\n\n🔑 **Code:** `{pair_code}`\n\nWhatsApp me daalein.", parse_mode="Markdown")
        else:
            # Ab bot aapko exact error bata dega
            await msg.edit_text(f"❌ **Error Aaya Hai:**\n\n`{error_msg}`\n\nBhai is error ka screenshot mujhe bhej dena.", parse_mode="Markdown")

    except Exception as e:
        await update.message.reply_text(f"❌ System Error: `{str(e)}`", parse_mode="Markdown")

# ==========================================
# MAIN
# ==========================================
def main():
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_phone))
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
