from email.message import EmailMessage
import smtplib

from app.core.config import get_settings


class EmailNotifier:
    def __init__(self) -> None:
        self.settings = get_settings()

    def send(self, subject: str, html: str, text: str | None = None) -> bool:
        required = [
            self.settings.smtp_host,
            self.settings.smtp_username,
            self.settings.smtp_password,
            self.settings.report_email_to,
        ]
        if not all(required):
            return False

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = self.settings.smtp_username
        message["To"] = self.settings.report_email_to
        message.set_content(text or subject)
        message.add_alternative(html, subtype="html")

        with smtplib.SMTP(self.settings.smtp_host, self.settings.smtp_port) as server:
            server.starttls()
            server.login(self.settings.smtp_username, self.settings.smtp_password)
            server.send_message(message)
        return True
