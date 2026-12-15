import streamlit as st

from reporting_module import (
    render_account_chat_panel,
    render_auth_panel,
    render_reporting_and_agency_panel,
    render_water_photo_analyzer,
)

st.set_page_config(
    page_title="SewageLens AI — Water Pollution & Filtration",
    page_icon="💧",
    layout="wide",
)

st.title("SewageLens AI")
st.caption(
    "Injira muri account yawe, fata cyangwa upakire ifoto y'amazi urebe ikigero cy'ubwandu, "
    "ingano y'amazi yagereranyijwe, uburyo bwo kuyungurura n'amafoto y'intambwe za filtration, "
    "baza AI utubazo twose, kandi ureporte abakora water pollution."
)

current_user = render_auth_panel()
if current_user is None:
    st.stop()

user_email = current_user["email"]
user_name = current_user.get("name", user_email)

with st.sidebar:
    st.markdown("### Account Yawe")
    st.write(f"**Izina:** {user_name}")
    st.write(f"**Email:** {user_email}")
    if st.button("Log out"):
        st.session_state.pop("auth_user", None)
        st.session_state.pop("last_analyzed_photo_hash", None)
        st.rerun()

(
    detected_risk,
    detected_vol,
    detected_filtration,
    photo_label,
    filtration_guide_text,
) = render_water_photo_analyzer(user_email=user_email)

st.divider()

render_account_chat_panel(user_email=user_email)

st.divider()

render_reporting_and_agency_panel(
    default_risk=detected_risk,
    default_volume_l=detected_vol,
    default_filtration=detected_filtration,
    photo_source=photo_label,
    reporter_email=user_email,
    default_filtration_guide=filtration_guide_text,
)