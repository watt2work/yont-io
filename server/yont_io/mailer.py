"""Outgoing sign-in mail. Transports: `gmail_api` (HTTPS, production), `smtp` (tests and local) and `file`
(end-to-end tests on a loopback origin: appends "<address> <code>" lines to YONT_IO_E2E_MAIL_CODE_FILE).

The host blocks SMTP ports, so production sends the raw RFC 822 message through the Gmail API as an OAuth
user (refresh token). Neither the message body nor any token is ever logged.
"""

import base64
import binascii
import email
import email.policy
import json
import logging
import re
import smtplib
import ssl
import threading
import time
from contextlib import contextmanager
from email.headerregistry import Address
from email.message import EmailMessage

import httpx

from .config import settings

log = logging.getLogger("yont_io.mailer")
TIMEOUT = 6
SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
DEFAULT_TOKEN_URI = "https://oauth2.googleapis.com/token"

LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
ADDRESS = re.compile(rf"[A-Za-z0-9_+-]+(?:\.[A-Za-z0-9_+-]+)*@{LABEL}(?:\.{LABEL})+")

_lock = threading.Lock()
_token = {"key": None, "value": None, "expires": 0.0}
# Test seam: an `httpx` transport used for every Gmail and token request.
transport = None


class MailError(Exception):
    """A send failure. The message never carries credentials or the mail body."""


def plain_address(value):
    """The lower-case address. The local part takes letters, digits and . _ + -; anything else is a ValueError."""
    if len(value) > 254 or len(value.partition("@")[0]) > 64 or not ADDRESS.fullmatch(value):
        raise ValueError("Enter one email address")
    return value.lower()


def build(to, subject, text):
    message = EmailMessage()
    try:
        message["To"] = Address(addr_spec=plain_address(to))
    except ValueError:
        raise MailError("the recipient is not one plain address") from None
    message["From"] = settings.gmail_sender
    message["Subject"] = subject
    message.set_content(text)
    return message


def login_code_message(to, code):
    subject = f"yont.io giriş kodunuz / Your yont.io sign-in code: {code}"
    body = (
        f"yont.io giriş kodunuz:\n\n    {code}\n\nKod 10 dakika geçerlidir ve bir kez kullanılabilir. "
        "Bu girişi siz başlatmadıysanız bu iletiyi yok sayabilirsiniz.\n\n"
        f"Your yont.io sign-in code:\n\n    {code}\n\nThe code is valid for 10 minutes and works once. "
        "If you did not request it, you can ignore this message.\n"
    )
    return build(to, subject, body)


def _credentials():
    try:
        info = json.loads(base64.b64decode(settings.google_mail_credentials_b64, validate=True))
        required = {"refresh_token", "client_id", "client_secret"}
        if not isinstance(info, dict) or not required <= info.keys():
            raise ValueError
    except (binascii.Error, ValueError):
        raise MailError("invalid Gmail credentials") from None
    return info


def _access_token(client, info, force=False):
    key = info["refresh_token"][-12:] + info["client_id"]
    with _lock:
        if not force and _token["key"] == key and time.monotonic() < _token["expires"] - 60:
            return _token["value"]
        response = client.post(
            info.get("token_uri") or DEFAULT_TOKEN_URI,
            data={
                "grant_type": "refresh_token",
                "refresh_token": info["refresh_token"],
                "client_id": info["client_id"],
                "client_secret": info["client_secret"],
            },
        )
        if response.status_code != 200:
            raise MailError(f"token refresh failed http_{response.status_code}")
        data = response.json()
        lifetime = int(data.get("expires_in", 3600))
        _token.update(key=key, value=data["access_token"], expires=time.monotonic() + lifetime)
        return _token["value"]


def _gmail_send(message):
    info = _credentials()
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    with httpx.Client(timeout=TIMEOUT, transport=transport, trust_env=False) as client:
        for attempt in (0, 1):
            token = _access_token(client, info, force=attempt == 1)
            response = client.post(SEND_URL, headers={"Authorization": "Bearer " + token}, json={"raw": raw})
            if response.status_code != 401:
                break  # A 401 means the cached token expired early: refresh once and retry.
        if response.status_code != 200:
            raise MailError(f"gmail send failed http_{response.status_code}")


@contextmanager
def smtp_session(timeout=TIMEOUT):
    """An authenticated SMTP connection per the settings: the one place that decides STARTTLS and login."""
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=timeout) as smtp:
        smtp.ehlo()
        if settings.smtp_tls_required:
            smtp.starttls(context=ssl.create_default_context(cafile=settings.smtp_ca_file or None))
            smtp.ehlo()
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        yield smtp


def _smtp_send(message):
    with smtp_session() as smtp:
        smtp.send_message(message)


def _file_send(message):
    """Test transport: record the numeric code of the message against its recipient."""
    found = re.search(r"^    (\d{6})\s*$", message.get_content(), re.MULTILINE)
    if not settings.mail_code_file or not found:
        raise MailError("file transport needs YONT_IO_E2E_MAIL_CODE_FILE and a code")
    with open(settings.mail_code_file, "a", encoding="utf-8") as sink:
        sink.write(f"{message['To']} {found.group(1)}" + chr(10))


def check_recipient(message):
    """The message as it is sent names exactly one recipient."""
    sent = email.message_from_bytes(message.as_bytes(), policy=email.policy.default)
    found = [a.addr_spec for name in ("To", "Cc", "Bcc") for header in sent.get_all(name, []) for a in header.addresses]
    if len(found) != 1 or not ADDRESS.fullmatch(found[0]):
        raise MailError("the message needs exactly one recipient")


def send(message):
    """Deliver `message`; raises MailError on any failure."""
    try:
        check_recipient(message)
        if settings.mail_transport == "gmail_api":
            _gmail_send(message)
        elif settings.mail_transport == "smtp":
            _smtp_send(message)
        elif settings.mail_transport == "file":
            _file_send(message)
        else:
            raise MailError("unknown mail transport")
    except MailError:
        raise
    except (httpx.HTTPError, OSError, smtplib.SMTPException, KeyError, ValueError) as error:
        raise MailError(type(error).__name__) from None


def send_login_code(to, code):
    """Background task: a failed delivery is logged without the code and never reaches the caller."""
    try:
        send(login_code_message(to, code))
    except MailError as error:
        log.warning("login mail not delivered: %s", error)
