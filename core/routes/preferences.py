from fastapi import APIRouter, HTTPException

from database.connection import DatabaseError
from database.repositories import preferences, prompts
from exceptions import PremiereError
from model.preference import (Preference, PreferenceDraft, PromptEntry, PromptEntryDraft, PromptPreset,
                              PromptPresetDraft, PromptInstructions)
from service.preference import save_preference
from utils.text_layout import installed_font_names


router = APIRouter(prefix="/api/preferences")


@router.get("")
def list_preferences() -> list[Preference]:
    try:
        return preferences.list_preferences()
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法读取偏好。") from error


@router.get("/current")
def current_preference() -> Preference:
    try:
        return preferences.get_current_preference()
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法读取当前偏好。") from error


@router.get("/current/instructions")
def current_instructions() -> PromptInstructions:
    try:
        return prompts.current_instructions()
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法读取当前提示词预设。") from error


@router.get("/prompts")
def list_prompts() -> list[PromptEntry]:
    try:
        return prompts.list_prompts()
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法读取提示词。") from error


@router.get("/prompt-presets")
def list_prompt_presets() -> list[PromptPreset]:
    try:
        return prompts.list_prompt_presets()
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法读取提示词预设。") from error


def _save_prompt(prompt_id: str | None, draft: PromptEntryDraft) -> PromptEntry:
    try:
        result = prompts.save_prompt(prompt_id, draft)
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法保存提示词。") from error
    if result is None:
        raise HTTPException(404, "找不到该提示词。")
    return result


@router.post("/prompts", status_code=201)
def create_prompt(draft: PromptEntryDraft) -> PromptEntry:
    return _save_prompt(None, draft)


@router.put("/prompts/{prompt_id}")
def update_prompt(prompt_id: str, draft: PromptEntryDraft) -> PromptEntry:
    return _save_prompt(prompt_id, draft)


def _save_prompt_preset(preset_id: str | None, draft: PromptPresetDraft) -> PromptPreset:
    try:
        result = prompts.save_prompt_preset(preset_id, draft)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法保存提示词预设。") from error
    if result is None:
        raise HTTPException(404, "找不到该提示词预设。")
    return result


@router.post("/prompt-presets", status_code=201)
def create_prompt_preset(draft: PromptPresetDraft) -> PromptPreset:
    return _save_prompt_preset(None, draft)


@router.put("/prompt-presets/{preset_id}")
def update_prompt_preset(preset_id: str, draft: PromptPresetDraft) -> PromptPreset:
    return _save_prompt_preset(preset_id, draft)


@router.get("/fonts")
def local_fonts() -> list[str]:
    return installed_font_names()


def _save(preference_id: str | None, draft: PreferenceDraft) -> Preference:
    try:
        preference = save_preference(preference_id, draft.allowed_fonts, draft.prompt_preset_id, draft.ae_export_formats)
    except PremiereError as error:
        raise HTTPException(error.status, {"code": error.code, "message": str(error), **error.details}) from error
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法保存偏好。") from error
    if preference is None:
        raise HTTPException(404, "找不到该偏好。")
    return preference


@router.post("", status_code=201)
def create_preference(draft: PreferenceDraft) -> Preference:
    return _save(None, draft)


@router.put("/{preference_id}")
def update_preference(preference_id: str, draft: PreferenceDraft) -> Preference:
    return _save(preference_id, draft)


@router.post("/{preference_id}/activate")
def activate_preference(preference_id: str) -> Preference:
    try:
        preference = preferences.switch_preference(preference_id)
    except DatabaseError as error:
        raise HTTPException(503, "暂时无法切换偏好。") from error
    if preference is None:
        raise HTTPException(404, "找不到该偏好。")
    return preference
