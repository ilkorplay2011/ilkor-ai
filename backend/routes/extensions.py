"""Заготовка (stub) маршрутов для будущего расширения: генерация изображений через ComfyUI."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.auth import get_current_user
from config import COMFYUI_BASE_URL

router = APIRouter(prefix="/api", tags=["extensions"])


# ==============================================================================
# ГЕНЕРАЦИЯ ИЗОБРАЖЕНИЙ (ComfyUI API)
# ==============================================================================
class ImageGenerationRequest(BaseModel):
    """Параметры будущей генерации изображений через локальный ComfyUI."""

    prompt: str = Field(..., min_length=1, description="Текстовое описание изображения")
    negative_prompt: str = Field("", description="Чего избегать на изображении")
    width: int = Field(1024, ge=256, le=2048)
    height: int = Field(1024, ge=256, le=2048)
    steps: int = Field(20, ge=1, le=100)
    workflow: str = Field("default", description="Имя JSON-пайплайна ComfyUI")


@router.get("/images/status")
async def comfyui_status(user: dict = Depends(get_current_user)) -> dict:
    """Статус интеграции с ComfyUI (без утечки внутреннего URL обычным пользователям)."""
    payload: dict = {
        "implemented": False,
        "feature": "comfyui_image_generation",
        "configured": bool((COMFYUI_BASE_URL or "").strip()),
        "message": "Модуль генерации изображений (ComfyUI) подготовлен к подключению.",
    }
    if user.get("role") == "admin":
        payload["configured_url"] = COMFYUI_BASE_URL
    return payload


@router.post("/images/generate")
async def generate_image_stub(
    payload: ImageGenerationRequest,
    _user: dict = Depends(get_current_user),
) -> JSONResponse:
    """Заглушка эндпоинта генерации изображений через ComfyUI.

    TODO для реализации:
    1. Загрузить базовый workflow JSON (например, из `workflows/{payload.workflow}.json`).
    2. Подставить `payload.prompt`, `payload.negative_prompt`, `width`, `height`, `steps`
       в соответствующие ноды (CLIPTextEncode, EmptyLatentImage, KSampler).
    3. Отправить граф в ComfyUI: `POST {COMFYUI_BASE_URL}/prompt` с `client_id`.
    4. Ожидать завершения через WebSocket (`/ws?clientId=...`) или polling `GET /history/{prompt_id}`.
    5. Проксировать готовое изображение из `GET /view?filename=...` или вернуть URL/base64 на фронтенд.
    """
    return JSONResponse(
        status_code=501,
        content={
            "status": "not_implemented",
            "feature": "comfyui_image_generation",
            "configured": bool((COMFYUI_BASE_URL or "").strip()),
            "received_prompt": payload.prompt,
            "message": (
                "Генерация изображений через ComfyUI ещё не подключена. "
                "Используйте заготовку в backend/routes/extensions.py."
            ),
        },
    )
