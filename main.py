import os
import random
import string
from flask import Flask, request, jsonify
import sqlite3
from threading import Lock
import requests

app = Flask(__name__)
BOT_TOKEN = "1879176032:fjiCNLXU5GO8QX7uBbP96VO9NXFA7txjfcQ"
API_URL ="https://tapi.bale.ai/bot{BOT_TOKEN}"
ADMIN_ID = 2084952084

db_lock = Lock()
CHAT_COST = 10
INITIAL_COINS = 50
REFERRAL_BONUS = 20
active_chats = {} 
user_in_chat = {} 

def get_db():
    conn = sqlite3.connect('database.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db_lock:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                referral_code TEXT UNIQUE NOT NULL,
                referred_by INTEGER,
                invite_count INTEGER DEFAULT 0,
                balance INTEGER DEFAULT 0
            )
        ''')
        conn.commit()
        conn.close()

init_db()

def generate_code(username):
    return username[:4] + ''.join(random.choices(string.ascii_letters + string.digits, k=4))

def send_telegram_message(chat_id, text, show_menu=False):
    keyboard = {}
    if show_menu:
        keyboard = {
            "inline_keyboard": [
                [{"text": "🔄 چت ناشناس", "callback_data": "chat"}],
                [{"text": "💰 موجودی", "callback_data": "balance"}, {"text": "🤝 دعوت دوستان", "callback_data": "referral"}],
                [{"text": "❓ راهنما", "callback_data": "help"}]
            ]
        }
    
    url = f"{API_URL}/sendMessage"
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if keyboard:
        payload["reply_markup"] = keyboard
        
    try:
        requests.post(url, json=payload)
    except Exception as e:
        print(f"Error sending message: {e}")

def send_admin_message(text):
    send_telegram_message(ADMIN_ID, f"🔔 ادمین:\n{text}")

@app.route('/webhook', methods=['POST'])
def webhook():
    data = request.json
    if 'message' in data:
        msg = data['message']
        chat_id = msg['chat']['id']
        text = msg.get('text', '')

        if str(chat_id) == str(ADMIN_ID):
            if text == '/stats':
                with db_lock:
                    conn = get_db()
                    total_users = conn.execute("SELECT COUNT(*) as count FROM users").fetchone()['count']
                    total_balance = conn.execute("SELECT SUM(balance) as sum FROM users").fetchone()['sum'] or 0
                    active_chat_users = len(user_in_chat)
                    waiting_users = len(active_chats.get('waiting', []))
                    
                    msg = (
                        f"📊 آمار ربات:\n"
                        f"👥 کل کاربران: {total_users}\n"
                        f"💰 کل سکه‌های موجود: {total_balance}\n"
                        f"🔄 کاربران در چت: {active_chat_users}\n"
                        f"⏳ در انتظار شریک: {waiting_users}"
                    )
                    send_telegram_message(chat_id, msg)
                return "OK", 200

            elif text.startswith('/give_all '):
                try:
                    amount = int(text.split(' ')[1])
                    with db_lock:
                        conn = get_db()
                        conn.execute("UPDATE users SET balance = balance + ?", (amount,))
                        conn.commit()
                        send_telegram_message(chat_id, f"✅ به همه کاربران {amount} سکه هدیه داده شد!")
                except ValueError:
                    send_telegram_message(chat_id, "❌ فرمت اشتباه. استفاده: /give_all 50")
                except Exception as e:
                    send_telegram_message(chat_id, f"❌ خطا: {e}")
                return "OK", 200

            elif text.startswith('/give_user '):
                parts = text.split(' ')
                if len(parts) == 3:
                    target_id = parts[1]
                    try:
                        amount = int(parts[2])
                        with db_lock:
                            conn = get_db()
                            user = conn.execute("SELECT id FROM users WHERE username = ?", (target_id,)).fetchone()
                            if user:
                                conn.execute("UPDATE users SET balance = balance + ? WHERE username = ?", (amount, target_id))
                                conn.commit()
                                send_telegram_message(chat_id, f"✅ به کاربر {target_id} مقدار {amount} سکه هدیه داده شد!")
                                send_telegram_message(target_id, f"🎁 ادمین به شما {amount} سکه هدیه داد!") 
                            else:
                                send_telegram_message(chat_id, f"❌ کاربری با آیدی {target_id} پیدا نشد.")
                    except ValueError:
                        send_telegram_message(chat_id, "❌ فرمت اشتباه. استفاده: /give_user 123456789 50")
                    except Exception as e:
                        send_telegram_message(chat_id, f"❌ خطا: {e}")
                else:
                    send_telegram_message(chat_id, "❌ فرمت اشتباه. استفاده: /give_user 123456789 50")
                return "OK", 200

            elif text.startswith('/broadcast '):
                broadcast_msg = text.replace('/broadcast ', '')
                with db_lock:
                    conn = get_db()
                    users = conn.execute("SELECT username FROM users").fetchall()
                    sent_count = 0
                    for user in users:
                        try:
                            send_telegram_message(user['username'], f"📢 پیام همگانی:\n{broadcast_msg}")
                            sent_count += 1
                        except:
                            pass 
                    send_telegram_message(chat_id, f"✅ پیام همگانی برای {sent_count} کاربر ارسال شد.")
                return "OK", 200

        if text == '/start':
            with db_lock:
                conn = get_db()
                user = conn.execute("SELECT * FROM users WHERE username = ?", (str(chat_id),)).fetchone()
                if user:
                    send_telegram_message(chat_id, "👋 خوش برگشتی! برای استفاده از ربات از دکمه‌های زیر استفاده کن.", show_menu=True)
                else:
                    code = generate_code(str(chat_id))
                    conn.execute("INSERT INTO users (username, referral_code, balance) VALUES (?, ?, ?)", 
                                 (str(chat_id), code, INITIAL_COINS))
                    conn.commit()
                    send_telegram_message(chat_id, f"✅ ثبت‌نام موفق!\n💰 {INITIAL_COINS} سکه هدیه\n🔗 کد دعوت شما: <code>{code}</code>\n\nبرای شروع از منوی زیر استفاده کن.", show_menu=True)

        elif text in ['/chat', 'چت ناشناس']:
            handle_request_chat(chat_id)

        elif text in ['/balance', 'موجودی']:
            with db_lock:
                conn = get_db()
                user = conn.execute("SELECT balance FROM users WHERE username = ?", (str(chat_id),)).fetchone()
                if user:
                    send_telegram_message(chat_id, f"💰 موجودی: {user['balance']} سکه")

        elif text in ['/referral', 'دعوت']:
            with db_lock:
                conn = get_db()
                user = conn.execute("SELECT referral_code, invite_count FROM users WHERE username = ?", (str(chat_id),)).fetchone()
                if user:
                    invite_link = f"https://t.me/YOUR_BOT_USERNAME?start={user['referral_code']}"
                    send_telegram_message(chat_id, f"🤝 **سیستم دعوت دوستان**\n\n📊 تعداد دعوت‌های شما: {user['invite_count']}\n🔗 کد اختصاصی شما: <code>{user['referral_code']}</code>\n\n📌 **لینک دعوت مستقیم**:\n`{invite_link}`\n\nهر بار که دوست شما با این لینک ثبت‌نام کنه، **{REFERRAL_BONUS} سکه** به حساب شما واریز می‌شه!")

        elif text in ['/help', 'راهنما']:
            help_text = (
                "📖 **راهنمای استفاده از ربات چت ناشناس**:\n\n"
                "1️⃣ برای شروع چت، دکمه '🔄 چت ناشناس' رو بزن.\n"
                "2️⃣ ربات شما رو به یک کاربر تصادفی وصل می‌کنه.\n"
                "3️⃣ هزینه هر چت **10 سکه** هست.\n"
                "4️⃣ برای دیدن موجودی، دکمه '💰 موجودی' رو بزن.\n"
                "5️⃣ با دعوت دوستان (دکمه 🤝 دعوت دوستان) سکه هدیه بگیر.\n\n"
                "💡 هر چت تا زمانی که یکی از طرفین با دستور /end اون رو تموم کنه، ادامه داره."
            )
            send_telegram_message(chat_id, help_text)
            
        elif chat_id in user_in_chat:
            room_id = user_in_chat[chat_id]
            partners = active_chats.get(room_id, [])
            
            if len(partners) == 2:
                partner_id = partners[0] if partners[1] == chat_id else partners[1]
                send_telegram_message(partner_id, f"💬 {text}")
            else:
                send_telegram_message(chat_id, "⚠️ خطا در اتاق چت.")
                
        if 'callback_query' in data:
            callback = data['callback_query']
            cb_chat_id = callback['from']['id']
            cb_data = callback['data']
            
            if cb_data == 'chat':
                handle_request_chat(cb_chat_id)
            elif cb_data == 'balance':
                with db_lock:
                    conn = get_db()
                    user = conn.execute("SELECT balance FROM users WHERE username = ?", (str(cb_chat_id),)).fetchone()
                    if user:
                        send_telegram_message(cb_chat_id, f"💰 موجودی: {user['balance']} سکه")
            elif cb_data == 'referral':
                with db_lock:
                    conn = get_db()
                    user = conn.execute("SELECT referral_code, invite_count FROM users WHERE username = ?", (str(cb_chat_id),)).fetchone()
                    if user:
                        invite_link = f"https://t.me/YOUR_BOT_USERNAME?start={user['referral_code']}"
                        send_telegram_message(cb_chat_id, f"🤝 **سیستم دعوت دوستان**\n\n📊 تعداد دعوت‌های شما: {user['invite_count']}\n🔗 کد اختصاصی شما: <code>{user['referral_code']}</code>\n\n📌 **لینک دعوت مستقیم**:\n`{invite_link}`\n\nهر بار که دوست شما با این لینک ثبت‌نام کنه، **{REFERRAL_BONUS} سکه** به حساب شما واریز می‌شه!")
            elif cb_data == 'help':
                help_text = (
                    "📖 **راهنمای استفاده**:\n\n"
                    "1️⃣ دکمه '🔄 چت ناشناس' -> اتصال تصادفی\n"
                    "2️⃣ هزینه هر چت 10 سکه\n"
                    "3️⃣ دکمه '🤝 دعوت دوستان' -> گرفتن سکه هدیه\n"
                    "4️⃣ برای پایان چت، /end را بفرستید."
                )
                send_telegram_message(cb_chat_id, help_text)

    return "OK", 200

def handle_request_chat(user_id):
    with db_lock:
        conn = get_db()
        user = conn.execute("SELECT balance FROM users WHERE username = ?", (str(user_id),)).fetchone()
        if not user or user['balance'] < CHAT_COST:
            send_telegram_message(user_id, f"⚠️ موجودی کافی نیست! نیاز به {CHAT_COST} سکه دارید.\nبا دعوت دوستان سکه دریافت کنید.")
            return

    if user_id in user_in_chat:
        send_telegram_message(user_id, "⏳ شما در حال حاضر در چت هستید.\nبرای پایان /end را بزنید.")
        return

    waiting_users = [u for u in active_chats.get('waiting', []) if u != user_id]
    
    if waiting_users:
        partner_id = waiting_users.pop(0)
        
        with db_lock:
            conn = get_db()
            conn.execute("UPDATE users SET balance = balance - ? WHERE username = ?", (CHAT_COST, str(user_id)))
            conn.execute("UPDATE users SET balance = balance - ? WHERE username = ?", (CHAT_COST, str(partner_id)))
            conn.commit()

        room_id = f"room_{user_id}_{partner_id}"
        active_chats[room_id] = [user_id, partner_id]
        user_in_chat[user_id] = room_id
        user_in_chat[partner_id] = room_id
        active_chats['waiting'] = [u for u in active_chats.get('waiting', []) if u != partner_id]

        send_telegram_message(user_id, f"✅ شریک پیدا شد! ({-CHAT_COST} سکه).\nبرای پایان چت /end را بزنید.")
        send_telegram_message(partner_id, f"✅ شریک پیدا شد! ({-CHAT_COST} سکه).\nبرای پایان چت /end را بزنید.")
        
    else:
        if 'waiting' not in active_chats:
            active_chats['waiting'] = []
        active_chats['waiting'].append(user_id)
        send_telegram_message(user_id, "⏳ در انتظار شریک...")

@app.route('/api/register_referral', methods=['POST'])
def register_referral():
    data = request.json
    username = str(data.get('username'))
    ref_code = data.get('ref_code')

    if not username or not ref_code:
        return jsonify({"error": "اطلاعات ناقص است"}), 400

    with db_lock:
        conn = get_db()
        referrer = conn.execute("SELECT id FROM users WHERE referral_code = ?", (ref_code,)).fetchone()
        if not referrer:
            return jsonify({"error": "کد دعوت نامعتبر است"}), 404

        new_code = generate_code(username)
        existing = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if existing:
            return jsonify({"error": "این کاربر قبلا ثبت‌نام کرده است"}), 400

        conn.execute("INSERT INTO users (username, referral_code, referred_by, balance) VALUES (?, ?, ?, ?)", 
                     (username, new_code, referrer['id'], INITIAL_COINS))
        
        conn.execute("UPDATE users SET balance = balance + ?, invite_count = invite_count + 1 WHERE id = ?", 
                     (REFERRAL_BONUS, referrer['id']))
        conn.commit()

    return jsonify({"message": "ثبت‌نام موفق", "status": "success"}), 201

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)