
import base64

from services.gemini_service import generate_healthguide_response


IMAGE_PATH = "test_image.png"

with open(IMAGE_PATH, "rb") as file:
    image_bytes = file.read()

test_input = {
    "test": "Analyze the provided image. Return a JSON object with image_received and visible_content.",
    "_image_bytes": image_bytes,
    "_image_mime_type": "image/png",
}

try:
    result = generate_healthguide_response(test_input)

    print("GEMINI IMAGE TEST OK")
    print(result)

except Exception as exc:
    print("GEMINI IMAGE TEST ERROR")
    print(type(exc).__name__)
    print(str(exc))
