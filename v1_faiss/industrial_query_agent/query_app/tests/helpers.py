"""测试辅助函数。"""

def fake_embedding(text: str) -> list[float]:
    total = sum(ord(char) for char in text)
    return [float(total % 17), float(len(text) % 19), float(text.lower().count("qsfp"))]


def fake_embed_texts(texts: list[str]) -> list[list[float]]:
    return [fake_embedding(text) for text in texts]
