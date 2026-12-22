from email.message import EmailMessage
from email.utils import formataddr
import html
import json
import smtplib
import ssl
import urllib.error
import urllib.request


class EmailDeliveryError(RuntimeError):
    """Raised when sending an email via Resend or SMTP fails."""


def _resolve_sender(config: dict) -> tuple[str, str]:
    from_email = str(
        config.get("EMAIL_FROM")
        or config.get("SMTP_FROM_EMAIL")
        or config.get("SMTP_USERNAME")
        or ""
    ).strip()
    from_name = str(
        config.get("EMAIL_FROM_NAME")
        or config.get("SMTP_FROM_NAME")
        or "HallBeacon"
    ).strip()
    return from_name, from_email


def get_email_provider(config: dict) -> str | None:
    """Return active email provider ('resend' or 'smtp') or None if unconfigured."""
    _, from_email = _resolve_sender(config)
    if str(config.get("RESEND_API_KEY") or "").strip() and from_email:
        return "resend"
    if str(config.get("SMTP_HOST") or "").strip() and from_email:
        return "smtp"
    return None


def is_smtp_configured(config: dict) -> bool:
    """Backward-compatible helper returning True when either Resend or SMTP is configured."""
    return get_email_provider(config) is not None


def _send_via_resend(
    config: dict,
    *,
    from_header: str,
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: str,
) -> None:
    api_key = str(config.get("RESEND_API_KEY") or "").strip()
    api_url = str(config.get("RESEND_API_URL") or "https://api.resend.com/emails").strip()
    timeout = int(config.get("SMTP_TIMEOUT_SECONDS", 10))

    payload = json.dumps(
        {
            "from": from_header,
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": plain_body,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        api_url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "HallBeacon/1.1",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            if status < 200 or status >= 300:
                raise EmailDeliveryError(f"Resend API returned HTTP {status}.")
    except urllib.error.HTTPError as exc:
        err_msg = exc.reason
        try:
            body = exc.read().decode("utf-8", errors="replace")
            parsed = json.loads(body)
            if isinstance(parsed, dict) and parsed.get("message"):
                err_msg = str(parsed["message"])
        except Exception:
            pass
        raise EmailDeliveryError(f"Resend API error ({exc.code}): {err_msg}") from exc
    except Exception as exc:
        raise EmailDeliveryError(f"Resend delivery failed: {exc}") from exc


def _send_via_smtp(
    config: dict,
    *,
    from_header: str,
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: str,
) -> None:
    host = str(config["SMTP_HOST"]).strip()
    port = int(config.get("SMTP_PORT", 587))
    smtp_user = str(config.get("SMTP_USERNAME") or "").strip()
    smtp_password = str(config.get("SMTP_PASSWORD") or "")
    use_ssl = bool(config.get("SMTP_USE_SSL", False))
    use_tls = bool(config.get("SMTP_USE_TLS", True)) and not use_ssl
    timeout = int(config.get("SMTP_TIMEOUT_SECONDS", 10))

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_header
    msg["To"] = to_email
    msg.set_content(plain_body)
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


def send_recovery_email(
    config: dict,
    *,
    to_email: str,
    display_name: str,
    username: str,
    reset_url: str,
    expires_minutes: int = 60,
) -> None:
    provider = get_email_provider(config)
    if not provider:
        raise EmailDeliveryError("Email delivery is not configured on the server.")
    if not to_email or "@" not in to_email:
        raise EmailDeliveryError("Recipient email address is invalid.")

    from_name, from_email = _resolve_sender(config)
    product_name = from_name or "HallBeacon"
    from_header = formataddr((product_name, from_email)) if product_name else from_email
    subject = f"Password Recovery — {product_name}"

    plain_body = (
        f"Hello {display_name},\n\n"
        f"A super admin unlocked your {product_name} account (@{username}) and generated a "
        f"one-time password recovery link for you.\n\n"
        f"Use the link below within {expires_minutes} minutes to set your new password:\n"
        f"{reset_url}\n\n"
        f"This link can only be used once. If you did not expect this message, please contact your "
        f"church systems administrator.\n"
    )

    safe_name = html.escape(display_name)
    safe_username = html.escape(username)
    safe_product = html.escape(product_name)
    safe_url = html.escape(reset_url, quote=True)
    html_body = f"""<!DOCTYPE html>
<html lang="en">
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;background:#f8fafc;color:#0f172a;padding:24px;">
  <div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:28px;">
    <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">{safe_product} — Password Recovery</h2>
    <p style="margin:0 0 14px;font-size:14px;line-height:1.5;color:#334155;">
      Hello <strong>{safe_name}</strong>, a super admin unlocked your {safe_product} account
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

    if provider == "resend":
        _send_via_resend(
            config,
            from_header=from_header,
            to_email=to_email,
            subject=subject,
            plain_body=plain_body,
            html_body=html_body,
        )
    else:
        _send_via_smtp(
            config,
            from_header=from_header,
            to_email=to_email,
            subject=subject,
            plain_body=plain_body,
            html_body=html_body,
        )
