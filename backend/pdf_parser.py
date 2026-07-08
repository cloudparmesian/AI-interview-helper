import re
from io import BytesIO

try:
    import fitz
except ImportError:
    fitz = None


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_pdf(file_bytes: bytes) -> str:
    """从 PDF 二进制内容中提取文本。"""
    if not file_bytes:
        raise ValueError("PDF 文件为空")

    if fitz is None:
        raise RuntimeError("未安装 PyMuPDF，请执行 pip install pymupdf")

    try:
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            parts = []
            for page in doc:
                parts.append(page.get_text("text"))
            text = "\n".join(parts)
    except Exception as exc:
        raise ValueError(f"PDF 解析失败: {exc}") from exc

    cleaned = clean_text(text)
    if not cleaned:
        raise ValueError("未能从 PDF 中提取到文本，请改用手动粘贴")
    return cleaned


def parse_pdf_upload(upload_file) -> str:
    content = upload_file.file.read()
    return parse_pdf(content)
