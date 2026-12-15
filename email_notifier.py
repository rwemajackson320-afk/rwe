import smtplib
from email.message import EmailMessage
from typing import Any, Dict, Tuple
import streamlit as st


def send_pollution_report_email(report: Dict[str, Any]) -> Tuple[bool, str]:
    try:
        email_cfg = st.secrets.get("email", {})
        smtp_server = str(email_cfg.get("smtp_server", "smtp.gmail.com")).strip()
        smtp_port = int(email_cfg.get("smtp_port", 465))
        sender_email = str(email_cfg.get("sender_email", "")).strip()
        app_password = str(email_cfg.get("sender_app_password", "")).strip()
        agency_email = str(email_cfg.get("agency_email", "")).strip()
    except Exception as exc:
        return False, f"Ikibazo mu gusoma st.secrets: {exc}"

    if not sender_email or not app_password or not agency_email:
        return False, "Amakuru ya [email] ntari yuzuye muri Streamlit Secrets."

    report_id = report.get("report_id", "N/A")
    location = report.get("location", "Unknown")
    factory = report.get("source_or_factory", "Unspecified")
    risk_level = report.get("risk_level", "High")
    volume_l = report.get("estimated_volume_l", "N/A")
    gps = report.get("gps", "Not provided")
    timestamp = report.get("timestamp", "N/A")
    reporter = report.get("reporter", "Anonymous")
    description = report.get("description", "")
    filtration_steps = report.get("filtration_plan", [])

    steps_text = (
        "\n".join(f"  - {s}" for s in filtration_steps)
        if filtration_steps
        else "  - Standard filtration review"
    )

    subject = f"[SewageLens AI] Raporo y'Amazi Mabi ({report_id}) - {location} [{risk_level}]"

    body = (
        f"Muraho ikigo gishinzwe gukurikirana amazi n'ibidukikije,\n\n"
        f"Raporo nshya y'ibyangiza amazi / imyanda yoherejwe binyuze muri SewageLens AI:\n\n"
        f"- Kode ya Raporo (ID): {report_id}\n"
        f"- Igihe: {timestamp}\n"
        f"- Aho byabereye: {location}\n"
        f"- Uruganda / Aho bituruka: {factory}\n"
        f"- GPS: {gps}\n"
        f"- Urwego rw'umwanda: {risk_level}\n"
        f"- Ingano yagereranyijwe: ~{volume_l} L\n"
        f"- Utanze raporo: {reporter}\n\n"
        f"Ibisobanuro:\n{description or 'Nta bisobanuro byanditswe.'}\n\n"
        f"Intambwe za Filtration zisabwa:\n{steps_text}\n\n"
        f"Murakoze,\nSewageLens AI System"
    )

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender_email
    msg["To"] = agency_email
    msg.set_content(body)

    try:
        with smtplib.SMTP_SSL(smtp_server, smtp_port, timeout=15) as server:
            server.login(sender_email, app_password)
            server.send_message(msg)
        return True, f"Email yoherejwe neza kuri {agency_email}."
    except Exception as exc:
        return False, f"Kohereza email byanze: {exc}"