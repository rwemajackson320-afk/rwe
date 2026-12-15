from datetime import datetime
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from PIL import Image
import numpy as np

CREATORS_NAME = "RWEMA JACKSON, HASHIMWE EL Able & NISHIMWE ELLA NADEGE"
DATA_FILE = Path("sewagelens_accounts.json")

app = FastAPI(title="SewageLens AI")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AccountAuthRequest(BaseModel):
    account_name: str
    password: Optional[str] = ""


class ChatRequest(BaseModel):
    question: str
    account_name: Optional[str] = "guest"
    password: Optional[str] = ""
    volume_liters: Optional[float] = None
    contamination_level: Optional[str] = None
    brightness: Optional[float] = None


SLANG_AND_TYPO_MAP = {
    "hii": "hi",
    "hiii": "hi",
    "helo": "hello",
    "helllo": "hello",
    "hlw": "hello",
    "amkr": "amakuru",
    "amakru": "amakuru",
    "amzy": "amazi",
    "amzi": "amazi",
    "amz": "amazi",
    "wtr": "water",
    "watr": "water",
    "wter": "water",
    "fltr": "filter",
    "filtr": "filter",
    "fltring": "filtering",
    "purfy": "purify",
    "str": "store",
    "strg": "store",
    "storg": "store",
    "bikaa": "kubika",
    "kubkaa": "kubika",
    "yungururaa": "kuyungurura",
    "kuyungururaa": "kuyungurura",
    "sukuraa": "gusukura",
    "koreshaa": "gukoresha",
    "plz": "please",
    "pls": "please",
    "hw": "how",
    "wht": "what",
    "wh": "who",
    "thx": "thanks",
    "tnx": "thanks",
}


def collapse_repeated_chars(text: str) -> str:
    return re.sub(r"(.)\1{2,}", r"\1\1", text)


def normalize_text(raw_text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\sàâäéèêëîïôöùûüç'-]", " ", (raw_text or "").lower())
    cleaned = collapse_repeated_chars(cleaned)
    tokens = [SLANG_AND_TYPO_MAP.get(t, t) for t in cleaned.split() if t]
    return " ".join(tokens)


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored_hash: Optional[str]) -> bool:
    if not stored_hash or "$" not in stored_hash:
        return False
    salt, expected_digest = stored_hash.split("$", 1)
    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100_000,
    ).hex()
    return actual_digest == expected_digest


def load_store() -> dict:
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {"accounts": {}}
    return {"accounts": {}}


def save_store(store: dict) -> None:
    DATA_FILE.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")


def authenticate_account(
    store: dict,
    raw_name: Optional[str],
    raw_password: Optional[str] = "",
    allow_create: bool = True,
) -> tuple[str, dict]:
    clean = (raw_name or "guest").strip()
    if not clean:
        clean = "guest"
    key = clean.lower()
    pwd = raw_password or ""
    accounts = store.setdefault("accounts", {})

    if key in accounts:
        acc = accounts[key]
        stored_hash = acc.get("password_hash")
        if stored_hash:
            if not verify_password(pwd, stored_hash):
                raise HTTPException(
                    status_code=401,
                    detail="Incorrect password. Please enter the valid password for this account.",
                )
        elif pwd:
            acc["password_hash"] = hash_password(pwd)
        return key, acc

    if not allow_create:
        raise HTTPException(
            status_code=404,
            detail="Account not found.",
        )

    new_acc = {
        "account_name": clean,
        "password_hash": hash_password(pwd) if pwd else None,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "analyses": [],
        "chats": [],
    }
    accounts[key] = new_acc
    return key, new_acc


def format_vol_en(volume: Optional[float]) -> str:
    if volume is not None and float(volume) > 0:
        return f"**{float(volume):g} L** of water"
    return "water"


def format_vol_rw(volume: Optional[float]) -> str:
    if volume is not None and float(volume) > 0:
        return f"**litiro {float(volume):g} L** z'amazi"
    return "**amazi**"


def format_vol_fr(volume: Optional[float]) -> str:
    if volume is not None and float(volume) > 0:
        return f"**{float(volume):g} L** d'eau"
    return "l'eau"


def format_vol_sw(volume: Optional[float]) -> str:
    if volume is not None and float(volume) > 0:
        return f"**lita {float(volume):g} L** za maji"
    return "**maji**"


def detect_language(text: str) -> str:
    words = set(text.lower().split())
    if words & {
        "bonjour", "salut", "comment", "pourquoi", "quoi", "qui", "eau", "filtrer",
        "filtration", "purifier", "stocker", "stockage", "boire", "sante", "santé",
    }:
        return "fr"
    if words & {
        "habari", "mambo", "vipi", "kwa", "nini", "nani", "maji", "kuchuja", "kuhifadhi",
        "kunywa", "afya", "kilimo", "mvua",
    }:
        return "sw"
    if words & {
        "how", "what", "why", "where", "when", "who", "which", "can", "could", "should",
        "would", "do", "does", "did", "is", "are", "was", "were", "tell", "explain",
        "give", "help", "water", "filter", "filtering", "filtration", "purify", "purification",
        "store", "storage", "tank", "reuse", "irrigation", "drink", "safe", "safety",
        "health", "disease", "cholera", "typhoid", "brightness", "color", "level",
        "made", "created", "creator", "please", "hello", "hi", "hey",
    }:
        return "en"
    return "rw"


def try_gemini_multilingual_reply(
    raw_q: str,
    normalized_q: str,
    vol: Optional[float],
    lvl: Optional[str],
    bright: Optional[float],
) -> Optional[str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        import requests as http_requests
    except Exception:
        return None

    context_lines = [f"Creators: {CREATORS_NAME}."]
    if vol is not None and float(vol) > 0:
        context_lines.append(f"Water volume: {float(vol):g} L.")
    if lvl:
        context_lines.append(f"Contamination level: {lvl}.")
    if bright is not None:
        context_lines.append(f"Brightness: {bright}.")

    prompt = (
        "Answer the user's question directly and helpfully in the exact same language as the user's message. "
        "Handle typos, slang, or informal spelling naturally without mentioning typos or normalization. "
        "Give a clear, practical answer straight away without filler.\n"
        + (" ".join(context_lines) + "\n" if context_lines else "")
        + f"User message: {raw_q}\nNormalized text: {normalized_q}"
    )

    for model_name in ("gemini-2.5-flash", "gemini-2.0-flash"):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={api_key}"
        )
        try:
            resp = http_requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=15,
            )
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()
                    if text:
                        return text
        except Exception:
            continue
    return None


def build_purification_steps(level: Optional[str], volume: Optional[float], lang: str = "en") -> str:
    if lang == "fr":
        vol_fr = format_vol_fr(volume)
        return (
            f"1. Retirer les gros déchets et laisser reposer {vol_fr}.\n"
            "2. Filtrer sur gravier, sable propre et charbon actif.\n"
            "3. Désinfecter (chlore dosé, ébullition ou filtration/UV) avant usage."
        )
    if lang == "sw":
        vol_sw = format_vol_sw(volume)
        return (
            f"1. Chuja uchafu mkubwa na acha {vol_sw} zitulie.\n"
            "2. Chuja kupitia changarawe, mchanga safi, na *activated carbon*.\n"
            "3. Ua vijidudu (dawa sahihi, kuchemsha, au chujio/UV) kabla ya matumizi."
        )
    if lang == "rw":
        vol_rw = format_vol_rw(volume)
        return (
            f"1. Kuramo imyanda minini maze ureke {vol_rw} bituze.\n"
            "2. Yungurura mu mabuye mato, umucanga usukuye, n'amakara (*activated carbon*).\n"
            "3. Wice udukoko (umuti wagenwe, guteka akabira, cyangwa *UV/filter*) mbere yo gukoresha amazi."
        )

    vol_en = format_vol_en(volume)
    return (
        f"1. Remove coarse solids from {vol_en} and let suspended particles settle.\n"
        "2. Filter through graded gravel, clean sand, and activated carbon.\n"
        "3. Disinfect (measured chlorination, boiling, or certified filtration/UV) before use."
    )


def build_storage_guide(volume: Optional[float], lang: str = "en") -> str:
    if lang == "fr":
        vol_fr = format_vol_fr(volume)
        return (
            f"1. Utiliser des récipients propres aptes au contact alimentaire pour {vol_fr}.\n"
            "2. Garder le couvercle bien fermé à l'abri du soleil direct.\n"
            "3. Servir avec un robinet ou un récipient propre dédié."
        )
    if lang == "sw":
        vol_sw = format_vol_sw(volume)
        return (
            f"1. Tumia chombo safi kinachofaa kuhifadhi {vol_sw}.\n"
            "2. Funika vizuri na weka mbali na jua kali.\n"
            "3. Teka kwa mfereji au chombo safi kilichotengwa."
        )
    if lang == "rw":
        vol_rw = format_vol_rw(volume)
        return (
            f"1. Koresha igikoresho gisukuye kandi cyabugenewe ku bika {vol_rw}.\n"
            "2. Pfundikira neza kandi ubike ahantu hafutse hatari izuba ryinshi.\n"
            "3. Vomesha robine cyangwa igikombe gisukuye cyabugenewe."
        )

    vol_en = format_vol_en(volume)
    return (
        f"1. Use a clean, food-safe container for {vol_en}.\n"
        "2. Keep the lid tightly closed and store out of direct sunlight.\n"
        "3. Dispense using a tap or a dedicated clean scoop."
    )


def sanitize_account_for_response(acc: dict) -> dict:
    return {
        "account_name": acc.get("account_name", "guest"),
        "has_password": bool(acc.get("password_hash")),
        "created_at": acc.get("created_at"),
        "analyses": acc.get("analyses", []),
        "chats": acc.get("chats", []),
    }


def generate_chat_reply(
    question: str,
    vol: Optional[float],
    lvl: Optional[str],
    bright: Optional[float],
) -> str:
    raw_q = (question or "").strip()
    if not raw_q:
        return "Muraho! Mbwira icyo wagufashaho."

    normalized = normalize_text(raw_q)
    ai_reply = try_gemini_multilingual_reply(raw_q, normalized, vol, lvl, bright)
    if ai_reply:
        return ai_reply

    combined = f"{raw_q.lower()} {normalized}".strip()
    lang = detect_language(combined)
    words = set(combined.split())

    if words & {
        "amakuru", "bite", "mwaramutse", "mwiriwe", "muraho",
        "hello", "hi", "hey", "bonjour", "salut", "habari", "mambo", "vipi",
    }:
        if lang == "fr":
            return "Bonjour ! Comment puis-je vous aider aujourd'hui ?"
        if lang == "sw":
            return "Habari! Nikusaidie nini leo?"
        if lang == "rw":
            return "Ni meza cyane! Nabafasha iki uyu munsi?"
        return "Hi! How can I help you today?"

    if words & {
        "who", "made", "created", "creator", "author", "rwema", "jackson",
        "hashimwe", "able", "nishimwe", "ella", "nadege",
        "wakoze", "bakoze", "abakoze", "nde",
    }:
        if lang == "fr":
            return f"SewageLens AI a été développé conjointement par {CREATORS_NAME}."
        if lang == "sw":
            return f"SewageLens AI ilitengenezwa kwa pamoja na {CREATORS_NAME}."
        if lang == "rw":
            return f"SewageLens AI yakozwe na {CREATORS_NAME}."
        return f"SewageLens AI was co-developed by {CREATORS_NAME}."

    if words & {
        "store", "storage", "tank", "jerrycan", "container", "algae",
        "bika", "kubika", "ikigega", "jerekani", "ijerekani", "stocker", "kuhifadhi",
    }:
        return build_storage_guide(vol, lang=lang)

    if words & {
        "filter", "filtering", "filtration", "purify", "purification", "step",
        "clean", "treat", "water", "intambwe", "sukura", "gusukura", "yungurura",
        "kuyungurura", "amazi", "isuku", "filtrer", "eau", "kuchuja", "maji",
    }:
        return build_purification_steps(lvl, vol, lang=lang)

    if words & {"time", "sa", "isaha", "amasaha", "today", "uyu", "munsi", "date", "itariki"}:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        if lang == "rw":
            return f"Igihe kiriho ubu ni **{now_str}**."
        if lang == "fr":
            return f"La date et l'heure actuelles sont **{now_str}**."
        if lang == "sw":
            return f"Tarehe na saa ya sasa ni **{now_str}**."
        return f"Current date and time: **{now_str}**."

    if lang == "fr":
        return (
            "Pour bien répondre à ce sujet, commencez par l'idée principale : "
            "identifiez ce que vous cherchez à accomplir, choisissez la méthode la plus simple et fiable, "
            "puis appliquez-la étape par étape."
        )
    if lang == "sw":
        return (
            "Kwa jibu la moja kwa moja kuhusu jambo hili: bainza lengo kuu, "
            "chagua njia rahisi na ya kuaminika zaidi, kisha fuata hatua moja baada ya nyingine."
        )
    if lang == "rw":
        return (
            "Igisubizo kiziguye kuri ibi: banza ufashe umwanzuro ku ntego nyamukuru, "
            "uhitemo uburyo bworoshye kandi bufite umumaro, hanyuma ubishyire mu bikorwa intambwe ku ntambwe."
        )

    return (
        "Direct answer: start by clarifying the main goal, choose the simplest reliable method, "
        "and carry it out step by step."
    )


@app.post("/account/login")
async def login_or_register_account(payload: AccountAuthRequest):
    store = load_store()
    _, acc = authenticate_account(
        store,
        raw_name=payload.account_name,
        raw_password=payload.password,
        allow_create=True,
    )
    save_store(store)
    return {
        "status": "ok",
        "account": sanitize_account_for_response(acc),
        "created_by": CREATORS_NAME,
    }


@app.post("/analyze")
async def analyze_water(
    file: UploadFile = File(...),
    volume_liters: Optional[float] = Form(None),
    account_name: Optional[str] = Form("guest"),
    password: Optional[str] = Form(""),
):
    raw_bytes = await file.read()
    try:
        img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid image file.")

    arr = np.asarray(img, dtype=np.float32)
    brightness = round(float(arr.mean()), 2)

    if brightness < 85:
        level = "high"
        rec = "High contamination detected: perform screening, sedimentation, coagulation, multi-stage filtration, and disinfection before use."
    elif brightness < 155:
        level = "moderate"
        rec = "Moderate contamination detected: settle suspended solids, filter through sand and activated carbon, and disinfect as needed."
    else:
        level = "low"
        rec = "Low contamination detected: apply fine filtration and appropriate disinfection before drinking or sensitive use."

    steps = build_purification_steps(level, volume_liters, lang="en")
    timestamp = datetime.now().isoformat(timespec="seconds")

    record = {
        "timestamp": timestamp,
        "filename": file.filename or "water_sample.jpg",
        "volume_liters": volume_liters,
        "brightness": brightness,
        "contamination_level": level,
        "recommendation": rec,
        "filtering_steps": steps,
    }

    store = load_store()
    _, acc = authenticate_account(
        store,
        raw_name=account_name,
        raw_password=password,
        allow_create=True,
    )
    acc["analyses"].append(record)
    acc["analyses"] = acc["analyses"][-50:]
    save_store(store)

    return {
        **record,
        "account_name": acc["account_name"],
        "created_by": CREATORS_NAME,
    }


@app.post("/chat")
async def chat_with_ai(payload: ChatRequest):
    reply = generate_chat_reply(
        question=payload.question,
        vol=payload.volume_liters,
        lvl=payload.contamination_level,
        bright=payload.brightness,
    )

    store = load_store()
    clean = (payload.account_name or "guest").strip() or "guest"
    key = clean.lower()
    accounts = store.setdefault("accounts", {})
    if key in accounts:
        acc = accounts[key]
        stored_hash = acc.get("password_hash")
        can_save = (
            (not stored_hash)
            or (not payload.password)
            or verify_password(payload.password or "", stored_hash)
        )
    else:
        acc = {
            "account_name": clean,
            "password_hash": hash_password(payload.password) if payload.password else None,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "analyses": [],
            "chats": [],
        }
        accounts[key] = acc
        can_save = True

    if can_save:
        acc["chats"].append({"role": "user", "content": payload.question})
        acc["chats"].append({"role": "assistant", "content": reply})
        acc["chats"] = acc["chats"][-40:]
        save_store(store)

    return {
        "reply": reply,
        "created_by": CREATORS_NAME,
        "account_name": acc["account_name"],
    }