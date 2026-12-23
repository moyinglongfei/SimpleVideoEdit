from database.repositories import preferences
from exceptions import PremiereError
from model.preference import Preference
from utils.text_layout import choose_text_font, installed_font_names, normalize_font_names


def save_preference(
    preference_id: str | None,
    allowed_fonts: list[str] | None,
    prompt_preset_id: str | None = None,
    ae_export_formats: dict[str, str] | None = None,
) -> Preference | None:
    fonts = None if allowed_fonts is None else normalize_font_names(allowed_fonts)
    return preferences.save_preference(preference_id, fonts, prompt_preset_id, ae_export_formats)


def read_preference() -> dict:
    preference = preferences.get_current_preference()
    allowed = preference["allowed_fonts"]
    installed = installed_font_names()
    available = installed if allowed is None else [font for font in installed if font in allowed]
    return {**preference, "available_fonts": available}


def placement_font(text: str, font: str | None) -> str | None:
    preference = preferences.get_current_preference()
    try:
        return choose_text_font(text, font, preference["allowed_fonts"])
    except PremiereError as error:
        raise PremiereError(error.code, error.status, str(error), details={
            **error.details, "preference_id": preference["preference_id"], "allowed_fonts": preference["allowed_fonts"],
        }) from error
