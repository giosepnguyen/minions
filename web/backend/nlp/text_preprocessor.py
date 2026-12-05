
import re
import unicodedata


def preprocess_text(text: str) -> str:
    """
    Chuẩn hóa văn bản người dùng nhập trước khi xử lý NLP.

    - Chuẩn hóa Unicode tiếng Việt.
    - Chuyển thành chữ thường.
    - Chuẩn hóa khoảng trắng.
    - Loại bỏ dấu câu và emoji.
    - Giữ nguyên các từ phủ định và ngữ cảnh.
    """

    if not isinstance(text, str):
        raise TypeError("Input must be a string")

    # Chuẩn hóa Unicode tiếng Việt
    text = unicodedata.normalize("NFC", text)

    # Chuyển thành chữ thường
    text = text.lower()

    # Thay dấu câu và ký tự đặc biệt bằng khoảng trắng
    text = re.sub(r"[^\w\s]|_", " ", text, flags=re.UNICODE)

    # Chuẩn hóa khoảng trắng
    text = re.sub(r"\s+", " ", text).strip()

    return text
