"""
JARVIS Email Automator — Send, read, and auto-reply to emails.

Supports SMTP (send) and IMAP (read) for Gmail, Outlook, and custom servers.
Uses LLM for smart reply drafting when available.
"""
import asyncio
import email
import imaplib
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Pre-configured providers
PROVIDERS = {
    "gmail": {
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 587,
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
    },
    "outlook": {
        "smtp_host": "smtp-mail.outlook.com",
        "smtp_port": 587,
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
    },
}


class EmailAutomator:
    """Send, read, and auto-compose emails."""

    def __init__(self, memory_manager=None, llm_chat=None):
        self.memory = memory_manager
        self.llm_chat = llm_chat

        self.email_address = (os.getenv("EMAIL_ADDRESS") or "").strip()
        self.email_password = (os.getenv("EMAIL_PASSWORD") or "").strip()
        provider_name = (os.getenv("EMAIL_PROVIDER") or "gmail").strip().lower()
        provider = PROVIDERS.get(provider_name, PROVIDERS["gmail"])

        self.smtp_host = os.getenv("SMTP_HOST", provider["smtp_host"])
        self.smtp_port = int(os.getenv("SMTP_PORT", str(provider["smtp_port"])))
        self.imap_host = os.getenv("IMAP_HOST", provider["imap_host"])
        self.imap_port = int(os.getenv("IMAP_PORT", str(provider["imap_port"])))

    def is_available(self) -> bool:
        return bool(self.email_address and self.email_password)

    # ---- Send ---------------------------------------------------------------

    async def send_email(
        self,
        to: str,
        subject: str,
        body: str,
        *,
        html: bool = False,
        cc: Optional[str] = None,
        attachments: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Send an email via SMTP."""
        if not self.is_available():
            return {"success": False, "error": "Email credentials not configured (EMAIL_ADDRESS / EMAIL_PASSWORD)"}

        try:
            msg = MIMEMultipart()
            msg["From"] = self.email_address
            msg["To"] = to
            msg["Subject"] = subject
            if cc:
                msg["Cc"] = cc

            content_type = "html" if html else "plain"
            msg.attach(MIMEText(body, content_type, "utf-8"))

            # Attachments
            for file_path in (attachments or []):
                p = Path(file_path)
                if p.is_file():
                    part = MIMEBase("application", "octet-stream")
                    part.set_payload(p.read_bytes())
                    encoders.encode_base64(part)
                    part.add_header("Content-Disposition", f"attachment; filename={p.name}")
                    msg.attach(part)

            recipients = [to] + ([cc] if cc else [])

            def _send():
                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.ehlo()
                    server.starttls()
                    server.login(self.email_address, self.email_password)
                    server.sendmail(self.email_address, recipients, msg.as_string())

            await asyncio.to_thread(_send)

            return {"success": True, "to": to, "subject": subject}

        except Exception as e:
            logger.error("Email send failed: %s", e)
            return {"success": False, "error": str(e)}

    # ---- Read ---------------------------------------------------------------

    async def read_inbox(
        self,
        folder: str = "INBOX",
        limit: int = 10,
        unread_only: bool = True,
    ) -> Dict[str, Any]:
        """Read emails from the inbox via IMAP."""
        if not self.is_available():
            return {"success": False, "error": "Email credentials not configured"}

        try:
            def _read():
                mail = imaplib.IMAP4_SSL(self.imap_host, self.imap_port)
                mail.login(self.email_address, self.email_password)
                mail.select(folder)

                status, data = mail.search(None, "UNSEEN" if unread_only else "ALL")
                ids = data[0].split()
                ids = ids[-limit:]  # latest N

                messages = []
                for eid in reversed(ids):
                    _, msg_data = mail.fetch(eid, "(RFC822)")
                    raw = msg_data[0][1]
                    msg = email.message_from_bytes(raw)

                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            if part.get_content_type() == "text/plain":
                                body = part.get_payload(decode=True).decode("utf-8", errors="replace")
                                break
                    else:
                        body = msg.get_payload(decode=True).decode("utf-8", errors="replace")

                    messages.append({
                        "from": msg.get("From", ""),
                        "subject": msg.get("Subject", ""),
                        "date": msg.get("Date", ""),
                        "body": body[:500],
                    })

                mail.logout()
                return messages

            messages = await asyncio.to_thread(_read)

            return {
                "success": True,
                "messages": messages,
                "count": len(messages),
                "folder": folder,
            }

        except Exception as e:
            logger.error("Email read failed: %s", e)
            return {"success": False, "error": str(e)}

    # ---- Smart reply --------------------------------------------------------

    async def draft_reply(
        self,
        original_subject: str,
        original_body: str,
        instruction: str = "Write a professional reply",
    ) -> Dict[str, Any]:
        """Use LLM to draft a reply to an email."""
        if not self.llm_chat or not self.llm_chat.is_available():
            return {"success": False, "error": "LLM not available for drafting"}

        prompt = (
            f"You are drafting a professional email reply.\n\n"
            f"Original subject: {original_subject}\n"
            f"Original message:\n{original_body[:1000]}\n\n"
            f"Instruction: {instruction}\n\n"
            f"Write only the reply body (no subject line, no greeting like 'Dear X' unless needed)."
        )

        result = await self.llm_chat.chat(prompt, max_tokens=512)
        if result.get("success"):
            return {
                "success": True,
                "draft": result["text"],
                "subject": f"Re: {original_subject}",
            }
        return {"success": False, "error": result.get("error", "LLM failed")}
