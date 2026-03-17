import os
import warnings
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup

warnings.filterwarnings("ignore", message=".*per_message=False.*", category=UserWarning)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    ContextTypes,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
AGENT_CHAT_ID = os.environ.get("HUMAN_AGENT_CHAT_ID")

AWAITING_QUERY, AWAITING_PAYMENT_METHOD, AWAITING_FILLED_TEMPLATE, AWAITING_SCREENSHOT = range(4)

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


def build_template(payment_method: str) -> str:
    return (
        f"Payment Method: {payment_method}\n"
        f"Transaction ID: [paste your transaction ID here]\n"
        f"Sender Name: [your full name]\n"
        f"Account Email: [your email address]"
    )


async def forward_to_agent(
    user: object,
    filled_message: str,
    screenshot_file_id: str | None,
    context: ContextTypes.DEFAULT_TYPE,
) -> bool:
    if not AGENT_CHAT_ID:
        logger.error("HUMAN_AGENT_CHAT_ID is not set.")
        return False

    try:
        username = f"@{user.username}" if user.username else "no username"
        header = (
            f"New Payment Submission — Mosaic Customer Support\n"
            f"From: {user.full_name} ({username})\n"
            f"──────────────────────\n"
        )
        full_message = header + filled_message

        if screenshot_file_id:
            await context.bot.send_photo(
                chat_id=AGENT_CHAT_ID,
                photo=screenshot_file_id,
                caption=full_message,
            )
        else:
            await context.bot.send_message(
                chat_id=AGENT_CHAT_ID,
                text=full_message,
            )

        logger.info(f"Payment submission forwarded to agent from {user.id}.")
        return True

    except Exception as e:
        logger.error(f"Failed to forward to agent: {e}")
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
    template = build_template(payment_method)

    await query.edit_message_text(f"You selected: {payment_method}")

    await query.message.reply_text(
        "Please copy the template below, fill in your details, and send it back to us:\n\n"
        "──────────────────────\n"
        f"{template}\n"
        "──────────────────────\n\n"
        "Replace the text in brackets [ ] with your actual details, then send the completed message."
    )
    return AWAITING_FILLED_TEMPLATE


async def handle_filled_template(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    filled_message = update.message.text.strip()
    context.user_data["filled_message"] = filled_message

    await update.message.reply_text(
        "Got it! Now please send us a screenshot of your payment confirmation."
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
    filled_message = context.user_data.get("filled_message", "No details provided.")
    user = update.effective_user

    await update.message.reply_text(
        "We have received your details. Forwarding everything to our team now..."
    )

    success = await forward_to_agent(user, filled_message, screenshot_file_id, context)

    if success:
        await update.message.reply_text(
            "Your payment details and screenshot have been successfully sent to our support team.\n\n"
            "Here is what was submitted:\n\n"
            f"{filled_message}\n\n"
            "Our team will verify your payment and get back to you shortly. Thank you!"
        )
    else:
        await update.message.reply_text(
            "Your details were received, but we had trouble notifying our team automatically.\n"
            "Please contact us directly at support@mosaic.com and our team will assist you."
        )

    context.user_data.clear()
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "Session cancelled. Type /start to begin a new conversation."
    )
    return ConversationHandler.END


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error(f"Update caused error: {context.error}", exc_info=context.error)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is not set.")

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(10)
        .read_timeout(30)
        .write_timeout(10)
        .pool_timeout(10)
        .build()
    )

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
            AWAITING_FILLED_TEMPLATE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_filled_template),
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
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        poll_interval=0.0,
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()
