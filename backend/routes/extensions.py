"""Заготовки (stubs) маршрутов для будущих расширений: ComfyUI и python-pptx."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.auth import get_current_user
from config import COMFYUI_BASE_URL, PPTX_OUTPUT_DIR

router = APIRouter(prefix="/api", tags=["extensions"])


# ==============================================================================
# 1. ГЕНЕРАЦИЯ ИЗОБРАЖЕНИЙ (ComfyUI API)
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
async def comfyui_status(_user: dict = Depends(get_current_user)) -> dict:
    """Статус интеграции с ComfyUI."""
    return {
        "implemented": False,
        "feature": "comfyui_image_generation",
        "configured_url": COMFYUI_BASE_URL,
        "message": "Модуль генерации изображений (ComfyUI) подготовлен к подключению.",
    }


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
            "comfyui_url": COMFYUI_BASE_URL,
            "received_prompt": payload.prompt,
            "message": (
                "Генерация изображений через ComfyUI ещё не подключена. "
                "Используйте заготовку в backend/routes/extensions.py."
            ),
        },
    )


# ==============================================================================
# 2. ГЕНЕРАЦИЯ ПРЕЗЕНТАЦИЙ (python-pptx + Ilkor AI Pro)
# ==============================================================================
class PresentationRequest(BaseModel):
    """Параметры будущей генерации презентаций в формате .pptx."""

    topic: str = Field(..., min_length=1, description="Тема или бриф презентации")
    slides_count: int = Field(7, ge=3, le=30, description="Количество слайдов")
    language: str = Field("ru", description="Язык презентации")
    style: str = Field("corporate", description="Визуальный шаблон презентации")
    context: str = Field("", description="Дополнительные тезисы или выдержки из ТЗ")


@router.post("/presentations/generate")
async def generate_presentation_stub(
    payload: PresentationRequest,
    _user: dict = Depends(get_current_user),
) -> JSONResponse:
    """Заглушка эндпоинта генерации презентаций (.pptx) через python-pptx.

    TODO для реализации:
    1. Этап 1 (Контент): отправить запрос модели `ilkor-pro` (Ollama `/api/chat`
       с `format="json"`), чтобы сгенерировать структуру слайдов (заголовок, тезисы,
       заметки спикера, подсказки для визуала).
    2. Этап 2 (Сборка .pptx): установить `python-pptx`, создать `Presentation()`,
       заполнить слайды по выбранному шаблону (`payload.style`), сохранить результат
       в `io.BytesIO()` (или `PPTX_OUTPUT_DIR`).
    3. Вернуть файл через `StreamingResponse` с MIME-типом
       `application/vnd.openxmlformats-officedocument.presentationml.presentation`
       и заголовком `Content-Disposition: attachment; filename="presentation.pptx"`.
    """
    return JSONResponse(
        status_code=501,
        content={
            "status": "not_implemented",
            "feature": "pptx_presentation_generation",
            "output_dir": PPTX_OUTPUT_DIR,
            "received_topic": payload.topic,
            "slides_count": payload.slides_count,
            "message": (
                "Генерация презентаций через python-pptx ещё не подключена. "
                "Используйте заготовку в backend/routes/extensions.py."
            ),
        },
    )
