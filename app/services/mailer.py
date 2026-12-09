from email.message import EmailMessage
from email.utils import formataddr
import html
import smtplib
import ssl


class EmailDeliveryError(RuntimeError):
    """Raised when sending an email via SMTP fails."""


def is_smtp_configured(config: dict) -> bool:
    host = str(config.get("SMTP_HOST") or "").strip()
    sender = str(config.get("SMTP_FROM_EMAIL") or config.get("SMTP_USERNAME") or "").strip()
    return bool(host and sender)


def send_recovery_email(
    config: dict,
    *,
    to_email: str,
    display_name: str,
    username: str,
    reset_url: str,
    expires_minutes: int = 60,
) -> None:
    if not is_smtp_configured(config):
        raise EmailDeliveryError("SMTP is not configured on the server.")
    if not to_email or "@" not in to_email:
        raise EmailDeliveryError("Recipient email address is invalid.")

    host = str(config["SMTP_HOST"]).strip()
    port = int(config.get("SMTP_PORT", 587))
    smtp_user = str(config.get("SMTP_USERNAME") or "").strip()
    smtp_password = str(config.get("SMTP_PASSWORD") or "")
    from_email = str(config.get("SMTP_FROM_EMAIL") or smtp_user).strip()
    from_name = str(config.get("SMTP_FROM_NAME") or "LBC Classroom Signs").strip()
    use_ssl = bool(config.get("SMTP_USE_SSL", False))
    use_tls = bool(config.get("SMTP_USE_TLS", True)) and not use_ssl
    timeout = int(config.get("SMTP_TIMEOUT_SECONDS", 10))

    msg = EmailMessage()
    msg["Subject"] = "Password Recovery — LBC Classroom Signs"
    msg["From"] = formataddr((from_name, from_email)) if from_name else from_email
    msg["To"] = to_email

    plain_body = (
        f"Hello {display_name},\n\n"
        f"A super admin unlocked your LBC Classroom Signs account (@{username}) and generated a "
        f"one-time password recovery link for you.\n\n"
        f"Use the link below within {expires_minutes} minutes to set your new password:\n"
        f"{reset_url}\n\n"
        f"This link can only be used once. If you did not expect this message, please contact your "
        f"church systems administrator.\n"
    )
    msg.set_content(plain_body)

    safe_name = html.escape(display_name)
    safe_username = html.escape(username)
    safe_url = html.escape(reset_url, quote=True)
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;">
  <div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:28px;">
    <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">LBC Classroom Signs — Password Recovery</h2>
    <p style="margin:0 0 14px;font-size:14px;line-height:1.5;color:#334155;">
      Hello <strong>{safe_name}</strong>, a super admin unlocked your staff account
      (<code>@{safe_username}</code>) and sent you a one-time recovery link.
    </p>
    <p style="margin:20px 0;">
      <a href="{safe_url}" style="display:inline-block;background:#4f46e5;color:#ffffff;text-decoration:none;font-weight:600;font-size:14px;padding:12px 20px;border-radius:10px;">
        Set New Password
      </a>
    </p>
    <p style="margin:0 0 10px;font-size:12px;color:#64748b;">
      This single-use link expires in <strong>{expires_minutes} minutes</strong>. If the button does not work, paste this URL into your browser:
    </p>
    <p style="margin:0;font-size:12px;word-break:break-all;color:#475569;">{safe_url}</p>
  </div>
</body>
</html>"""
    msg.add_alternative(html_body, subtype="html")

    ssl_context = ssl.create_default_context()
    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=timeout, context=ssl_context) as smtp:
                if smtp_user:
                    smtp.login(smtp_user, smtp_password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=timeout) as smtp:
                smtp.ehlo()
                if use_tls:
                    smtp.starttls(context=ssl_context)
                    smtp.ehlo()
                if smtp_user:
                    smtp.login(smtp_user, smtp_password)
                smtp.send_message(msg)
    except Exception as exc:
        raise EmailDeliveryError(f"SMTP delivery failed: {exc}") from exc
