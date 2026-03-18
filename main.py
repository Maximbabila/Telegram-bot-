import os
import warnings
import logging

warnings.filterwarnings("ignore", message=".*per_message=False.*", category=UserWarning)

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

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
AGENT_CHAT_ID = os.environ.get("HUMAN_AGENT_CHAT_ID")

(
    AWAITING_ISSUE,
    AWAITING_MORE_DETAILS,
    AWAITING_PAYMENT_METHOD,
    AWAITING_FILLED_TEMPLATE,
    AWAITING_SCREENSHOT,
) = range(5)

PAYMENT_KEYWORDS = [
    "payment", "paid", "pay", "transfer", "sent money", "made payment",
    "transaction", "deposit", "mobile money", "momo", "crypto", "bank",
    "mtn", "orange", "cryptocurrency",
]

PAYMENT_METHODS = [
    "MTN Mobile Money",
    "Orange Mobile Money",
    "Bank Transfer",
    "Cryptocurrency",
]


def is_payment_related(text: str) -> bool:
    return any(kw in text.lower() for kw in PAYMENT_KEYWORDS)


def build_payment_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(method, callback_data=method)]
        for method in PAYMENT_METHODS
    ])


def build_payment_template(payment_method: str) -> str:
    return (
        f"Payment Method: {payment_method}\n"
        f"Transaction ID: [paste your transaction ID here]\n"
        f"Sender Name: [your full name]\n"
        f"Account Email: [your email address]"
    )


async def forward_to_agent(
    user,
    subject: str,
    body: str,
    screenshot_file_id: str | None,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if not AGENT_CHAT_ID:
        logger.error("HUMAN_AGENT_CHAT_ID is not set.")
        return

    username = f"@{user.username}" if user.username else "no username"
    message = (
        f"New Support Request — Mosaic Customer Support\n"
        f"From: {user.full_name} ({username})\n"
        f"Type: {subject}\n"
        f"──────────────────────\n"
        f"{body}"
    )

    try:
        if screenshot_file_id:
            await context.bot.send_photo(
                chat_id=AGENT_CHAT_ID,
                photo=screenshot_file_id,
                caption=message,
            )
        else:
            await context.bot.send_message(
                chat_id=AGENT_CHAT_ID,
                text=message,
            )
        logger.info(f"Forwarded support request from user {user.id} to agent.")
    except Exception as e:
        logger.error(f"Failed to forward to agent: {e}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text(
        "Welcome to Mosaic Customer Support! How can we help you today?\n\n"
        "Please describe your issue or question and we will assist you right away."
    )
    return AWAITING_ISSUE


async def handle_issue(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    context.user_data["initial_issue"] = text

    if is_payment_related(text):
        await update.message.reply_text(
            "Which payment method did you use? Please choose one:",
            reply_markup=build_payment_keyboard(),
        )
        return AWAITING_PAYMENT_METHOD

    await update.message.reply_text(
        "Thank you for reaching out. To help us resolve your issue quickly, "
        "please provide a bit more detail:\n\n"
        "• When did this happen?\n"
        "• Do you have any reference numbers or account details?\n"
        "• What outcome are you expecting?\n\n"
        "Please send all the details in one message."
    )
    return AWAITING_MORE_DETAILS


async def handle_more_details(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    details = update.message.text.strip()
    initial_issue = context.user_data.get("initial_issue", "Not provided")
    user = update.effective_user

    full_body = (
        f"Initial Message: {initial_issue}\n"
        f"Additional Details: {details}"
    )

    await update.message.reply_text(
        "We have received your details. Forwarding everything to our team now..."
    )

    await forward_to_agent(
        user=user,
        subject="General Inquiry",
        body=full_body,
        screenshot_file_id=None,
        context=context,
    )

    context.user_data.clear()
    return ConversationHandler.END


async def handle_payment_method(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    payment_method = query.data
    context.user_data["payment_method"] = payment_method
    template = build_payment_template(payment_method)

    await query.edit_message_text(f"You selected: {payment_method}")
    await query.message.reply_text(
        "Please copy the template below, fill in your details, and send it back:\n\n"
        "──────────────────────\n"
        f"{template}\n"
        "──────────────────────\n\n"
        "Replace the text in [ ] with your actual details, then send the completed message."
    )
    return AWAITING_FILLED_TEMPLATE


async def handle_filled_template(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["filled_message"] = update.message.text.strip()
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

    screenshot_file_id = update.message.photo[-1].file_id
    filled_message = context.user_data.get("filled_message", "No details provided.")
    initial_issue = context.user_data.get("initial_issue", "")
    user = update.effective_user

    full_body = filled_message
    if initial_issue:
        full_body = f"Initial Message: {initial_issue}\n{filled_message}"

    await update.message.reply_text(
        "We have received your details. Forwarding everything to our team now..."
    )

    await forward_to_agent(
        user=user,
        subject="Payment Submission",
        body=full_body,
        screenshot_file_id=screenshot_file_id,
        context=context,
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
    logger.error(f"Error: {context.error}", exc_info=context.error)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not set.")

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .connect_timeout(10)
        .read_timeout(7)
        .write_timeout(10)
        .pool_timeout(10)
        .build()
    )

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        per_message=False,
        states={
            AWAITING_ISSUE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_issue),
            ],
            AWAITING_MORE_DETAILS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_more_details),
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
        fallbacks=[CommandHandler("start", start), CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(conv_handler)
    app.add_error_handler(error_handler)

    logger.info("Mosaic Customer Support Bot is running...")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        poll_interval=0.0,
        timeout=3,
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()
