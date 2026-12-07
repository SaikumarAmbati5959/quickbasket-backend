
import smtplib
import ssl
import logging

from email.message import EmailMessage

from app.modules.admin.config import settings


logger = logging.getLogger(__name__)


def _send_email(
    recipient_email: str,
    subject: str,
    body: str,
) -> None:
    """Send an email using the configured SMTP server."""

    if not settings.SMTP_HOST:
        raise RuntimeError("SMTP host is not configured")

    if not settings.SMTP_FROM_EMAIL:
        raise RuntimeError("SMTP sender email is not configured")

    if bool(settings.SMTP_USERNAME) != bool(settings.SMTP_PASSWORD):
        raise RuntimeError(
            "Both SMTP username and password must be configured"
        )

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = recipient_email
    message.set_content(body)

    context = ssl.create_default_context()

    with smtplib.SMTP(
        settings.SMTP_HOST,
        settings.SMTP_PORT,
        timeout=20,
    ) as smtp:
        smtp.ehlo()

        if settings.SMTP_USE_TLS:
            smtp.starttls(context=context)
            smtp.ehlo()

        if settings.SMTP_USERNAME:
            smtp.login(
                settings.SMTP_USERNAME,
                settings.SMTP_PASSWORD,
            )

        smtp.send_message(message)


def send_password_reset_email(
    recipient_email: str,
    reset_url: str,
) -> None:
    """Send a password reset verification link."""

    body = f"""Hello,

We received a request to reset your QuickBasket Admin account password.

Use the link below to reset your password:

{reset_url}

This link expires in
{settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES} minutes.

If you did not request this password reset, please ignore this email.

For security reasons, do not share this link with anyone.

Regards,
QuickBasket Support Team
"""

    _send_email(
        recipient_email=recipient_email,
        subject="QuickBasket - Password Reset",
        body=body,
    )


def send_email_change_verification_email(
    recipient_email: str,
    verification_url: str,
) -> None:
    """Send or display an email address change verification link."""

    body = f"""Hello,

A request was made to change the email address associated with your
QuickBasket Admin account.

Click the link below to verify this email address:

{verification_url}

If you did not request this change, please ignore this email and
contact your administrator.

For security reasons, do not share this link with anyone.

Regards,
QuickBasket Support Team
"""

    # Development-only fallback when SMTP is not configured.
    if (
        settings.APP_ENV.lower() == "development"
        and not settings.SMTP_HOST
        and not settings.SMTP_FROM_EMAIL
    ):
        print("\n" + "=" * 65)
        print("QUICKBASKET - DEVELOPMENT EMAIL VERIFICATION")
        print("=" * 65)
        print(f"Recipient: {recipient_email}")
        print(f"Subject: QuickBasket - Verify Your New Email Address")
        print("\nVerification link:")
        print(verification_url)
        print("=" * 65 + "\n")
        return

    _send_email(
        recipient_email=recipient_email,
        subject="QuickBasket - Verify Your New Email Address",
        body=body,
    )
