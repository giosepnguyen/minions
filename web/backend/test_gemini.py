
from services.gemini_service import generate_healthguide_response

try:
    response = generate_healthguide_response(
        'Return only this JSON: {"connection": "success"}'
    )
    print("GEMINI CONNECTION: SUCCESS")
    print("Response:", response)

except Exception as e:
    print("GEMINI CONNECTION: FAILED")
    print("Error:", type(e).__name__, str(e))
