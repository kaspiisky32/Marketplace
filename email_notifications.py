import os
import smtplib
from email.message import EmailMessage


def send_order_confirmation(email: str, order_id: int, total) -> None:
    """Отправляет подтверждение заказа через SMTP, если он настроен."""

    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))

    if not smtp_host:
        return

    message = EmailMessage()
    message["Subject"] = f"Handmade Market: заказ #{order_id} подтверждён"
    message["From"] = os.getenv("SMTP_FROM", "Handmade Market <no-reply@handmade-market.local>")
    message["To"] = email
    message.set_content(
        f"Спасибо за заказ!\n\n"
        f"Номер заказа: #{order_id}\n"
        f"Сумма к оплате: {total} ₸\n"
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as smtp:
        smtp.starttls() if os.getenv("SMTP_STARTTLS", "1") == "1" else None
        username = os.getenv("SMTP_USERNAME")
        password = os.getenv("SMTP_PASSWORD")
        if username:
            smtp.login(username, password or "")
        smtp.send_message(message)
