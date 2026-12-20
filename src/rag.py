import math
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

POLICIES_DIR = Path(__file__).resolve().parent.parent / "data" / "policies"
CITATION_PATTERN = re.compile(r"\[(doc\d+#\d+)\]")

VIETNAMESE_STOPWORDS = {
    "và", "của", "cho", "các", "có", "là", "được", "trong", "với", "tại",
    "để", "nếu", "khi", "thì", "như", "hoặc", "từ", "đến", "hay", "không",
    "một", "những", "này", "đó", "về", "ở", "ra", "vào", "theo", "làm",
    "sao", "gì", "nào", "bao", "nhiêu", "mấy", "ạ", "nhé", "vậy", "ơi",
    "va", "cua", "cac", "co", "la", "duoc", "voi", "tai", "de", "neu",
    "thi", "nhu", "hoac", "tu", "den", "khong", "mot", "nhung", "nay",
    "do", "ve", "vao", "lam", "gi", "nao", "nhieu", "may", "a", "nhe",
}


@dataclass(frozen=True)
class PolicyChunk:
    citation_id: str  # e.g. "doc1#1"
    doc_id: str       # e.g. "doc1"
    doc_title: str
    section_title: str
    content: str
    source_file: str


def _strip_accents(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _tokenize(text: str) -> list[str]:
    lowered = text.lower()
    raw_words = re.findall(r"[0-9a-zA-ZÀ-ỹ]+", lowered)
    tokens: list[str] = []
    filtered: list[str] = []
    for w in raw_words:
        if w in VIETNAMESE_STOPWORDS:
            continue
        filtered.append(w)
        tokens.append(w)
        folded = _strip_accents(w)
        if folded != w:
            tokens.append(folded)
    # Add bigrams (accented + folded) to capture Vietnamese compound terms like "hoc phi", "bao luu"
    for i in range(len(filtered) - 1):
        bg = f"{filtered[i]}_{filtered[i + 1]}"
        tokens.append(bg)
        bg_folded = f"{_strip_accents(filtered[i])}_{_strip_accents(filtered[i + 1])}"
        if bg_folded != bg:
            tokens.append(bg_folded)
    return tokens


def load_policy_chunks(policies_dir: Path = POLICIES_DIR) -> list[PolicyChunk]:
    """Đọc tất cả file chính sách trong data/policies/ và tách thành chunk theo mục ##."""
    chunks: list[PolicyChunk] = []
    if not policies_dir.exists():
        return chunks

    for path in sorted(policies_dir.glob("*.md")):
        m = re.match(r"^(doc\d+)", path.stem.lower())
        doc_id = m.group(1) if m else path.stem.lower()
        text = path.read_text(encoding="utf-8").strip()
        lines = text.splitlines()

        doc_title = path.stem
        for line in lines:
            if line.startswith("# "):
                doc_title = line[2:].strip()
                break

        sections: list[tuple[str, list[str]]] = []
        current_heading: Optional[str] = None
        current_body: list[str] = []

        for line in lines:
            if line.startswith("## "):
                if current_heading is not None:
                    sections.append((current_heading, current_body))
                current_heading = line[3:].strip()
                current_body = []
            elif line.startswith("# "):
                continue
            else:
                if current_heading is not None:
                    current_body.append(line)

        if current_heading is not None:
            sections.append((current_heading, current_body))

        for idx, (sec_title, body_lines) in enumerate(sections, start=1):
            body = "\n".join(body_lines).strip()
            if not body:
                continue
            chunks.append(
                PolicyChunk(
                    citation_id=f"{doc_id}#{idx}",
                    doc_id=doc_id,
                    doc_title=doc_title,
                    section_title=sec_title,
                    content=body,
                    source_file=path.name,
                )
            )
    return chunks


class PolicyRetriever:
    """BM25 retriever thuần Python cho kho tài liệu chính sách của trung tâm."""

    def __init__(self, policies_dir: Path = POLICIES_DIR, k1: float = 1.5, b: float = 0.75) -> None:
        self.policies_dir = policies_dir
        self.k1 = k1
        self.b = b
        self.chunks = load_policy_chunks(policies_dir)
        self._doc_tokens: list[list[str]] = []
        self._doc_tf: list[dict[str, int]] = []
        self._df: dict[str, int] = {}
        self._avgdl = 0.0
        self._build_index()

    def _build_index(self) -> None:
        self._doc_tokens = []
        self._doc_tf = []
        self._df = {}
        total_len = 0

        for ch in self.chunks:
            # Give slight extra weight to section/doc titles by repeating them once
            full_text = f"{ch.doc_title} {ch.section_title} {ch.section_title} {ch.content}"
            toks = _tokenize(full_text)
            self._doc_tokens.append(toks)
            total_len += len(toks)
            tf: dict[str, int] = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            self._doc_tf.append(tf)
            for t in tf:
                self._df[t] = self._df.get(t, 0) + 1

        self._avgdl = (total_len / len(self.chunks)) if self.chunks else 0.0

    @property
    def valid_citations(self) -> set[str]:
        return {c.citation_id for c in self.chunks}

    def retrieve(self, query: str, top_k: int = 3) -> list[dict[str, Any]]:
        if not self.chunks or not query.strip():
            return []

        q_tokens = _tokenize(query)
        if not q_tokens:
            return []

        n_docs = len(self.chunks)
        scored: list[tuple[float, PolicyChunk]] = []

        for idx, ch in enumerate(self.chunks):
            tf_map = self._doc_tf[idx]
            dl = len(self._doc_tokens[idx])
            score = 0.0
            for qt in set(q_tokens):
                f = tf_map.get(qt, 0)
                if f == 0:
                    continue
                df = self._df.get(qt, 0)
                idf = math.log((n_docs - df + 0.5) / (df + 0.5) + 1.0)
                denom = f + self.k1 * (1.0 - self.b + self.b * (dl / (self._avgdl or 1.0)))
                score += idf * (f * (self.k1 + 1.0)) / denom
            if score > 0:
                scored.append((score, ch))

        scored.sort(key=lambda item: item[0], reverse=True)
        results: list[dict[str, Any]] = []
        for score, ch in scored[:top_k]:
            results.append(
                {
                    "citation": f"[{ch.citation_id}]",
                    "citation_id": ch.citation_id,
                    "doc_title": ch.doc_title,
                    "section_title": ch.section_title,
                    "content": ch.content,
                    "source_file": ch.source_file,
                    "score": round(score, 4),
                }
            )
        return results


_DEFAULT_RETRIEVER: Optional[PolicyRetriever] = None


def get_retriever() -> PolicyRetriever:
    global _DEFAULT_RETRIEVER
    if _DEFAULT_RETRIEVER is None:
        _DEFAULT_RETRIEVER = PolicyRetriever()
    return _DEFAULT_RETRIEVER


def search_policies(query: str, top_k: int = 3) -> dict[str, Any]:
    """Tra cứu tài liệu chính sách và FAQ của Trung tâm Toán Tư Duy Alpha (RAG).

    Chỉ đọc dữ liệu từ data/policies/ (Side-effect level 0).
    Không dùng để tra điểm số học sinh hay sĩ số lớp (dùng lookup_student / lookup_classes).
    Mỗi đoạn trả về có mã trích dẫn dạng [doc#n] để gắn vào câu trả lời.
    """
    clean_query = (query or "").strip()
    if len(clean_query) < 2:
        return {
            "ok": False,
            "error": "invalid_query",
            "hint": "Cần truyền từ khóa hoặc câu hỏi chính sách rõ ràng (tối thiểu 2 ký tự).",
        }

    k = max(1, min(int(top_k), 5))
    retriever = get_retriever()
    hits = retriever.retrieve(clean_query, top_k=k)
    if not hits:
        return {
            "ok": True,
            "count": 0,
            "results": [],
            "hint": "Không tìm thấy tài liệu chính sách khớp với câu hỏi. Hãy thử diễn đạt lại từ khóa.",
        }

    return {
        "ok": True,
        "count": len(hits),
        "results": hits,
        "citation_instruction": "Khi trả lời dựa trên các đoạn trên, hãy gắn trích dẫn [doc#n] tương ứng sau mỗi ý.",
    }


def validate_citations(
    answer: str,
    valid_citations: Optional[set[str]] = None,
) -> dict[str, Any]:
    """Kiểm tra trích dẫn dạng [doc#n] trong câu trả lời bằng code."""
    allowed = valid_citations if valid_citations is not None else get_retriever().valid_citations
    found = CITATION_PATTERN.findall(answer or "")
    unique_found = list(dict.fromkeys(found))
    invalid = [c for c in unique_found if c not in allowed]
    missing = len(unique_found) == 0

    return {
        "ok": (not missing) and (len(invalid) == 0),
        "citations_found": [f"[{c}]" for c in unique_found],
        "invalid_citations": [f"[{c}]" for c in invalid],
        "missing_citation": missing,
    }
