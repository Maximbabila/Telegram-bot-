import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)
from twilio.rest import Client as TwilioClient

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = os.environ.get("TWILIO_WHATSAPP_FROM")
AGENT_WHATSAPP_NUMBER = os.environ.get("AGENT_WHATSAPP_NUMBER")

AWAITING_QUERY, AWAITING_PAYMENT_METHOD, AWAITING_DETAILS, AWAITING_SCREENSHOT = range(4)

PAYMENT_KEYWORDS = [
    "payment", "paid", "pay", "transfer", "sent money", "made payment",
    "transaction", "deposit", "mobile money", "momo", "crypto", "bank",
]

PAYMENT_METHODS = [
    "MTN Mobile Money",
    "Orange Mobile Money",
    "Bank Transfer",
    "Cryptocurrency",
]


def detect_payment_mention(text: str) -> bool:
    text_lower = text.lower()
    return any(kw in text_lower for kw in PAYMENT_KEYWORDS)


def build_payment_method_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(method, callback_data=method)]
        for method in PAYMENT_METHODS
    ]
    return InlineKeyboardMarkup(buttons)


async def send_whatsapp_to_agent(details: dict, screenshot_file_id: str | None, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if not all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_WHATSAPP_FROM, AGENT_WHATSAPP_NUMBER]):
        logger.error("WhatsApp credentials are not fully configured.")
        return False

    try:
        client = TwilioClient(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

        body = (
            f"*New Payment Submission — Mosaic Customer Support*\n\n"
            f"Payment Method: {details.get('payment_method', 'N/A')}\n"
            f"Transaction ID: {details.get('transaction_id', 'N/A')}\n"
            f"Customer Name: {details.get('name', 'N/A')}\n"
            f"Account Email: {details.get('email', 'N/A')}\n"
        )

        message_kwargs = {
            "from_": TWILIO_WHATSAPP_FROM,
            "to": AGENT_WHATSAPP_NUMBER,
            "body": body,
        }

        if screenshot_file_id:
            try:
                file = await context.bot.get_file(screenshot_file_id)
                message_kwargs["media_url"] = [file.file_path]
            except Exception as e:
                logger.warning(f"Could not attach screenshot: {e}")

        client.messages.create(**message_kwargs)
        logger.info("WhatsApp message sent to agent successfully.")
        return True
    except Exception as e:
        logger.error(f"Failed to send WhatsApp message: {e}")
        return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "Welcome to Mosaic Customer Support! How can we help you today?"
    )
    return AWAITING_QUERY


async def handle_query(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text

    if detect_payment_mention(text):
        await update.message.reply_text(
            "Which payment method did you use? Please choose one:",
            reply_markup=build_payment_method_keyboard(),
        )
        return AWAITING_PAYMENT_METHOD

    await update.message.reply_text(
        "Thank you for reaching out to Mosaic Customer Support.\n"
        "A support agent will get back to you shortly.\n\n"
        "If you have made a payment, please let us know and we will help you verify it."
    )
    return AWAITING_QUERY


async def handle_payment_method(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    payment_method = query.data
    context.user_data["payment_method"] = payment_method

    await query.edit_message_text(
        f"You selected: *{payment_method}*\n\n"
        "Please send us the following details in one message:\n"
        "• Your Transaction ID\n"
        "• Your Full Name\n"
        "• Your Account Email\n\n"
        "Example:\n"
        "Transaction ID: TXN123456\n"
        "Name: John Doe\n"
        "Email: john@example.com",
        parse_mode="Markdown",
    )
    return AWAITING_DETAILS


async def handle_details(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text
    lines = text.strip().splitlines()

    transaction_id = None
    name = None
    email = None

    for line in lines:
        lower = line.lower()
        if "transaction" in lower or "txn" in lower or "id:" in lower:
            transaction_id = line.split(":", 1)[-1].strip()
        elif "name" in lower:
            name = line.split(":", 1)[-1].strip()
        elif "email" in lower or "@" in line:
            email = line.split(":", 1)[-1].strip()

    if not transaction_id and len(lines) >= 1:
        transaction_id = lines[0].strip()
    if not name and len(lines) >= 2:
        name = lines[1].strip()
    if not email and len(lines) >= 3:
        email = lines[2].strip()

    context.user_data["transaction_id"] = transaction_id or text
    context.user_data["name"] = name or "Not provided"
    context.user_data["email"] = email or "Not provided"

    await update.message.reply_text(
        "Thank you! Now please send us a screenshot of the payment confirmation."
    )
    return AWAITING_SCREENSHOT


async def handle_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.message.photo:
        await update.message.reply_text(
            "Please send a screenshot (image) of your payment confirmation."
        )
        return AWAITING_SCREENSHOT

    photo = update.message.photo[-1]
    screenshot_file_id = photo.file_id

    details = {
        "payment_method": context.user_data.get("payment_method", "N/A"),
        "transaction_id": context.user_data.get("transaction_id", "N/A"),
        "name": context.user_data.get("name", "N/A"),
        "email": context.user_data.get("email", "N/A"),
    }

    await update.message.reply_text(
        "We have received your payment details. Please wait while we forward them to our team..."
    )

    success = await send_whatsapp_to_agent(details, screenshot_file_id, context)

    if success:
        await update.message.reply_text(
            "Your payment details have been successfully sent to our support team.\n\n"
            "Summary:\n"
            f"Payment Method: {details['payment_method']}\n"
            f"Transaction ID: {details['transaction_id']}\n"
            f"Name: {details['name']}\n"
            f"Email: {details['email']}\n\n"
            "Our team will verify your payment and get back to you shortly. Thank you!"
        )
    else:
        await update.message.reply_text(
            "Your details were received, but we encountered an issue notifying our team automatically.\n"
            "Please contact us directly at support@mosaic.com and our team will assist you."
        )

    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "Session cancelled. Type /start to begin again."
    )
    return ConversationHandler.END


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error(f"Update caused error: {context.error}", exc_info=context.error)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is not set.")

    app = Application.builder().token(BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        per_message=False,
        states={
            AWAITING_QUERY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_query),
            ],
            AWAITING_PAYMENT_METHOD: [
                CallbackQueryHandler(handle_payment_method),
            ],
            AWAITING_DETAILS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_details),
            ],
            AWAITING_SCREENSHOT: [
                MessageHandler(filters.PHOTO, handle_screenshot),
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_screenshot),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(conv_handler)
    app.add_error_handler(error_handler)

    logger.info("Mosaic Customer Support Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
