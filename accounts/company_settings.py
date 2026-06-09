"""Load/save HRMS company + payslip branding (JSON file)."""

import json
import os

from django.conf import settings


SETTINGS_FILE = os.path.join(settings.BASE_DIR, "data", "hrms_company_settings.json")


def _defaults():
    return {
        "company_name": getattr(settings, "HRMS_COMPANY_NAME", "InDataAi"),
        "company_legal_name": getattr(
            settings, "HRMS_COMPANY_LEGAL_NAME", "INDATAAI PRIVATE LIMITED"
        ),
        "company_tagline": getattr(
            settings, "HRMS_COMPANY_TAGLINE", "Software Solutions"
        ),
        "company_address": getattr(settings, "HRMS_COMPANY_ADDRESS", ""),
        "company_website": getattr(settings, "HRMS_COMPANY_WEBSITE", ""),
        "company_email": getattr(settings, "HRMS_COMPANY_EMAIL", ""),
        "company_phone": getattr(settings, "HRMS_COMPANY_PHONE", ""),
        "company_gstin": getattr(settings, "HRMS_COMPANY_GSTIN", ""),
        "logo_static": getattr(settings, "HRMS_COMPANY_LOGO", "img/indataai-logo.png"),
        "logo_media": "",
        "payslip_footer": (
            "This is a computer generated payslip and does not require signature"
        ),
    }


def get_company_settings():
    data = _defaults()
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as handle:
                stored = json.load(handle)
            if isinstance(stored, dict):
                data.update(stored)
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    return data


def save_company_settings(payload):
    current = get_company_settings()
    allowed_keys = set(_defaults().keys())
    for key, value in (payload or {}).items():
        if key in allowed_keys and value is not None:
            current[key] = value
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    with open(SETTINGS_FILE, "w", encoding="utf-8") as handle:
        json.dump(current, handle, indent=2, ensure_ascii=False)
    return current


def get_logo_url(data=None):
    data = data or get_company_settings()
    media = (data.get("logo_media") or "").strip()
    if media:
        return settings.MEDIA_URL + media.lstrip("/")
    static_path = (data.get("logo_static") or _defaults()["logo_static"]).strip()
    return settings.STATIC_URL + static_path.lstrip("/")
