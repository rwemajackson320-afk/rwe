import datetime
import hashlib
import io
import json
import os
import re
import uuid
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw
import streamlit as st

from email_notifier import send_pollution_report_email


USERS_FILE = "users.json"
REPORTS_FILE = "reports.json"
CHATS_FILE = "account_chats.json"

AGENCIES: List[str] = [
    "REMA (Rwanda Environment Management Authority)",
    "RWB (Rwanda Water Resources Board)",
    "RURA (Rwanda Utilities Regulatory Authority)",
    "WASAC (Water and Sanitation Corporation)",
    "Ubuyobozi bw'Ibanze (Akarere / Umurenge)",
]

POLLUTION_SOURCES: List[str] = [
    "Amazi ajya mu nganda / Imyanda y'inganda (Industrial water / effluent)",
    "Amazi mabi yo mu ngo n'imijyi (Domestic sewage / urban runoff)",
    "Ubuhinzi n'ubworozi (Agricultural runoff / livestock waste)",
    "Isuri n'ubutaka bwatembanywe (Erosion / high turbidity)",
    "Ibindi bitaramenyekana (Unspecified)",
]


def _load_json_dict(filepath: str) -> Dict[str, Any]:
    if not os.path.exists(filepath):
        return {}
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json_dict(data: Dict[str, Any], filepath: str) -> None:
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _load_reports(filepath: str = REPORTS_FILE) -> List[Dict[str, Any]]:
    if not os.path.exists(filepath):
        return []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_reports(reports: List[Dict[str, Any]], filepath: str = REPORTS_FILE) -> None:
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(reports, f, indent=2, ensure_ascii=False)


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def render_auth_panel() -> Optional[Dict[str, Any]]:
    if "auth_user" in st.session_state and isinstance(st.session_state["auth_user"], dict):
        return st.session_state["auth_user"]

    st.subheader("Injira muri Account yawe (Log in / Sign up)")
    st.caption(
        "Kora account nshya (Sign up) cyangwa winjire (Log in) ukoresheje email yawe "
        "kugira ngo chat mwagiranye ibikwe mu account yawe kandi raporo zigende zifite email yawe."
    )

    tab_login, tab_signup = st.tabs(["Log in", "Sign up (Kora Account)"])
    users = _load_json_dict(USERS_FILE)

    with tab_login:
        with st.form("login_form"):
            login_email = st.text_input("Email yawe", placeholder="urugero@gmail.com")
            login_password = st.text_input("Password", type="password")
            login_btn = st.form_submit_button("Log in")

        if login_btn:
            norm_email = _normalize_email(login_email)
            if not norm_email or not login_password:
                st.error("Nyamuneka shyiramo email na password.")
            elif norm_email not in users:
                st.error(
                    "Iyi email nta account ifite. Kanda kuri 'Sign up (Kora Account)' ubanze uyikore."
                )
            else:
                record = users[norm_email]
                expected_hash = _hash_password(login_password, record.get("salt", ""))
                if expected_hash == record.get("password_hash"):
                    user_info = {
                        "email": norm_email,
                        "name": record.get("name", norm_email.split("@")[0]),
                    }
                    st.session_state["auth_user"] = user_info
                    st.success(f"Murakaza neza, {user_info['name']}!")
                    st.rerun()
                else:
                    st.error("Password si yo. Ongera ugerageze.")

    with tab_signup:
        with st.form("signup_form"):
            signup_name = st.text_input("Amazina yawe", placeholder="Urugero: Rwema Jackson")
            signup_email = st.text_input("Email yawe", placeholder="urugero@gmail.com")
            signup_password = st.text_input("Hanga Password (nibura inyuguti 6)", type="password")
            signup_confirm = st.text_input("Emeza Password", type="password")
            signup_btn = st.form_submit_button("Sign up (Fungura Account)")

        if signup_btn:
            norm_email = _normalize_email(signup_email)
            if not signup_name.strip() or not norm_email or not signup_password:
                st.error("Nyamuneka uzuza amazina, email na password.")
            elif not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", norm_email):
                st.error("Nyamuneka andika email yuzuye kandi yemewe (urugero: izina@gmail.com).")
            elif len(signup_password) < 6:
                st.error("Password igomba kuba ifite nibura inyuguti 6.")
            elif signup_password != signup_confirm:
                st.error("Password zombi ntizihuye.")
            elif norm_email in users:
                st.warning("Iyi email isanzwe ifite account. Koresha 'Log in'.")
            else:
                salt = uuid.uuid4().hex
                users[norm_email] = {
                    "name": signup_name.strip(),
                    "email": norm_email,
                    "salt": salt,
                    "password_hash": _hash_password(signup_password, salt),
                    "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
                }
                _save_json_dict(users, USERS_FILE)

                chats_db = _load_json_dict(CHATS_FILE)
                if norm_email not in chats_db:
                    chats_db[norm_email] = [
                        {
                            "sender": "SewageLens AI",
                            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "text": (
                                f"Muraho {signup_name.strip()}! Account yawe ya SewageLens AI yatangiye. "
                                "Fata ifoto (Take Photo) cyangwa uyipakire (Upload Photo) tukubwire ikigero "
                                "cy'ubwandu, ingano y'amazi yagereranyijwe, n'uburyo bwo kuyungurura "
                                "hamwe n'amafoto y'intambwe za filtration, hanyuma ureporte abakora "
                                "water pollution."
                            ),
                        }
                    ]
                    _save_json_dict(chats_db, CHATS_FILE)

                user_info = {"email": norm_email, "name": signup_name.strip()}
                st.session_state["auth_user"] = user_info
                st.success("Account yakozwe neza kandi wahise winjiramo!")
                st.rerun()

    return None


def _append_account_chat(user_email: str, sender: str, text: str) -> None:
    norm_email = _normalize_email(user_email)
    chats_db = _load_json_dict(CHATS_FILE)
    history = chats_db.get(norm_email, [])
    if not isinstance(history, list):
        history = []
    history.append(
        {
            "sender": sender,
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "text": text,
        }
    )
    chats_db[norm_email] = history
    _save_json_dict(chats_db, CHATS_FILE)


def _generate_ai_assistant_reply(prompt: str, user_email: str) -> str:
    """
    AI y'imbere muri app isubiza utubazo dutandukanye tw'umukoresha
    kandi ikifashisha isesengura riri muri session_state niba rihari.
    """
    q = prompt.strip()
    ql = q.lower()

    last_risk = st.session_state.get("analyzed_risk")
    last_vol = st.session_state.get("analyzed_volume_l")
    last_clarity = st.session_state.get("analyzed_clarity_score")

    context_note = ""
    if last_risk is not None and last_vol is not None:
        context_note = (
            f" (Dushingiye ku ifoto iheruka gusesengurwa: ikigero cy'ubwandu ni {last_risk}, "
            f"clarity ni {last_clarity}%, naho ingano yagereranyijwe ni ~{last_vol} L.)"
        )

    if any(k in ql for k in ["filter", "filtration", "yungurur", "umusenyi", "amakara", "carbon", "boil", "kubiz"]):
        return (
            "Kugira ngo uyungurure (filtration) amazi yanduye mu buryo bufite umutekano:"
            "\n1. **Coarse screening:** Kuramo imyanda minini (amashashi, ibyatsi, amabuye mato) hakoreshejwe urushundura cyangwa akayunguruzo kanini."
            "\n2. **Sedimentation:** Reka amazi atuze mu kidendezi cyangwa indobo kugira ngo ibitaka n'imyanda iremereye bijye hasi."
            "\n3. **Sand & Activated Carbon filtration:** Yanyuze amazi mu mucanga usukuye n'amakara (activated carbon) kugira ngo agabanuke impumuro, amabara, n'imyanda mito."
            "\n4. **Disinfection / Boiling:** Biza amazi neza cyangwa ukoreshe umuti wemewe wo kwica udukoko mbere yo kuyanywa."
            + context_note
        )

    if any(k in ql for k in ["50l", "50 l", "ingano", "liter", "litiro", "gererany", "estimate", "volume"]):
        return (
            "Ingano y'amazi yagereranyijwe (~L) ntigomba guhora ari 50 L: ibarwa hashingiwe ku "
            "bwinshi bw'amabara y'umwanda/ibondo mu ifoto n'ubumwe bw'ubwandu (*clarity score*). "
            "Iyo ubwandu buri hasi cyangwa buringaniye, ingano yagereranyijwe iba nto cyangwa "
            "iringaniye (urugero ~6 L – 32 L), naho ~35 L – 50 L igaragara gusa iyo ubwandu "
            "bukabije cyane ku gice kinini cy'ifoto."
            + context_note
        )

    if any(k in ql for k in ["rema", "rwb", "rura", "wasac", "ikigo", "byaha", "offender", "pollution", "nganda", "report"]):
        return (
            "Mu Rwanda, ibibazo by'ihumana ry'amazi (*water pollution*) n'amazi ajya mu nganda "
            "bishobora kumenyekanishwa ku bigo bikurikirana amazi n'ibidukikije nka **REMA**, "
            "**RWB**, **RURA**, **WASAC**, cyangwa **Ubuyobozi bw'Ibanze**. "
            "Mu gice cya 4, iyo ukoresheje buto ya *2 Tasks*, app ihita itegura uburyo bwo "
            "kuyungurura (*Task 1*) ikanohereza raporo y'abakora water pollution yitiriwe "
            "**SewageLens AI** ikoresheje email yawe (*Task 2*)."
            + context_note
        )

    if any(k in ql for k in ["ifoto", "photo", "camera", "upload", "sesengur", "turbidity", "ubwandu", "risk"]):
        return (
            "Ushobora gupakira ifoto (**Upload Photo**) cyangwa gufata ifoto ako kanya (**Take Photo**) "
            "mu gice cya 1. Sisitemu ipima *clarity score* n'ubwinshi bw'amabara y'umwanda/ibondo, "
            "ikaguhitiramo ikigero cy'ubwandu (*Low / Moderate / High*), ingano yagereranyijwe (~L), "
            "intambwe za *filtration*, n'amafoto/diagrams y'izo ntambwe."
            + context_note
        )

    if any(k in ql for k in ["muraho", "hi", "hello", "amakuru", "bite", "uri nde", "uwuhe"]):
        return (
            f"Muraho! Ndi **SewageLens AI Assistant** muri account yawe ({user_email}). "
            "Nshobora kugufasha gusubiza ibibazo byose bijyanye no gusuzuma amazi yanduye, "
            "kubara ingano n'ubwandu, gukora *filtration* n'amafoto y'intambwe zayo, "
            "no kureportinga abakora *water pollution* ku bigo bibishinzwe. Umbaze icyo wifuza!"
        )

    return (
        f"Ku kibazo cyawe kijyanye na **'{q}'**: muri *SewageLens AI*, buri sesengura rihuza "
        "ubuziranenge bw'amazi bigaragara ku ifoto, uburyo bwo kuyungurura (*filtration*) "
        "hamwe n'amafoto y'intambwe zabyo, no kumenyekanisha abakora *water pollution* "
        "ku bigo bibishinzwe. Niba ushaka ko nkwibande ku kintu kimwe (urugero: *filtration*, "
        "ibigo bya Leta, cyangwa imibare y'isesengura), mbwira neza ndagisobanurira mu buryo burambuye."
        + context_note
    )


def render_account_chat_panel(user_email: str) -> None:
    norm_email = _normalize_email(user_email)
    st.markdown("### 3. Chat Yabitswe mu Account Yawe (SewageLens AI Assistant)")
    st.caption(
        f"Baza utubazo twose kuri **SewageLens AI** — ubutumwa bwawe n'ibisubizo bya AI "
        f"bibikwa mu account ya **{norm_email}**."
    )

    chats_db = _load_json_dict(CHATS_FILE)
    history = chats_db.get(norm_email, [])
    if not isinstance(history, list):
        history = []

    for msg in history[-20:]:
        role_label = "assistant" if msg.get("sender") != "You" else "user"
        with st.chat_message(role_label):
            st.markdown(f"**{msg.get('sender', 'User')}** · *{msg.get('timestamp', '')}*")
            st.write(msg.get("text", ""))

    prompt = st.chat_input("Baza SewageLens AI ikibazo icyo ari cyo cyose...")
    if prompt and prompt.strip():
        clean_prompt = prompt.strip()
        _append_account_chat(norm_email, "You", clean_prompt)
        reply = _generate_ai_assistant_reply(clean_prompt, norm_email)
        _append_account_chat(norm_email, "SewageLens AI", reply)
        st.rerun()


def _create_filtration_step_images(filtration_steps: List[str], risk_level: str) -> List[Tuple[str, Image.Image]]:
    """
    Akora amafoto / diagrams ya buri ntambwe ya filtration akoresheje PIL ImageDraw
    kugira ngo umukoresha abone buri ntambwe mu buryo bugaragara.
    """
    palette: List[Tuple[Tuple[int, int, int], Tuple[int, int, int]]] = [
        ((232, 244, 253), (21, 101, 192)),
        ((232, 245, 233), (46, 125, 50)),
        ((255, 248, 225), (239, 108, 0)),
        ((243, 229, 245), (106, 27, 154)),
    ]

    generated: List[Tuple[str, Image.Image]] = []
    for idx, step_text in enumerate(filtration_steps, start=1):
        bg_color, accent_color = palette[(idx - 1) % len(palette)]
        img = Image.new("RGB", (420, 220), color=bg_color)
        draw = ImageDraw.Draw(img)

        # Ikamba ry'intambwe hejuru
        draw.rectangle([0, 0, 420, 44], fill=accent_color)
        draw.text((16, 14), f"FILTRATION STEP {idx}  |  RISK: {risk_level.upper()}", fill=(255, 255, 255))

        # Ishusho y'uburyo amazi yinjira akayungururwa
        draw.rectangle([20, 66, 125, 190], outline=accent_color, width=3, fill=(255, 255, 255))
        draw.text((34, 118), "RAW / IN", fill=accent_color)

        draw.line([(132, 128), (168, 128)], fill=accent_color, width=4)
        draw.polygon([(168, 120), (182, 128), (168, 136)], fill=accent_color)

        draw.rectangle([188, 66, 400, 190], outline=accent_color, width=3, fill=(255, 255, 255))
        short_label = step_text[:34] + ("..." if len(step_text) > 34 else "")
        draw.text((200, 82), "Process:", fill=(90, 90, 90))
        draw.text((200, 104), short_label, fill=(20, 20, 20))
        draw.text((200, 146), "Status: Ready / Active", fill=accent_color)

        generated.append((step_text, img))

    return generated


def _analyze_water_image(image: Image.Image) -> Dict[str, Any]:
    """
    Isesengura ry'ifoto y'amazi rikoresheje amabara (RGB) kugira ngo ritange
    ikigero cy'ubwandu, ingano y'amazi yagereranyijwe (~L) ishingiye ku by'ukuri,
    n'intambwe za filtration.
    """
    rgb_img = image.convert("RGB").resize((160, 160))
    pixels = list(rgb_img.getdata())

    if not pixels:
        return {
            "risk_level": "Moderate",
            "contamination_label": "Ubwandu buri hagati (Moderate Contamination)",
            "clarity_score": 50.0,
            "brown_ratio": 0.0,
            "suggested_volume_l": 18.0,
            "summary": "Ntibyakunze gusoma amabara y'ifoto neza; hashyizwe urwego rwo hagati.",
            "filtration_steps": [
                "Coarse screening (Gukuramo imyanda minini)",
                "Sand & Activated Carbon filtration",
                "Disinfection / Boiling (Kurwanya udukoko)",
            ],
            "filtration_guide": (
                "Koresha coarse screening, sand & activated carbon filtration, "
                "hanyuma ukore disinfection cyangwa ubize amazi."
            ),
        }

    total = len(pixels)
    brown_or_muddy = 0
    brightness_sum = 0.0

    for r, g, b in pixels:
        brightness_sum += (r + g + b) / 3.0
        if (r > g + 12 and g > b + 5) or ((r + g + b) / 3.0 < 85):
            brown_or_muddy += 1

    brown_ratio = brown_or_muddy / total
    avg_brightness = brightness_sum / total

    clarity_score = max(
        5.0,
        min(
            98.0,
            round(100.0 - (brown_ratio * 75.0) - max(0.0, (110.0 - avg_brightness) * 0.2), 1),
        ),
    )

    # Kubara ingano y'amazi yagereranyijwe (~L) mu buryo bugendanye n'ubwandu bw'ukuri bugaragara mu ifoto
    # (nta 50 L idafite ishingiro; 50 L iboneka gusa iyo brown_ratio n'ubwandu biri hejuru cyane)
    severity_index = min(1.0, max(0.0, (brown_ratio * 0.75) + ((100.0 - clarity_score) / 100.0) * 0.35))
    realistic_volume_l = round(5.0 + (severity_index * 45.0), 1)

    if brown_ratio >= 0.45 or clarity_score < 45.0:
        risk_level = "High"
        contamination_label = "Ubwandu bwinshi cyane (High Contamination)"
        summary = (
            f"Ikigero cy'ubwandu ni HIGH ({round(brown_ratio * 100, 1)}% by'ifoto bigaragaza ibondo/umwanda). "
            f"Ingano yagereranyijwe ni ~{realistic_volume_l} L hashingiwe ku kigero cy'ubwandu bwabonetse."
        )
        filtration_steps = [
            "Coarse screening (Gukuramo imyanda minini)",
            "Sedimentation (Kwerekana hasi imyanda iremereye)",
            "Sand & Activated Carbon filtration",
            "Disinfection / Boiling (Kurwanya udukoko)",
        ]
        filtration_guide = (
            "Uburyo bwo kuyungurura amazi yanduye cyane: (1) Coarse screening, "
            "(2) Sedimentation, (3) Sand & Activated Carbon filtration, "
            "hanyuma (4) Disinfection / Boiling."
        )
    elif brown_ratio >= 0.20 or clarity_score < 72.0:
        risk_level = "Moderate"
        contamination_label = "Ubwandu buri hagati (Moderate Contamination)"
        summary = (
            f"Ikigero cy'ubwandu ni MODERATE ({round(brown_ratio * 100, 1)}% by'ifoto bifite umwanda/ibondo). "
            f"Ingano yagereranyijwe ni ~{realistic_volume_l} L hashingiwe ku kigero cy'ubwandu bw'ukuri."
        )
        filtration_steps = [
            "Coarse screening (Gukuramo imyanda minini)",
            "Sand & Activated Carbon filtration",
            "Disinfection / Boiling (Kurwanya udukoko)",
        ]
        filtration_guide = (
            "Uburyo bwo kuyungurura amazi afite ubwandu buringaniye: (1) Coarse screening, "
            "(2) Sand & Activated Carbon filtration, hanyuma (3) Disinfection / Boiling."
        )
    else:
        risk_level = "Low"
        contamination_label = "Ubwandu buri hasi (Low Contamination)"
        summary = (
            f"Ikigero cy'ubwandu ni LOW ({round(brown_ratio * 100, 1)}% by'ifoto bifite umwanda ugaragara). "
            f"Ingano yagereranyijwe ni ~{realistic_volume_l} L; filtration na disinfection biracyari ingenzi."
        )
        filtration_steps = [
            "Sand & Activated Carbon filtration",
            "Disinfection / Boiling (Kurwanya udukoko)",
        ]
        filtration_guide = (
            "Uburyo bwo kuyungurura amazi afite ubwandu buke: (1) Sand & Activated Carbon filtration, "
            "hanyuma (2) Disinfection / Boiling."
        )

    return {
        "risk_level": risk_level,
        "contamination_label": contamination_label,
        "clarity_score": clarity_score,
        "brown_ratio": round(brown_ratio * 100, 1),
        "suggested_volume_l": realistic_volume_l,
        "summary": summary,
        "filtration_steps": filtration_steps,
        "filtration_guide": filtration_guide,
    }


def render_water_photo_analyzer(
    user_email: Optional[str] = None,
) -> Tuple[str, float, List[str], Optional[str], str]:
    st.markdown("### 1. Ifoto y'Amazi: Ikigero cy'Ubwandu, Ingano & Filtration (hamwe n'Amafoto)")
    st.caption(
        "Pakira ifoto (**Upload Photo**) cyangwa ufate ifoto ako kanya (**Take Photo**) kugira ngo "
        "SewageLens AI ikubwire ikigero cy'ubwandu, ingano y'amazi yagereranyijwe (~L) "
        "ishingiye ku by'ukuri, uburyo bwo kuyungurura, n'amafoto y'intambwe za filtration."
    )

    photo_tab_upload, photo_tab_cam = st.tabs(
        ["Upload Photo (File)", "Take Photo (Camera)"]
    )

    captured_bytes: Optional[bytes] = None
    photo_source_label: Optional[str] = None

    with photo_tab_upload:
        uploaded_photo = st.file_uploader(
            "Pakira ifoto y'amazi (JPG, PNG, WEBP)",
            type=["jpg", "jpeg", "png", "webp"],
            key="water_file_uploader",
        )
        if uploaded_photo is not None:
            captured_bytes = uploaded_photo.getvalue()
            photo_source_label = uploaded_photo.name

    with photo_tab_cam:
        cam_photo = st.camera_input("Fata ifoto y'amazi (Take Photo)", key="water_camera_input")
        if cam_photo is not None:
            captured_bytes = cam_photo.getvalue()
            photo_source_label = "Camera capture"

    if captured_bytes is not None:
        photo_fingerprint = hashlib.md5(captured_bytes).hexdigest()
        pil_img = Image.open(io.BytesIO(captured_bytes))
        analysis = _analyze_water_image(pil_img)

        st.session_state["analyzed_risk"] = analysis["risk_level"]
        st.session_state["analyzed_volume_l"] = analysis["suggested_volume_l"]
        st.session_state["analyzed_clarity_score"] = analysis["clarity_score"]
        st.session_state["analyzed_filtration"] = analysis["filtration_steps"]
        st.session_state["analyzed_filtration_guide"] = analysis["filtration_guide"]
        st.session_state["analyzed_photo_label"] = photo_source_label

        if user_email and st.session_state.get("last_analyzed_photo_hash") != photo_fingerprint:
            st.session_state["last_analyzed_photo_hash"] = photo_fingerprint
            _append_account_chat(
                user_email,
                "SewageLens AI",
                (
                    f"Isesengura ry'ifoto ({photo_source_label}): {analysis['contamination_label']} "
                    f"(Risk: {analysis['risk_level']}, Clarity: {analysis['clarity_score']}%, "
                    f"Ingano yagereranyijwe: ~{analysis['suggested_volume_l']} L). "
                    f"Filtration: {analysis['filtration_guide']}"
                ),
            )

        col_img, col_res = st.columns([1, 1.45])
        with col_img:
            st.image(
                pil_img,
                caption=f"Ifoto y'amazi ({photo_source_label})",
                use_container_width=True,
            )

        with col_res:
            st.markdown("#### Ikigero cy'Ubwandu n'Uburyo bwo Kuyungurura")
            m1, m2, m3 = st.columns(3)
            m1.metric("Ikigero cy'Ubwandu", analysis["risk_level"])
            m2.metric("Clarity Score", f"{analysis['clarity_score']}%")
            m3.metric("Ingano Igereranyijwe", f"~{analysis['suggested_volume_l']} L")

            st.info(f"**{analysis['contamination_label']}** — {analysis['summary']}")
            st.success(f"**Uburyo uzayungurura (Filtration):** {analysis['filtration_guide']}")

        st.markdown("#### Amafoto / Diagrams y'Intambwe za Filtration")
        step_diagrams = _create_filtration_step_images(
            analysis["filtration_steps"], analysis["risk_level"]
        )
        cols = st.columns(min(len(step_diagrams), 4))
        for idx, (step_label, diagram_img) in enumerate(step_diagrams):
            with cols[idx % len(cols)]:
                st.image(diagram_img, caption=step_label, use_container_width=True)

    current_risk = st.session_state.get("analyzed_risk", "Moderate")
    current_vol = float(st.session_state.get("analyzed_volume_l", 18.0))
    current_filtration = st.session_state.get(
        "analyzed_filtration",
        [
            "Coarse screening (Gukuramo imyanda minini)",
            "Sand & Activated Carbon filtration",
            "Disinfection / Boiling (Kurwanya udukoko)",
        ],
    )
    current_filtration_guide = st.session_state.get(
        "analyzed_filtration_guide",
        "Koresha coarse screening, sand & activated carbon filtration, na disinfection/boiling.",
    )
    current_photo_label = st.session_state.get("analyzed_photo_label")

    return (
        current_risk,
        current_vol,
        current_filtration,
        current_photo_label,
        current_filtration_guide,
    )


def render_reporting_and_agency_panel(
    default_risk: str = "Moderate",
    default_volume_l: Optional[float] = None,
    default_filtration: Optional[List[str]] = None,
    photo_source: Optional[str] = None,
    reporter_email: str = "anonymous@sewagelens.app",
    default_filtration_guide: str = "",
) -> None:
    st.markdown("### 4. Raporo ku Bakora Water Pollution & Uburyo bwo Kuyungurura")
    st.caption(
        f"Raporo yoherezwa yitiriwe **SewageLens AI** ikoresheje email yawe winjiriyeho: **{reporter_email}**."
    )

    tab_report, tab_agency = st.tabs(
        ["Report Water Pollution Offenders & Filtration", "Ikigo: Ubugenzuzi na Filtration"]
    )

    all_filtration_options = [
        "Coarse screening (Gukuramo imyanda minini)",
        "Sedimentation (Kwerekana hasi imyanda iremereye)",
        "Sand & Activated Carbon filtration",
        "Disinfection / Boiling (Kurwanya udukoko)",
    ]

    safe_default_filtration = [
        step
        for step in (
            default_filtration
            if default_filtration
            else [
                "Coarse screening (Gukuramo imyanda minini)",
                "Sand & Activated Carbon filtration",
                "Disinfection / Boiling (Kurwanya udukoko)",
            ]
        )
        if step in all_filtration_options
    ]

    with tab_report:
        with st.form("water_pollution_offender_form", clear_on_submit=True):
            col1, col2 = st.columns(2)
            with col1:
                responsible_agency = st.selectbox(
                    "Hitamo ikigo gikurikirana iki kibazo",
                    AGENCIES,
                    index=0,
                )
                offender_name = st.text_input(
                    "Umuntu / Uruganda ukora water pollution (cyangwa amazi ajya mu nganda)",
                    placeholder="Urugero: Uruganda XYZ / Umuntu utazwi / Ikigo",
                )
                location_name = st.text_input(
                    "Aho byabereye (Umurenge / Akagari / Izina ry'umugezi)",
                    placeholder="Urugero: Nyabugogo / Umugezi wa Mpazi",
                )
            with col2:
                pollution_type = st.selectbox(
                    "Ubwoko bw'ihumana / amazi ajya mu nganda",
                    POLLUTION_SOURCES,
                    index=0,
                )
                gps_coords = st.text_input(
                    "GPS cyangwa ahandi hantu hazwi (Optional)",
                    placeholder="Urugero: -1.9441, 30.0619",
                )
                risk_level = st.selectbox(
                    "Ikigero cy'ubwandu",
                    ["Low", "Moderate", "High"],
                    index=["Low", "Moderate", "High"].index(default_risk)
                    if default_risk in ["Low", "Moderate", "High"]
                    else 1,
                )

            est_vol = st.number_input(
                "Ingano y'amazi yagereranyijwe (~L)",
                min_value=0.0,
                value=float(default_volume_l) if default_volume_l is not None else 18.0,
                step=0.5,
            )

            filtration_needed = st.multiselect(
                "Task 1 — Uburyo / Intambwe za Filtration zo kuyungurura amazi",
                all_filtration_options,
                default=safe_default_filtration,
            )

            description = st.text_area(
                "Task 2 — Ibisobanuro ku bakora water pollution (Amazi ajya mu nganda, ibyabonetse...)",
                placeholder="Andika uko water pollution ikorwa cyangwa uko amazi ajya mu nganda ameze...",
            )

            submitted_two_tasks = st.form_submit_button(
                "Filtration & Report Water Pollution Offenders (2 Tasks)"
            )

        if submitted_two_tasks:
            if not location_name.strip():
                st.error("Nyamuneka andika aho ibyo bya water pollution byabereye.")
            else:
                report_id = (
                    f"SL-{datetime.datetime.now().strftime('%Y%m%d')}-"
                    f"{uuid.uuid4().hex[:6].upper()}"
                )
                effective_guide = (
                    default_filtration_guide.strip()
                    if default_filtration_guide and default_filtration_guide.strip()
                    else (
                        "Intambwe za filtration zashyizweho: "
                        + (", ".join(filtration_needed) if filtration_needed else "Zisanzwe")
                    )
                )
                offender_clean = offender_name.strip() or "Ukora water pollution utaramenyekana"

                record = {
                    "app_name": "SewageLens AI",
                    "report_id": report_id,
                    "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
                    "reporter": reporter_email,
                    "responsible_agency": responsible_agency,
                    "offender_suspected": offender_clean,
                    "pollution_type": pollution_type,
                    "location": location_name.strip(),
                    "source_or_factory": offender_clean,
                    "gps": gps_coords.strip() or "Not provided",
                    "photo_source": photo_source or "No photo attached",
                    "risk_level": risk_level,
                    "estimated_volume_l": est_vol,
                    "filtration_plan": filtration_needed,
                    "filtration_method_summary": effective_guide,
                    "description": description.strip(),
                    "status": "Submitted",
                }

                # Task 1: Kubika no gutegura uburyo bwo kuyungurura (filtration)
                st.session_state["active_filtration_plan"] = {
                    "report_id": report_id,
                    "risk_level": risk_level,
                    "steps": filtration_needed,
                    "guide": effective_guide,
                }

                # Task 2: Kubika no kureportinga abakora water pollution kuri SewageLens AI + email
                reports = _load_reports()
                reports.insert(0, record)
                _save_reports(reports)

                _append_account_chat(
                    reporter_email,
                    "SewageLens AI",
                    (
                        f"Task 1 & Task 2 byakozwe kuri raporo [{report_id}] yitiriwe **SewageLens AI**: "
                        f"Abakora water pollution ({offender_clean}) bareportinzwe kuri **{responsible_agency}** "
                        f"(Aho byabereye: {location_name.strip()}, Ubwandu: {risk_level}, "
                        f"Ingano: ~{est_vol} L, Email: {reporter_email}). "
                        f"Filtration: {', '.join(filtration_needed)}."
                    ),
                )

                email_ok, email_msg = send_pollution_report_email(record)

                st.success(
                    f"Byose byakozwe neza! Kode ya raporo: **{report_id}** — "
                    "Task 1 (Filtration) na Task 2 (Reporting abakora water pollution kuri SewageLens AI) byarangiye."
                )
                st.info(f"**Task 1 — Uburyo bwo kuyungurura (Filtration):** {effective_guide}")
                if email_ok:
                    st.success(f"**Task 2 — Email yoherejwe:** {email_msg}")
                else:
                    st.warning(f"**Task 2 — Raporo yabitswe, ariko email ntiyoherejwe:** {email_msg}")

        if "active_filtration_plan" in st.session_state:
            plan_info = st.session_state["active_filtration_plan"]
            with st.expander(
                f"Gahunda iheruka ya Filtration ({plan_info.get('report_id', 'Active')})",
                expanded=False,
            ):
                st.write(f"**Ikigero cy'ubwandu:** {plan_info.get('risk_level')}")
                st.write(f"**Incamake y'uburyo bwo kuyungurura:** {plan_info.get('guide')}")
                for step in plan_info.get("steps", []):
                    st.write(f"- {step}")
                step_imgs = _create_filtration_step_images(
                    plan_info.get("steps", []), str(plan_info.get("risk_level", "Moderate"))
                )
                if step_imgs:
                    cols_p = st.columns(min(len(step_imgs), 4))
                    for i, (lbl, im) in enumerate(step_imgs):
                        with cols_p[i % len(cols_p)]:
                            st.image(im, caption=lbl, use_container_width=True)

    with tab_agency:
        st.caption(
            "Uburyo bw'ibigo bikurikirana amazi n'aba *filtration engineers* kugira ngo "
            "bakurikirane raporo z'abakora water pollution kandi bahindure *status*."
        )

        reports = _load_reports()
        if not reports:
            st.info("Nta raporo iraboneka kugeza ubu.")
            return

        selected_agency_filter = st.selectbox(
            "Shungura raporo ukurikije ikigo:",
            ["All Agencies"] + AGENCIES,
            index=0,
        )

        filtered_reports = [
            (orig_idx, rep)
            for orig_idx, rep in enumerate(reports)
            if selected_agency_filter == "All Agencies"
            or rep.get("responsible_agency") == selected_agency_filter
        ]

        if not filtered_reports:
            st.info("Nta raporo ihuye n'ikigo wahisemo.")
            return

        for idx, rep in filtered_reports:
            rid = rep.get("report_id", f"REP-{idx}")
            loc = rep.get("location", "Unknown")
            agency_name = rep.get("responsible_agency", "Unspecified Agency")
            status = rep.get("status", "Submitted")
            with st.expander(f"{rid} — {loc} | {agency_name} [{status}]", expanded=(idx == 0)):
                st.write(f"**Byoherejwe binyuze kuri:** {rep.get('app_name', 'SewageLens AI')}")
                st.write(f"**Email y'utanga raporo:** {rep.get('reporter')}")
                st.write(
                    f"**Umuntu / Uruganda ukora water pollution:** "
                    f"{rep.get('offender_suspected', rep.get('source_or_factory'))}"
                )
                st.write(f"**Ikigo cyahiswemo:** {agency_name}")
                st.write(f"**Ubwoko bw'ihumana:** {rep.get('pollution_type', 'Unspecified')}")
                st.write(f"**Igihe:** {rep.get('timestamp')}")
                st.write(
                    f"**Ikigero cy'ubwandu:** {rep.get('risk_level')} | "
                    f"**Ingano:** ~{rep.get('estimated_volume_l')} L"
                )
                st.write(f"**GPS:** {rep.get('gps')} | **Ifoto:** {rep.get('photo_source', 'N/A')}")
                if rep.get("description"):
                    st.write(f"**Ibisobanuro:** {rep.get('description')}")
                if rep.get("filtration_plan"):
                    st.write("**Intambwe za Filtration zo kuyungurura:**")
                    for step in rep["filtration_plan"]:
                        st.write(f"- {step}")

                new_status = st.selectbox(
                    "Hindura aho ikibazo kigeze (Status):",
                    ["Submitted", "Under Investigation", "Filtration In Progress", "Resolved"],
                    index=[
                        "Submitted",
                        "Under Investigation",
                        "Filtration In Progress",
                        "Resolved",
                    ].index(status)
                    if status
                    in ["Submitted", "Under Investigation", "Filtration In Progress", "Resolved"]
                    else 0,
                    key=f"status_select_{rid}_{idx}",
                )
                if st.button("Bika impinduka za Status", key=f"save_status_{rid}_{idx}"):
                    reports[idx]["status"] = new_status
                    _save_reports(reports)
                    st.success(f"Status ya {rid} yahindutse: **{new_status}**")
                    st.rerun()