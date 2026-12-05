
import os
import json
from pathlib import Path

from dotenv import load_dotenv
from google import genai


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROMPT_PATH = BACKEND_DIR / "prompts" / "healthguide_prompt.txt"

load_dotenv(BACKEND_DIR / ".env")

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

client = genai.Client(api_key=API_KEY) if API_KEY else None


def load_system_prompt() -> str:
    if not PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Không tìm thấy system prompt: {PROMPT_PATH}"
        )

    return PROMPT_PATH.read_text(encoding="utf-8")


def generate_healthguide_response(
    input_data: dict,
) -> dict:
    if client is None:
        raise RuntimeError("GEMINI_API_KEY chưa được cấu hình.")

    system_prompt = load_system_prompt()

    request_content = (
        "Dưới đây là dữ liệu đầu vào của phiên đánh giá:\n"
        + json.dumps(input_data, ensure_ascii=False, default=str)
    )

    response = client.models.generate_content(
        model=MODEL,
        contents=request_content,
        config={
            "system_instruction": system_prompt,
            "response_mime_type": "application/json",
            "temperature": 0.2,
        },
    )

    if not response.text:
        raise RuntimeError("Gemini trả về nội dung rỗng.")

    try:
        result = json.loads(response.text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "Gemini trả về JSON không hợp lệ."
        ) from exc

    if not isinstance(result, dict):
        raise RuntimeError("Kết quả Gemini phải là một JSON object.")

    return result
