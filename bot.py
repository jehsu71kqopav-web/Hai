import os
import requests
from telegram import Update, InputFile, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, ContextTypes, MessageHandler, CommandHandler, CallbackQueryHandler, filters
from fpdf import FPDF
import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image
import pytesseract

# ====== المفاتيح ======
OPENROUTER_API = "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"
TELEGRAM_TOKEN = "8033951812:AAG8XFObgIsktV-8nvbc0QWE5N_wNlne5J8"
WEATHER_API = "d708545b5e6140b89d5115044250412"  # مفتاح WeatherAPI

# ====== لتخزين الصور مؤقتاً لكل مستخدم ======
user_photos = {}

# ====== دوال ======
def ask_ai(prompt: str) -> str:
    url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {OPENROUTER_API}"
    }
    data = {
        "model": "deepseek/deepseek-chat",
        "messages": [{"role": "user", "content": prompt}]
    }
    try:
        res = requests.post(url, headers=headers, json=data).json()
        if "choices" in res and len(res["choices"]) > 0:
            return res["choices"][0]["message"]["content"]
        return "❌ لم يتم الحصول على رد من AI."
    except Exception as e:
        return f"❌ خطأ: {e}"

def create_pdf(text: str, filename: str):
    reshaped_text = arabic_reshaper.reshape(text)
    bidi_text = get_display(reshaped_text)
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font("MyArabicFont", "", "103-Tahoma.ttf", uni=True)
    pdf.set_font("MyArabicFont", size=16)
    pdf.multi_cell(0, 10, bidi_text, align="R")
    pdf.output(filename)

def get_weather_text(city: str) -> str:
    try:
        url = f"https://api.weatherapi.com/v1/forecast.json?key={WEATHER_API}&q={city}&days=9&lang=ar"
        res = requests.get(url).json()
        if "error" in res:
            return f"❌ خطأ: {res['error']['message']}"

        current = res["current"]
        forecast = res["forecast"]["forecastday"]

        msg = f"🌆 المدينة: {city}\n"
        msg += f"🌡️ الطقس الحالي: {current['condition']['text']}\n"
        msg += f"🌡️ درجة الحرارة: {current['temp_c']}°C\n"
        msg += f"💧 الرطوبة: {current['humidity']}%\n"
        msg += f"💨 الرياح: {current['wind_kph']} كم/س\n\n"
        msg += "📅 توقع 9 أيام القادمة:\n\n"

        for day in forecast:
            date = day["date"]
            cond = day["day"]["condition"]["text"]
            avg_temp = day["day"]["avgtemp_c"]
            max_temp = day["day"]["maxtemp_c"]
            min_temp = day["day"]["mintemp_c"]
            hum = day["day"]["avghumidity"]
            wind = day["day"]["maxwind_kph"]
            precip = day["day"]["totalprecip_mm"]

            msg += (
                f"📌 {date}:\n"
                f"   🌡️ متوسط الحرارة: {avg_temp}°C (من {min_temp}°C إلى {max_temp}°C)\n"
                f"   💧 الرطوبة: {hum}%\n"
                f"   💨 سرعة الرياح: {wind} كم/س\n"
                f"   🌦️ هطول الأمطار: {precip} ملم\n"
                f"   📝 الحالة: {cond}\n\n"
            )
        return msg
    except Exception as e:
        return f"❌ حدث خطأ أثناء جلب الطقس: {e}"

# ====== أوامر البوت ======
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    keyboard = [
        [InlineKeyboardButton("🌤️ الطقس", callback_data="weather")],
        [InlineKeyboardButton("📄 تحويل النص إلى PDF", callback_data="pdf")],
        [InlineKeyboardButton("🤖 الذكاء الاصطناعي", callback_data="ai")],
        [InlineKeyboardButton("🖼️ استخراج النص من الصور", callback_data="ocr")],
        [InlineKeyboardButton("🖼️ تحويل الصور إلى PDF", callback_data="images_pdf")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "🌟 هلا ومرحباً بك!\n\n"
        "اختر الخدمة التي تريدها:\n"
        "🌤️ الطقس\n"
        "📄 تحويل النص إلى PDF\n"
        "🤖 الذكاء الاصطناعي\n"
        "🖼️ استخراج النص من الصور (OCR)\n"
        "🖼️ تحويل الصور إلى PDF\n\n"
        "اختر من الأسفل 🩶",
        reply_markup=reply_markup
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "pdf":
        context.user_data['mode'] = "pdf"
        await query.edit_message_text("📄 أرسل النص ليتم تحويله إلى PDF.")
    elif data == "ai":
        context.user_data['mode'] = "ai"
        await query.edit_message_text("🤖 اسأل الذكاء الاصطناعي الآن.")
    elif data == "ocr":
        context.user_data['mode'] = "ocr"
        await query.edit_message_text("🖼️ أرسل صورة تحتوي على نص.")
    elif data == "weather":
        context.user_data['mode'] = "weather"
        await query.edit_message_text("🌆 أرسل اسم المدينة لمعرفة الطقس الحالي وتوقع 9 أيام.")
    elif data == "images_pdf":
        context.user_data['mode'] = "images_pdf"
        user_photos[update.effective_user.id] = []
        await query.edit_message_text("🖼️ أرسل كل الصور ثم أرسل الأمر /done لإنشاء PDF.")

# ====== التعامل مع النصوص ======
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return
    mode = context.user_data.get("mode", "ai")
    text = msg.text.strip()

    if mode == "pdf":
        user_id = msg.from_user.id
        filename = f"{user_id}.pdf"
        create_pdf(text, filename)
        with open(filename, "rb") as f:
            await msg.reply_document(InputFile(f, filename=filename))
        os.remove(filename)
    elif mode == "ai":
        await msg.reply_text("⏳ جاري التفكير بالذكاء الاصطناعي...")
        reply = ask_ai(text)
        await msg.reply_text(reply)
    elif mode == "ocr":
        await msg.reply_text("❌ يرجى إرسال صورة وليس نص.")
    elif mode == "weather":
        await msg.reply_text("⏳ جاري جلب الطقس...")
        weather_msg = get_weather_text(text)
        await msg.reply_text(weather_msg)

# ====== التعامل مع الصور ======
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.photo:
        return
    mode = context.user_data.get("mode", "ai")
    user_id = msg.from_user.id

    if mode == "ocr":
        await msg.reply_text("⏳ جاري استخراج النص من الصورة...")
        photo_file = await msg.photo[-1].get_file()
        img_path = "input.jpg"
        await photo_file.download_to_drive(img_path)
        try:
            text = pytesseract.image_to_string(Image.open(img_path), lang="ara+eng")
            if text.strip() == "":
                await msg.reply_text("❌ لم يتم العثور على نص.")
            else:
                await msg.reply_text(f"📄 النص المستخرج:\n\n{text}")
        except Exception as e:
            await msg.reply_text(f"❌ خطأ: {e}")
        finally:
            if os.path.exists(img_path):
                os.remove(img_path)
    elif mode == "images_pdf":
        if user_id not in user_photos:
            user_photos[user_id] = []
        photo_file = await msg.photo[-1].get_file()
        img_path = f"{user_id}_{len(user_photos[user_id])}.jpg"
        await photo_file.download_to_drive(img_path)
        user_photos[user_id].append(img_path)
        await msg.reply_text(f"✅ تم استلام الصورة #{len(user_photos[user_id])}")
    else:
        await msg.reply_text("⏳ جاري تحليل الصورة بالذكاء الاصطناعي...")
        photo_file = await msg.photo[-1].get_file()
        photo_url = photo_file.file_path
        prompt = f"صف محتوى هذه الصورة بدقة: {photo_url}"
        reply = ask_ai(prompt)
        await msg.reply_text(reply)

# ====== أمر /done لإنشاء PDF من الصور ======
async def done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    photos = user_photos.get(user_id, [])

    if not photos:
        await update.message.reply_text("❌ لم ترسل أي صور.")
        return

    pdf_filename = f"{user_id}.pdf"
    image_list = []

    for img_path in photos:
        img = Image.open(img_path)
        if img.mode != 'RGB':
            img = img.convert('RGB')
        image_list.append(img)

    first_image = image_list[0]
    rest_images = image_list[1:]

    first_image.save(pdf_filename, save_all=True, append_images=rest_images)

    # إرسال PDF
    with open(pdf_filename, "rb") as f:
        await update.message.reply_document(InputFile(f, filename=pdf_filename))

    # تنظيف الملفات المؤقتة
    for img_path in photos:
        if os.path.exists(img_path):
            os.remove(img_path)
    if os.path.exists(pdf_filename):
        os.remove(pdf_filename)

    user_photos[user_id] = []

# ====== تشغيل البوت ======
def main():
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(CommandHandler("done", done))
    print("🤖 Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()