import json
import os
import smtplib
import socket
import ssl
import urllib.request
from email.message import EmailMessage
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _resolve_smtp_host(host: str = "smtp.gmail.com") -> str:
    try:
        return socket.gethostbyname(host)
    except Exception:
        try:
            url = f"https://dns.google/resolve?name={host}&type=A"
            data = json.loads(urllib.request.urlopen(url, timeout=5).read().decode("utf-8"))
            for ans in data.get("Answer", []):
                if ans.get("type") == 1:
                    return ans["data"]
        except Exception:
            pass
    return host


class _DoHSMTP_SSL(smtplib.SMTP_SSL):
    def __init__(self, target_ip: str, server_hostname: str, port: int = 465, context=None, timeout: int = 12):
        self._target_ip = target_ip
        self._server_hostname = server_hostname
        super().__init__(host=server_hostname, port=port, context=context, timeout=timeout)

    def _get_socket(self, host, port, timeout):
        raw_sock = socket.create_connection((self._target_ip, port), timeout)
        return self.context.wrap_socket(raw_sock, server_hostname=self._server_hostname)


class _DoHSMTP(smtplib.SMTP):
    def __init__(self, target_ip: str, server_hostname: str, port: int = 587, timeout: int = 12):
        self._target_ip = target_ip
        self._server_hostname = server_hostname
        super().__init__(host=server_hostname, port=port, timeout=timeout)

    def _get_socket(self, host, port, timeout):
        return socket.create_connection((self._target_ip, port), timeout)


def send_email_alert(subject: str, body: str) -> None:
    """Sends instant trade and risk alerts via Gmail SMTP (465 SSL with 587 STARTTLS fallback)."""
    sender = (
        os.environ.get("GMAIL_SENDER")
        or os.environ.get("GMAIL_USER")
        or "bamideleadedeji2000@gmail.com"
    ).strip()
    app_password = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    recipient = (os.environ.get("ALERT_EMAIL_TO") or sender).strip()

    if not sender or not app_password:
        print("  [INFO] Gmail credentials missing; skipping email alert.")
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"FQRE v3.4 Quant Desk <{sender}>"
    msg["To"] = recipient
    msg.set_content(body)

    target_ip = _resolve_smtp_host("smtp.gmail.com")
    context = ssl.create_default_context()

    try:
        with _DoHSMTP_SSL(target_ip, "smtp.gmail.com", port=465, context=context, timeout=12) as server:
            server.ehlo()
            server.login(sender, app_password)
            server.send_message(msg)
        print(f"  [EMAIL SENT] Alert delivered to {recipient} (SSL:465)")
        return
    except Exception as ssl_exc:
        try:
            with _DoHSMTP(target_ip, "smtp.gmail.com", port=587, timeout=12) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(sender, app_password)
                server.send_message(msg)
            print(f"  [EMAIL SENT] Alert delivered to {recipient} (STARTTLS:587)")
            return
        except Exception as tls_exc:
            print(f"  [WARN] Email alert failed (465: {ssl_exc} | 587: {tls_exc})")
