"""Small helpers shared by the app."""

import os

import streamlit as st
from dotenv import load_dotenv
from pypdf import PdfReader

load_dotenv()


def get_key(name):
    # Find a key in .env or in Streamlit deployment secrets.
    value = os.getenv(name)
    if value:
        if "paste_your" in value.lower() or "your_" in value.lower():
            raise Exception(
                f"A required API key is missing. Open your .env file, add {name}, and restart the app."
            )
        return value
    try:
        value = st.secrets[name]
    except Exception:
        value = None
    if not value:
        raise Exception(
            f"A required API key is missing. Open your .env file, add {name}, and restart the app."
        )
    if "paste_your" in str(value).lower() or "your_" in str(value).lower():
        raise Exception(
            f"A required API key is missing. Open your .env file, add {name}, and restart the app."
        )
    return value


def read_resume(uploaded_file):
    # Read a PDF safely and return a useful amount of resume text.
    name = getattr(uploaded_file, "name", "")
    if not name.lower().endswith(".pdf"):
        raise Exception("That file is not a PDF. Please upload your resume as a .pdf file.")
    try:
        reader = PdfReader(uploaded_file)
        if reader.is_encrypted:
            raise Exception("encrypted")
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(pages).strip()
    except Exception:
        raise Exception(
            "I couldn't open this PDF. It may be damaged or password-protected. Please try another file."
        )
    if len(text) < 100:
        raise Exception(
            "I couldn't find any text in this PDF. It may be a scanned picture. "
            "Please upload a PDF where you can select and copy the text."
        )
    return text[:6000]


def clean_one_line(text, max_length):
    # Remove line breaks and repeated spaces before untrusted text enters instructions.
    cleaned = " ".join(str(text).split())
    return cleaned[:max_length]
