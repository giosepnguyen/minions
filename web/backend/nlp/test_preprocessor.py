
from nlp.text_preprocessor import preprocess_text

test_cases = [
    "  TÔI   KHÔNG BỊ SỐT!!! ",
    "Tôi bị ĐAU HỌNG 😥",
    "Tôi chưa từng bị đau đầu.",
    "Tôi đang ho, sốt và mệt mỏi!!!",

    # Các test bổ sung cho HealthGuide
    "Tôi không còn bị sốt",
    "Tôi bị sốt nhẹ",
    "Hôm qua tôi bị đau đầu",
    "Tôi KHÔNG khó thở"
]

for index, text in enumerate(test_cases, start=1):
    print(f"TEST CASE {index}")
    print("Input :", text)
    print("Output:", preprocess_text(text))
    print("-" * 50)