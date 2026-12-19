"""Envoi d'e-mails par SMTP (Brevo ou autre). Sans SMTP configuré, le message est écrit dans le journal."""

import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger("mind_the_gap.mail")


def send_mail(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        # Mode développement : le lien apparaît dans le journal du serveur
        log.warning("SMTP non configuré, e-mail non envoyé.\nÀ : %s\nObjet : %s\n\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"] = s.mail_from or s.smtp_user
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError):
        # Le lien reste copiable par l'admin : on n'interrompt pas l'action
        log.exception("Échec d'envoi de l'e-mail « %s »", subject)


def invitation_mail(first_name: str, link: str, hours: int) -> tuple[str, str]:
    hello = f"Hello {first_name}," if first_name else "Hello,"
    body = f"""{hello}

You have been invited to Mind the Gap, a personal English speaking coach.
Vous êtes invité·e à utiliser Mind the Gap, un coach personnel d'anglais oral.

Open this link to activate your account (valid {hours} hours, single use):
Ouvrez ce lien pour activer votre compte (valable {hours} heures, une seule fois) :

{link}

Your recordings are transcribed on our server and the text is sent to Anthropic's Claude API to be corrected.
Vos enregistrements sont transcrits sur notre serveur et le texte est envoyé à l'API Claude d'Anthropic pour être corrigé.
"""
    return "Your Mind the Gap invitation / Votre invitation", body


def reset_mail(link: str, minutes: int) -> tuple[str, str]:
    body = f"""Hello,

A password reset was requested for your Mind the Gap account.
Une réinitialisation du mot de passe a été demandée pour votre compte Mind the Gap.

Open this link to get a new password (valid {minutes} minutes, single use):
Ouvrez ce lien pour obtenir un nouveau mot de passe (valable {minutes} minutes, une seule fois) :

{link}

If you didn't ask for it, ignore this email: your current password still works.
Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : votre mot de passe actuel reste valable.
"""
    return "Mind the Gap: new password / nouveau mot de passe", body
