import os
import time
import random
import sqlite3
import threading
import requests
from bs4 import BeautifulSoup
from flask import Flask, render_template_string
import telebot
from telebot import types

# ================= SİZİN MƏLUMATLARINIZ =================
BOT_TOKEN = "9011764690:AAHmZ-PgoAaksHeORRYiJbFUz1k3Bm9H2rQ"
ADMIN_ID = 9213384437
CHANNEL_USERNAME = "@az_elanlari_2026"
ODENIS_NOMRESI = "055-317-31-12 (M10 / eManat+)"

bot = telebot.TeleBot(BOT_TOKEN)

# ================= VERİLƏNLƏR BAZASI =================
def init_db():
    conn = sqlite3.connect("elan_bot.db")
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        keywords TEXT DEFAULT '',
        is_vip INTEGER DEFAULT 0,
        referrals INTEGER DEFAULT 0,
        referred_by INTEGER DEFAULT 0,
        free_alerts_used INTEGER DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS sent_ads (
        ad_id TEXT PRIMARY KEY
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS pending_ads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        text TEXT,
        photo_id TEXT,
        approved INTEGER DEFAULT 0
    )''')
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = sqlite3.connect("elan_bot.db")
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    u = c.fetchone()
    conn.close()
    return u

def register_user(user_id, ref_id=0):
    if not get_user(user_id):
        conn = sqlite3.connect("elan_bot.db")
        c = conn.cursor()
        c.execute("INSERT INTO users (user_id, referred_by) VALUES (?, ?)", (user_id, ref_id))
        if ref_id and ref_id != user_id:
            c.execute("UPDATE users SET referrals = referrals + 1 WHERE user_id=?", (ref_id,))
        conn.commit()
        conn.close()

# ================= CANLI VEB-SAYT (FLASK) =================
app_flask = Flask(__name__)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="az">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Azərbaycan Elan Ovçusu 2026</title>
    <style>
        body { font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 0; }
        .header { background: linear-gradient(135deg, #2563eb, #1d4ed8); padding: 40px 20px; text-align: center; }
        .header h1 { margin: 0; font-size: 28px; }
        .header p { margin: 10px 0 25px; color: #e2e8f0; font-size: 16px; }
        .btn { background: #22c55e; color: #fff; padding: 14px 28px; text-decoration: none; border-radius: 8px; font-weight: bold; display: inline-block; margin: 5px; }
        .btn-sec { background: #3b82f6; }
        .container { max-width: 800px; margin: 30px auto; padding: 0 20px; }
        .card { background: #1e293b; border-radius: 10px; padding: 20px; margin-bottom: 15px; border-left: 4px solid #22c55e; }
        .badge { background: #2563eb; padding: 4px 10px; border-radius: 5px; font-size: 12px; }
        .footer { text-align: center; padding: 20px; color: #94a3b8; font-size: 14px; }
    </style>
</head>
<body>
    <div class="header">
        <h1>🚀 Azərbaycan Elan Ovçusu</h1>
        <p>Tap.az, Bina.az, Turbo.az və Boss.az saytlarından ən yeni elanları İLK SANİYƏDƏ tutun!</p>
        <a href="https://t.me" class="btn">🤖 Telegram Bota Qoşul (Pulsuz)</a>
        <a href="https://t.me" class="btn btn-sec">📢 Elanlar Kanalı</a>
    </div>
    <div class="container">
        <h2>🔥 Son Təsdiqlənmiş İstifadəçi Elanları</h2>
        {% if ads %}
            {% for ad in ads %}
            <div class="card">
                <span class="badge">Elan #{{ ad[0] }}</span>
                <p style="white-space: pre-line; margin-top: 10px;">{{ ad[1] }}</p>
            </div>
            {% endfor %}
        {% else %}
            <div class="card">
                <p>Hələlik vitrində yeni elan yoxdur. Öz elanınızı minlərlə insana göndərmək üçün Telegram botumuza daxil olun!</p>
            </div>
        {% endif %}
    </div>
    <div class="footer">© 2026 Azərbaycan Elan Ovçusu — 24/7 Avtomatlaşdırılmış Sistem</div>
</body>
</html>
"""

@app_flask.route('/')
def home():
    conn = sqlite3.connect("elan_bot.db")
    c = conn.cursor()
    c.execute("SELECT id, text FROM pending_ads WHERE approved=1 ORDER BY id DESC LIMIT 20")
    ads = c.fetchall()
    conn.close()
    return render_template_string(HTML_TEMPLATE, ads=ads)

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app_flask.run(host="0.0.0.0", port=port)

# ================= KANAL ABUNƏLİK YOXLAMASI =================
def is_subscribed(user_id):
    if user_id == ADMIN_ID:
        return True
    try:
        status = bot.get_chat_member(CHANNEL_USERNAME, user_id).status
        return status in ["member", "administrator", "creator"]
    except Exception:
        return True

# ================= ƏSAS MENYU =================
def main_menu():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("🔍 Açar söz əlavə et", "📋 İzlədiklərim")
    markup.row("➕ Elan Yerləşdir (2 AZN)", "⭐ VIP Paket (5/10 AZN)")
    markup.row("👥 Dostunu Dəvət Et", "🗑️ Sözləri təmizlə")
    return markup

user_states = {}

@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_id = message.from_user.id
    parts = message.text.split()
    ref_id = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
    register_user(user_id, ref_id)

    if not is_subscribed(user_id):
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton("📢 Kanala Abunə Ol", url=f"https://t.me{CHANNEL_USERNAME.replace('@', '')}"))
        markup.add(types.InlineKeyboardButton("✅ Abunə Oldum (Yoxla)", callback_data="check_sub"))
        bot.send_message(
            user_id,
            f"Salam, {message.from_user.first_name}! 👋\n\nBotdan pulsuz istifadə etmək üçün əvvəlcə rəsmi elan kanalımıza abunə olun:",
            reply_markup=markup
        )
        return

    bot.send_message(
        user_id,
        f"Xoş gəldiniz, {message.from_user.first_name}! 🚀\n\n"
        "Mən *Tap.az, Bina.az, Turbo.az və Boss.az* saytlarını 24/7 izləyirəm.\n"
        "Aşağıdakı menyudan açar söz (məsələn: sürücü, ev, maşın, müəllim) əlavə edin və ya öz elanınızı həm veb-saytda, həm də minlərlə insanda paylaşın!",
        reply_markup=main_menu(),
        parse_mode="Markdown"
    )

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    user_id = message.from_user.id
    photo_id = message.photo[-1].file_id

    if user_states.get(user_id) == "waiting_ad":
        user_states[user_id] = None
        ad_text = message.caption or "Şəkilli elan"
        save_and_send_ad_to_admin(user_id, ad_text, photo_id)
        return

    bot.send_photo(
        ADMIN_ID,
        photo_id,
        caption=f"💳 *ÖDƏNİŞ QƏBZİ GƏLDİ!*\nİstifadəçi ID: {user_id}\nVIP vermək üçün yazın: /vip {user_id}",
        parse_mode="Markdown"
    )
    bot.send_message(user_id, "✅ Qəbz adminə göndərildi! Təsdiqləndikdən dərhal sonra xidmətiniz aktiv ediləcək.")

def save_and_send_ad_to_admin(user_id, ad_text, photo_id=None):
    conn = sqlite3.connect("elan_bot.db")
    c = conn.cursor()
    c.execute("INSERT INTO pending_ads (user_id, text, photo_id, approved) VALUES (?, ?, ?, 0)", (user_id, ad_text, photo_id))
    ad_db_id = c.lastrowid
    conn.commit()
    conn.close()

    markup = types.InlineKeyboardMarkup()
    markup.add(
        types.InlineKeyboardButton("✅ Təsdiqlə və Paylaş", callback_data=f"approve_{ad_db_id}"),
        types.InlineKeyboardButton("❌ Rədd et", callback_data=f"reject_{ad_db_id}")
    )

    admin_msg = f"🆕 *YENİ ELAN TƏSDİQ GÖZLƏYİR (#{ad_db_id})*\nGöndərən ID: {user_id}\n\n{ad_text}"
    if photo_id:
        bot.send_photo(ADMIN_ID, photo_id, caption=admin_msg, reply_markup=markup, parse_mode="Markdown")
    else:
        bot.send_message(ADMIN_ID, admin_msg, reply_markup=markup, parse_mode="Markdown")

    bot.send_message(
        user_id,
        f"✅ Elanınız qəbul edildi və yoxlanışa göndərildi!\n\n"
        f"Elanın saytda, kanalda və bütün abunəçilərdə paylaşılması üçün 2 AZN ödəniş edib qəbzin şəklini buraya atın:\n💳 {ODENIS_NOMRESI}",
        reply_markup=main_menu()
    )

@bot.message_handler(func=lambda m: True)
def handle_text(message):
    user_id = message.from_user.id
    text = message.text.strip()

    if not is_subscribed(user_id):
        send_welcome(message)
        return

    if user_states.get(user_id) == "waiting_ad":
        user_states[user_id] = None
        save_and_send_ad_to_admin(user_id, text, None)
        return

    if user_states.get(user_id) == "waiting_kw":
        user_states[user_id] = None
        kw = text.lower()
        conn = sqlite3.connect("elan_bot.db")
        c = conn.cursor()
        c.execute("SELECT keywords FROM users WHERE user_id=?", (user_id,))
        row = c.fetchone()
        current = row[0] if row and row[0] else ""
        kw_list = [k.strip() for k in current.split(",") if k.strip()]
        if kw not in kw_list:
            kw_list.append(kw)
        c.execute("UPDATE users SET keywords=? WHERE user_id=?", (",".join(kw_list), user_id))
        conn.commit()
        conn.close()
        bot.send_message(user_id, f"✅ *'{kw}'* izləmə siyahısına əlavə edildi!", reply_markup=main_menu(), parse_mode="Markdown")
        return

    if text == "🔍 Açar söz əlavə et":
        user_states[user_id] = "waiting_kw"
        bot.send_message(user_id, "İzləmək istədiyiniz sözü yazın (məsələn: sürücü, 2 otaqli, Mercedes):", parse_mode="Markdown")

    elif text == "📋 İzlədiklərim":
        u = get_user(user_id)
        kws = u[1] if u and u[1] else "Hələ heç bir söz əlavə etməmisiniz."
        bot.send_message(user_id, f"📌 *Sizin açar sözləriniz:*\n`{kws}`", parse_mode="Markdown")

    elif text == "🗑️ Sözləri təmizlə":
        conn = sqlite3.connect("elan_bot.db")
        c = conn.cursor()
        c.execute("UPDATE users SET keywords='' WHERE user_id=?", (user_id,))
        conn.commit()
        conn.close()
        bot.send_message(user_id, "🗑️ Bütün açar sözləriniz silindi.", reply_markup=main_menu())

    elif text == "➕ Elan Yerləşdir (2 AZN)":
        user_states[user_id] = "waiting_ad"
        bot.send_message(
            user_id,
            "📢 *Elanınızı göndərin!*\n\n"
            "Elanın mətnini, qiymətini, əlaqə nömrənizi və varsa *1 ədəd şəklini* bir mesajda buraya göndərin. "
            "Admin təsdiqlədikdən sonra elanınız həm veb-saytımızda, həm kanalımızda, həm də bütün bot abunəçilərində paylaşılacaq!",
            parse_mode="Markdown"
        )

    elif text == "⭐ VIP Paket (5/10 AZN)":
        u = get_user(user_id)
        status = "Aktiv VIP ⭐" if (u and u[2] == 1) else "Adi istifadəçi"
        bot.send_message(
            user_id,
            f"👤 *Statusunuz:* {status}\n\n"
            "⚡ *VIP Üstünlükləri:*\n"
            "• 4 böyük saytdan (Tap, Bina, Turbo, Boss) yeni elanları *ilk saniyədə* görün!\n"
            "• Dost dəvət etmədən limitsiz elan bildirişi alın!\n\n"
            "💰 *Tariflər:* 1 Ay — 5 AZN | 3 Ay — 10 AZN\n\n"
            f"💳 Ödəniş: {ODENIS_NOMRESI}\nÖdənişdən sonra qəbzin şəklini buraya göndərin.",
            parse_mode="Markdown"
        )

    elif text == "👥 Dostunu Dəvət Et":
        u = get_user(user_id)
        refs = u[3] if u else 0
        bot_username = bot.get_me().username
        ref_link = f"https://t.me{bot_username}?start={user_id}"
        bot.send_message(
            user_id,
            f"🎁 *Pulsuz Limitsiz İstifadə!*\n\n"
            f"Dəvət etdiyiniz dostlar: *{refs} / 3 nəfər*\n\n"
            f"Aşağıdakı şəxsi linkinizi 3 dostunuza göndərin, onlar bota daxil olan kimi limitsiz bildiriş avtomatik açılacaq:\n\n"
            f"{ref_link}",
            parse_mode="Markdown"
        )

    elif text.startswith("/vip ") and user_id == ADMIN_ID:
        try:
            target_id = int(text.split()[1])
            conn = sqlite3.connect("elan_bot.db")
            c = conn.cursor()
            c.execute("UPDATE users SET is_vip=1 WHERE user_id=?", (target_id,))
            conn.commit()
            conn.close()
            bot.send_message(ADMIN_ID, f"✅ {target_id} istifadəçisinə VIP statusu verildi!", parse_mode="Markdown")
            bot.send_message(target_id, "🎉 Təbriklər! Ödənişiniz təsdiqləndi və *VIP Statusunuz* aktiv edildi!", parse_mode="Markdown")
        except Exception as e:
            bot.send_message(ADMIN_ID, f"Xəta: {e}")

@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    data = call.data
    user_id = call.from_user.id

    if data == "check_sub":
        if is_subscribed(user_id):
            bot.delete_message(user_id, call.message.message_id)
            bot.send_message(user_id, "✅ Abunəliyiniz təsdiqləndi! Menyudan istifadə edə bilərsiniz:", reply_markup=main_menu())
        else:
            bot.answer_callback_query(call.id, "❌ Hələ kanala abunə olmamısınız!", show_alert=True)

    elif data.startswith("approve_") and user_id == ADMIN_ID:
        ad_id = int(data.split("_")[1])
        conn = sqlite3.connect("elan_bot.db")
        c = conn.cursor()
        c.execute("UPDATE pending_ads SET approved=1 WHERE id=?", (ad_id,))
        conn.commit()
        c.execute("SELECT text, photo_id FROM pending_ads WHERE id=?", (ad_id,))
        ad = c.fetchone()
        c.execute("SELECT user_id FROM users")
        all_users = c.fetchall()
        conn.close()

        if ad:
            ad_text, photo_id = ad
            bot_username = bot.get_me().username
            post_text = f"📢 *YENİ ELAN*\n\n{ad_text}\n\n🌐 Sayt: https://onrender.com👉 Elan yerləşdirmək: @{bot_username}"

            if photo_id:
                bot.send_photo(CHANNEL_USERNAME, photo_id, caption=post_text, parse_mode="Markdown")
            else:
                bot.send_message(CHANNEL_USERNAME, post_text, parse_mode="Markdown")

            for (uid,) in all_users:
                try:
                    if photo_id:
                        bot.send_photo(uid, photo_id, caption=post_text, parse_mode="Markdown")
                    else:
                        bot.send_message(uid, post_text, parse_mode="Markdown")
                except Exception:
                    pass

            bot.answer_callback_query(call.id, "✅ Elan saytda, kanalda və abunəçilərdə paylaşıldı!")
            if photo_id:
                bot.edit_message_caption(f"✅ Elan #{ad_id} təsdiqləndi və hər yerdə paylaşıldı!", ADMIN_ID, call.message.message_id)
            else:
                bot.edit_message_text(f"✅ Elan #{ad_id} təsdiqləndi və hər yerdə paylaşıldı!", ADMIN_ID, call.message.message_id)

    elif data.startswith("reject_") and user_id == ADMIN_ID:
        ad_id = int(data.split("_")[1])
        bot.answer_callback_query(call.id, "❌ Elan rədd edildi.")
        if call.message.photo:
            bot.edit_message_caption(f"❌ Elan #{ad_id} rədd edildi.", ADMIN_ID, call.message.message_id)
        else:
            bot.edit_message_text(f"❌ Elan #{ad_id} rədd edildi.", ADMIN_ID, call.message.message_id)

# ================= 4 PORTAL ELAN OVÇUSU =================
def fetch_portal_ads():
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    results = []

    # 1. Tap.az
    try:
        r = requests.get("https://tap.az", headers=headers, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        for item in soup.select(".products-i")[:10]:
            a = item.select_one("a.products-link")
            t = item.select_one(".products-name")
            p = item.select_one(".price-val")
            if a and t:
                url = "https://tap.az" + a["href"]
                results.append(("Tap.az", "tap_" + url.split("/")[-1], t.text.strip(), p.text.strip() if p else "Razılaşma", url))
    except Exception:
        pass

    # 2. Bina.az
    try:
        r = requests.get("https://bina.az", headers=headers, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        for item in soup.select(".items-i")[:10]:
            a = item.select_one("a.item_link")
            loc = item.select_one(".location")
            p = item.select_one(".price-val")
            if a:
                url = "https://bina.az" + a["href"]
                title = (loc.text.strip() if loc else "Daşınmaz əmlak") + " (Bina.az)"
                results.append(("Bina.az", "bina_" + url.split("/")[-1], title, p.text.strip() if p else "Razılaşma", url))
    except Exception:
        pass

    # 3. Turbo.az
    try:
        r = requests.get("https://turbo.az", headers=headers, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        for item in soup.select(".products-i")[:10]:
            a = item.select_one("a.products-link")
            t = item.select_one(".products-name")
            p = item.select_one(".price-val")
            if a and t:
                url = "https://turbo.az" + a["href"]
                results.append(("Turbo.az", "turbo_" + url.split("/")[-1], t.text.strip(), p.text.strip() if p else "Razılaşma", url))
    except Exception:
        pass

    # 4. Boss.az
    try:
        r = requests.get("https://boss.az", headers=headers, timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        for item in soup.select(".results-i")[:10]:
            a = item.select_one("a.results-i-link")
            t = item.select_one(".results-i-title")
            s = item.select_one(".results-i-salary")
            if a and t:
                url = "https://boss.az" + a["href"]
                results.append(("Boss.az", "boss_" + url.split("/")[-1], t.text.strip(), s.text.strip() if s else "Razılaşma", url))
    except Exception:
        pass

    return results

def scan_loop():
    while True:
        try:
            ads = fetch_portal_ads()
            conn = sqlite3.connect("elan_bot.db")
            c = conn.cursor()
            c.execute("SELECT user_id, keywords, is_vip, referrals, free_alerts_used FROM users WHERE keywords != ''")
            users = c.fetchall()

            for portal, ad_id, title, price, ad_url in ads:
                c.execute("SELECT 1 FROM sent_ads WHERE ad_id=?", (ad_id,))
                if c.fetchone():
                    continue

                c.execute("INSERT INTO sent_ads (ad_id) VALUES (?)", (ad_id,))
                conn.commit()

                for uid, kws, is_vip, refs, used in users:
                    kw_list = [k.strip().lower() for k in kws.split(",") if k.strip()]
                    if any(k in title.lower() for k in kw_list):
                        if is_vip == 0 and refs < 3 and used >= 2:
                            try:
                                bot.send_message(
                                    uid,
                                    f"🔒 *{portal}* saytında yeni elan tapıldı (*{title}*), lakin pulsuz limitiniz bitib!\n\n"
                                    "Limitsiz bildiriş almaq üçün *👥 Dostunu Dəvət Et* düyməsinə basıb 3 dostunuzu dəvət edin və ya *VIP* alın.",
                                    parse_mode="Markdown"
                                )
                            except Exception:
                                pass
                            continue

                        msg = f"🔥 *{portal} — YENİ ELAN!*\n\n📌 {title}\n💰 Qiymət/Maaş: {price}\n🔗 [Elana Bax]({ad_url})"
                        try:
                            bot.send_message(uid, msg, parse_mode="Markdown")
                            c.execute("UPDATE users SET free_alerts_used = free_alerts_used + 1 WHERE user_id=?", (uid,))
                            conn.commit()
                        except Exception:
                            pass
            conn.close()
        except Exception as e:
            print("Skan xətası:", e)
        time.sleep(random.randint(50, 80))

# ================= İŞƏ SALMA =================
if __name__ == "__main__":
    init_db()
    threading.Thread(target=run_flask, daemon=True).start()
    threading.Thread(target=scan_loop, daemon=True).start()
    print("✅ 4 Portal + Canlı Veb-Sayt Aktivdir!")
    bot.infinity_polling()
