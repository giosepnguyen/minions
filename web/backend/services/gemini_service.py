
import time
import os
import json

from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types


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


def generate_healthguide_response(input_data: dict) -> dict:
    if client is None:
        raise RuntimeError("GEMINI_API_KEY chưa được cấu hình.")

    system_prompt = load_system_prompt()

    # Tách ảnh khỏi dữ liệu JSON.
    # Hai key nội bộ này sẽ được main.py bổ sung khi người dùng gửi ảnh.
    image_bytes = input_data.get("_image_bytes")
    image_mime_type = input_data.get("_image_mime_type")

    # Không đưa bytes ảnh vào json.dumps().
    text_input = {
        key: value
        for key, value in input_data.items()
        if key not in ("_image_bytes", "_image_mime_type")
    }

    request_content = (
        "Dưới đây là dữ liệu đầu vào của phiên đánh giá:\n"
        + json.dumps(
            text_input,
            ensure_ascii=False,
            default=str
        )
    )

    # Gemini nhận văn bản và ảnh trong cùng một request.
    contents = [types.Part.from_text(text=request_content)]

    if image_bytes:
        if not image_mime_type:
            raise ValueError("Thiếu MIME type của ảnh.")

        contents.append(
            types.Part.from_bytes(
                data=image_bytes,
                mime_type=image_mime_type
            )
        )

    response = None
    max_attempts = 3

    for attempt in range(max_attempts):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config={
                    "system_instruction": system_prompt,
                    "response_mime_type": "application/json",
                    "temperature": 0.2,
                },
            )
            break

        except errors.ServerError as exc:
            if exc.code != 503 or attempt == max_attempts - 1:
                raise

            wait_seconds = 2 ** attempt

            print(
                f"Gemini 503 - retry {attempt + 1}/2 "
                f"after {wait_seconds}s"
            )

            time.sleep(wait_seconds)

    if response is None or not response.text:
        raise RuntimeError("Gemini trả về nội dung rỗng.")

    try:
        result = json.loads(response.text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "Gemini trả về JSON không hợp lệ."
        ) from exc

    if not isinstance(result, dict):
        raise RuntimeError(
            "Kết quả Gemini phải là một JSON object."
        )

    return result
