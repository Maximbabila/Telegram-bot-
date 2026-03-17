import os
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
HUMAN_AGENT_CHAT_ID = os.environ.get("HUMAN_AGENT_CHAT_ID")

FAQ_RESPONSES = {
    "hours": (
        "Our business hours are Monday–Friday, 9 AM – 6 PM (EST). "
        "We're closed on weekends and public holidays."
    ),
    "open": (
        "Our business hours are Monday–Friday, 9 AM – 6 PM (EST). "
        "We're closed on weekends and public holidays."
    ),
    "return": (
        "Our return policy allows you to return any item within 30 days of purchase "
        "for a full refund, provided it is in its original condition. "
        "Please contact us with your order number to start the process."
    ),
    "refund": (
        "Refunds are processed within 5–7 business days after we receive your returned item. "
        "You'll receive an email confirmation once the refund has been issued."
    ),
    "order": (
        "To track your order, please visit our website and enter your order number "
        "in the 'Track Order' section. You can also reply here with your order number "
        "and we'll look it up for you."
    ),
    "track": (
        "To track your order, please visit our website and enter your order number "
        "in the 'Track Order' section."
    ),
    "shipping": (
        "Standard shipping takes 3–5 business days. Express shipping (1–2 business days) "
        "is available at checkout. Free standard shipping on orders over $50."
    ),
    "delivery": (
        "Standard delivery takes 3–5 business days. Express delivery (1–2 business days) "
        "is available at checkout. Free standard shipping on orders over $50."
    ),
    "price": (
        "You can find our full product catalog and pricing on our website. "
        "We regularly run promotions — subscribe to our newsletter to stay updated!"
    ),
    "discount": (
        "We offer discounts for bulk orders and loyal customers. "
        "Sign up for our newsletter to receive exclusive promo codes."
    ),
    "promo": (
        "We offer discounts for bulk orders and loyal customers. "
        "Sign up for our newsletter to receive exclusive promo codes."
    ),
    "contact": (
        "You can reach our support team at support@example.com or call us at +1-800-000-0000 "
        "during business hours (Mon–Fri, 9 AM – 6 PM EST)."
    ),
    "email": (
        "Our support email is support@example.com. We typically respond within 24 hours."
    ),
    "phone": (
        "Our customer service phone number is +1-800-000-0000, available "
        "Monday–Friday, 9 AM – 6 PM EST."
    ),
    "cancel": (
        "To cancel an order, please contact us as soon as possible at support@example.com "
        "with your order number. Orders that have already shipped cannot be cancelled, "
        "but you may return them once received."
    ),
    "payment": (
        "We accept Visa, Mastercard, American Express, PayPal, and Apple Pay. "
        "All transactions are secured with SSL encryption."
    ),
    "hello": "Hello! Welcome to our customer support. How can I help you today?",
    "hi": "Hi there! Welcome to our customer support. How can I help you today?",
    "hey": "Hey! Welcome to our customer support. How can I help you today?",
    "help": (
        "I can help you with:\n"
        "- Order tracking and status\n"
        "- Returns and refunds\n"
        "- Shipping and delivery info\n"
        "- Business hours\n"
        "- Payment methods\n"
        "- Cancellations\n"
        "- Pricing and discounts\n\n"
        "Just ask your question and I'll do my best to assist!"
    ),
    "thanks": "You're welcome! Is there anything else I can help you with?",
    "thank": "You're welcome! Is there anything else I can help you with?",
    "bye": "Goodbye! Have a great day. Don't hesitate to reach out if you need anything.",
}


def find_faq_answer(text: str) -> str | None:
    text_lower = text.lower()
    for keyword, response in FAQ_RESPONSES.items():
        if keyword in text_lower:
            return response
    return None


async def forward_to_human_agent(
    update: Update, context: ContextTypes.DEFAULT_TYPE, user_message: str
) -> None:
    if not HUMAN_AGENT_CHAT_ID:
        logger.warning("HUMAN_AGENT_CHAT_ID is not set — cannot forward message.")
        return

    user = update.effective_user
    user_name = user.full_name if user else "Unknown"
    user_id = user.id if user else "Unknown"
    username = f"@{user.username}" if user and user.username else "no username"

    forward_text = (
        f"New escalated customer message\n\n"
        f"From: {user_name} ({username})\n"
        f"User ID: {user_id}\n"
        f"Message: {user_message}"
    )

    try:
        await context.bot.send_message(
            chat_id=HUMAN_AGENT_CHAT_ID,
            text=forward_text,
        )
        logger.info(f"Forwarded message from user {user_id} to human agent.")
    except Exception as e:
        logger.error(f"Failed to forward message to human agent: {e}")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hello! I'm your customer support assistant.\n\n"
        "I can help you with common questions about orders, shipping, returns, "
        "refunds, payment, and more.\n\n"
        "Just type your question and I'll get back to you right away!\n\n"
        "Type /help to see all the topics I can assist with."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Customer Support Bot\n\n"
        "I can answer questions about:\n"
        "- Order tracking\n"
        "- Returns and refunds\n"
        "- Shipping and delivery\n"
        "- Business hours\n"
        "- Payment methods\n"
        "- Order cancellation\n"
        "- Pricing and discounts\n"
        "- Contact information\n\n"
        "For anything else, I'll connect you to a human agent automatically."
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_message = update.message.text.strip()
    logger.info(f"Message from {update.effective_user.id}: {user_message[:80]}")

    answer = find_faq_answer(user_message)

    if answer:
        await update.message.reply_text(answer)
    else:
        await update.message.reply_text(
            "Your question requires attention from one of our support agents. "
            "I've forwarded your message to a human agent and they will get back to you shortly.\n\n"
            "In the meantime, you can also reach us at support@example.com "
            "or call +1-800-000-0000 (Mon-Fri, 9 AM - 6 PM EST)."
        )
        await forward_to_human_agent(update, context, user_message)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error(f"Update caused error: {context.error}", exc_info=context.error)


def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is not set.")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    logger.info("Bot is running and polling for messages...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
