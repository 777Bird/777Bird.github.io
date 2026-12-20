"""E-Mail-Versand fuer Passwort-Reset (SMTP optional, sonst Entwicklungs-Log)."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from .config import Config

logger = logging.getLogger("kknekki.mailer")


class Mailer:
    def __init__(self, config: Config) -> None:
        self.config = config

    def send_password_reset(self, to_email: str, username: str, reset_url: str) -> bool:
        """Sendet die Reset-E-Mail. Gibt True zurueck, wenn sie ueber SMTP rausging."""
        if not self.config.smtp_configured:
            if self.config.is_production:
                logger.error(
                    "Passwort-Reset angefordert, aber SMTP ist in Produktion nicht konfiguriert (KKNEKKI_SMTP_HOST)."
                )
            else:
                logger.warning("Passwort-Reset-Link fuer %s (Entwicklungsmodus): %s", to_email, reset_url)
            return False

        minutes = max(1, self.config.reset_ttl_seconds // 60)
        message = EmailMessage()
        message["Subject"] = "Passwort zurücksetzen – My KKNEKKI Collection"
        message["From"] = self.config.smtp_from
        message["To"] = to_email
        message.set_content(
            "\n".join(
                [
                    f"Hallo {username},",
                    "",
                    "für dein Konto bei My KKNEKKI Collection wurde ein neues Passwort angefordert.",
                    f"Öffne den folgenden Link, um dein Passwort zurückzusetzen (gültig für {minutes} Minuten):",
                    "",
                    reset_url,
                    "",
                    "Wenn du das nicht angefordert hast, kannst du diese E-Mail ignorieren.",
                    "Dein Passwort und deine Sammlung bleiben unverändert.",
                    "",
                    "Viele Grüße",
                    "My KKNEKKI Collection",
                ]
            )
        )

        try:
            if self.config.smtp_ssl:
                server: smtplib.SMTP = smtplib.SMTP_SSL(self.config.smtp_host, self.config.smtp_port, timeout=15)
            else:
                server = smtplib.SMTP(self.config.smtp_host, self.config.smtp_port, timeout=15)
            with server:
                server.ehlo()
                if self.config.smtp_starttls and not self.config.smtp_ssl:
                    server.starttls()
                    server.ehlo()
                if self.config.smtp_user:
                    server.login(self.config.smtp_user, self.config.smtp_password)
                server.send_message(message)
            logger.info("Passwort-Reset-E-Mail an %s versendet.", to_email)
            return True
        except Exception:  # noqa: BLE001 - Versandfehler darf den generischen API-Flow nicht brechen
            logger.exception("Passwort-Reset-E-Mail konnte nicht versendet werden.")
            return False
