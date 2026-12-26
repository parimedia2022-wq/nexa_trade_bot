

import json
import os
import time
import urllib.parse
import urllib.request

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

API = "https://apiv2.nobitex.ir/market/udf/history"

COINS = {
    "eth": ("ETHIRT", "اتریوم"),
    "trx": ("TRXIRT", "ترون"),
}

FRAMES = {
    "5": "۵ دقیقه",
    "15": "۱۵ دقیقه",
    "60": "۱ ساعت",
    "D": "روزانه",
}


def get_candles(symbol, resolution):
    params = urllib.parse.urlencode({
        "symbol": symbol,
        "resolution": resolution,
        "to": int(time.time()),
        "countback": 120,
    })

    request = urllib.request.Request(
        API + "?" + params,
        headers={"User-Agent": "NexaTradeBot/1.0"}
    )

    with urllib.request.urlopen(request, timeout=20) as response:
        data = json.loads(response.read().decode("utf-8"))

    if data.get("s") != "ok":
        raise ValueError("داده کندل دریافت نشد.")

    candles = list(zip(
        data["o"], data["h"], data["l"], data["c"]
    ))

    # آخرین کندل ممکن است هنوز بسته نشده باشد.
    if len(candles) > 30:
        candles = candles[:-1]

    if len(candles) < 30:
        raise ValueError("تعداد کندل‌ها کافی نیست.")

    return [
        tuple(float(x) for x in candle)
        for candle in candles
    ]


def ema(values, period):
    result = values[0]
    alpha = 2 / (period + 1)

    for value in values[1:]:
        result = alpha * value + (1 - alpha) * result

    return result


def rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(1, len(values))
    ]

    gains = [max(x, 0) for x in changes]
    losses = [max(-x, 0) for x in changes]

    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period

    if avg_loss == 0:
        return 100

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def analyze(candles):
    closes = [c[3] for c in candles]

    fast = ema(closes, 9)
    slow = ema(closes, 21)
    strength = rsi(closes)

    if fast > slow and strength >= 50:
        direction = 1
        trend = "صعودی"
    elif fast < slow and strength <= 50:
        direction = -1
        trend = "نزولی"
    else:
        direction = 0
        trend = "خنثی"

    ranges = []

    for i in range(1, len(candles)):
        high = candles[i][1]
        low = candles[i][2]
        previous = candles[i - 1][3]

        ranges.append(max(
            high - low,
            abs(high - previous),
            abs(low - previous)
        ))

    atr = sum(ranges[-14:]) / 14

    return {
        "price": closes[-1],
        "ema9": fast,
        "ema21": slow,
        "rsi": strength,
        "atr": atr,
        "direction": direction,
        "trend": trend,
    }


def toman(value):
    return f"{value / 10:,.0f}"


def make_report(symbol, name):
    results = {}

    for frame in FRAMES:
        candles = get_candles(symbol, frame)
        results[frame] = analyze(candles)

    price = results["5"]["price"]

    # روندهای تایم‌فریم‌های بزرگ‌تر
    score = (
        results["60"]["direction"]
        + results["D"]["direction"]
        + results["15"]["direction"]
    )

    if score >= 2 and results["5"]["direction"] == 1:
        signal = "LONG احتمالی"
        entry = price
        stop = entry - 1.5 * results["5"]["atr"]
        target = entry + 3 * results["5"]["atr"]

    elif score <= -2 and results["5"]["direction"] == -1:
        signal = "SHORT احتمالی"
        entry = price
        stop = entry + 1.5 * results["5"]["atr"]
        target = entry - 3 * results["5"]["atr"]

    else:
        signal = "بدون سیگنال قوی"
        entry = stop = target = None

    lines = [
        f"📊 تحلیل {name} ({symbol})",
        "",
        f"💰 قیمت تقریبی: {toman(price)} تومان",
        "",
        "📈 وضعیت تایم‌فریم‌ها:",
    ]

    for frame, title in FRAMES.items():
        item = results[frame]
        lines.append(
            f"{title}: {item['trend']} | RSI: {item['rsi']:.1f}"
        )

    lines += [
        "",
        f"🎯 نتیجه: {signal}",
    ]

    if entry is not None:
        lines += [
            f"ورود فرضی: {toman(entry)} تومان",
            f"حد ضرر فرضی: {toman(stop)} تومان",
            f"حد سود فرضی: {toman(target)} تومان",
        ]
    else:
        lines.append("فعلاً شرایط ورود مناسب تشخیص داده نشد.")

    lines += [
        "",
        "⚠️ تحلیل تکنیکال آزمایشی است.",
        "قیمت‌ها از بازار نقدی نوبیتکس هستند، نه فیوچرز.",
        "این پیام توصیه قطعی معامله نیست.",
    ]

    return "\n".join(lines)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "سلام! 🌷 به Nexa Trade خوش آمدی.\n\n"
        "/analyze - تحلیل هر دو ارز\n"
        "/eth - تحلیل اتریوم\n"
        "/trx - تحلیل ترون"
    )


async def send_analysis(update, coin):
    try:
        symbol, name = COINS[coin]
        report = make_report(symbol, name)
        await update.message.reply_text(report)

    except Exception as error:
        print("Analysis error:", error)
        await update.message.reply_text(
            "دریافت اطلاعات با خطا روبه‌رو شد. "
            "لطفاً کمی بعد دوباره امتحان کن."
        )


async def analyze_all(update, context):
    for coin in COINS:
        await send_analysis(update, coin)


async def eth(update, context):
    await send_analysis(update, "eth")


async def trx(update, context):
    await send_analysis(update, "trx")


def main():
    token = os.getenv("BOT_TOKEN")

    if not token:
        raise ValueError("BOT_TOKEN تنظیم نشده است.")

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("analyze", analyze_all))
    app.add_handler(CommandHandler("eth", eth))
    app.add_handler(CommandHandler("trx", trx))

    print("Nexa Trade Bot started.")
    app.run_polling()


if __name__ == "__main__":
    main()
