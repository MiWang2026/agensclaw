"""
短剧知识 RAG 检索器

从用户 MongoDB（clawdb / novel 库）中检索短剧创作知识，为 DramaAgent 提供接地依据：
  - clawdb.rules            ：红果双档标准（结构化）+ 红线 + 格式硬指标 + workflow（合规基线）
  - clawdb.script_cache     ：真实短剧剧本范例（含分镜格式）
  - clawdb.knowledge        ：带"短剧"标签的通用/项目知识
  - novel.knowledge         ：台词库 / 写作技法（诡辩歪理、搞笑桥段等）
  - clawdb.novel_knowledge  ：流派特征 / 套路设计 / 情节套路分析

设计原则：
  - 始终附带「红果双档标准」基线（创作规制核心），其余按需命中。
  - 返回带来源标签的精简片段，避免一次性灌爆上下文。
  - rules 集合有两种文档形态（标准化结构 / 红线平铺），均做兼容渲染。
"""
from typing import Any, Dict, List, Optional
import re

try:
    import pymongo
    _MONGO_OK = True
except Exception:  # pragma: no cover
    _MONGO_OK = False

_MONGO_URI = "mongodb://localhost:27017"


def _client():
    if not _MONGO_OK:
        return None
    try:
        c = pymongo.MongoClient(_MONGO_URI, serverSelectionTimeoutMS=3000)
        c.admin.command("ping")
        return c
    except Exception:
        return None


def _norm(q: str) -> str:
    return (q or "").strip()


def _truncate(text: str, n: int = 600) -> str:
    text = (text or "").strip()
    if len(text) <= n:
        return text
    return text[:n] + " …(截断)"


def _search(db, col, query, fields, limit=3):
    if not query:
        return []
    pattern = re.compile(re.escape(query), re.IGNORECASE)
    flt = {"$or": [{f: pattern} for f in fields]}
    try:
        return list(db[col].find(flt).limit(limit))
    except Exception:
        return []


def _render_standard(d: Dict[str, Any], max_chars: int = 1400) -> str:
    """渲染红果标准化结构文档。优先 summary_table，补足关键红线/创作规则。"""
    parts: List[str] = []
    if d.get("summary_table"):
        rows = d["summary_table"]
        tbl = [" | ".join(str(c) for c in row) for row in rows[:14]]
        parts.append("核心指标速查表：\n" + "\n".join(tbl))
    if d.get("red_lines"):
        rl = ["· " + r.get("name", "") + "：" + str(r.get("red", "")) for r in d["red_lines"][:6]]
        parts.append("红线：" + "\n".join(rl))
    if d.get("creation_rules"):
        cr = ["· " + r.get("name", "") + "：" + str(r.get("desc", ""))[:120] for r in d["creation_rules"][:6]]
        parts.append("创作规则：" + "\n".join(cr))
    if d.get("format_metrics"):
        fm = ["· " + m.get("name", "") + " 目标=" + str(m.get("target", "")) + " 红线=" + str(m.get("red", "")) for m in d["format_metrics"][:6]]
        parts.append("格式指标：" + "\n".join(fm))
    text = "\n".join(p for p in parts if p)
    return _truncate(text, max_chars)


def _render_redline(d: Dict[str, Any]) -> str:
    name = d.get("name", "") or d.get("title", "")
    red = d.get("red", "")
    desc = d.get("desc", "")
    return f"{name}：红线={red}；{desc}"


def _render_generic(d: Dict[str, Any], content_keys=("content", "text", "body"), max_chars: int = 600) -> str:
    for k in content_keys:
        v = d.get(k)
        if not v:
            continue
        if isinstance(v, (dict, list)):
            v = str(v)
        if str(v).strip():
            return _truncate(str(v), max_chars)
    # 兜底：拼接可见文本字段
    bits = []
    for k, v in d.items():
        if k in ("_id", "title", "name", "category", "type", "updated_at", "created_at", "source", "tags", "keywords"):
            continue
        if isinstance(v, (str, int, float)) and str(v).strip():
            bits.append(f"{k}: {v}")
    return _truncate("；".join(bits), max_chars)


def render_doc(d: Dict[str, Any], source_label: str, max_chars: int = 600) -> str:
    """统一渲染：先识别文档形态，再选择渲染器。"""
    title = d.get("title") or d.get("name") or "(无标题)"
    cat = d.get("category") or d.get("type") or ""
    is_standard = any(k in d for k in ("red_lines", "creation_rules", "summary_table", "format_metrics"))
    if is_standard:
        body = _render_standard(d, max_chars=max_chars)
        return f"【{source_label}】{title}\n{body}"
    if "red" in d and ("name" in d or "title" in d):
        body = _render_redline(d)
        return f"【{source_label}{('/'+cat) if cat else ''}】{body}"
    body = _render_generic(d, max_chars=max_chars)
    return f"【{source_label}{('/'+cat) if cat else ''}】{title}\n{body}"


def _baseline_rules(client) -> List[str]:
    """始终返回红果双档标准基线。"""
    out: List[str] = []
    db = client["clawdb"]
    try:
        d = db["rules"].find_one({
            "$or": [
                {"title": {"$regex": "红果短剧爆款剧本标准化", "$options": "i"}},
                {"_id": "hongguo_2026_standard"},
            ]
        })
        if d:
            out.append(render_doc(d, "规则基线", max_chars=1100))
    except Exception:
        pass
    # 补充 2 条最具约束力的红线
    try:
        for d in db["rules"].find({"category": {"$in": ["红线(硬拦截)", "格式硬指标"]}}).limit(2):
            out.append(render_doc(d, "规则", max_chars=300))
    except Exception:
        pass
    return out


def query_drama_knowledge(query: str, scope: str = "all", top_n: int = 6) -> str:
    """
    检索短剧知识，返回带来源的精简片段文本。

    scope:
      all       : 全量（基线 + 规则 + 剧本范例 + 短剧知识 + 台词库 + 流派套路）
      rules     : 仅合规规则（红果标准 + 红线 + 格式硬指标）
      scripts   : 仅真实剧本范例
      dialogue  : 仅台词库 / 写作技法
      tropes    : 仅流派 / 套路分析
    """
    query = _norm(query)
    client = _client()
    if client is None:
        return "（知识库不可用：无法连接 MongoDB localhost:27017）"

    blocks: List[str] = []

    if scope in ("all", "rules"):
        for b in _baseline_rules(client):
            blocks.append(b)

    if scope in ("all", "rules"):
        db = client["clawdb"]
        for d in _search(db, "rules", query, ["title", "name", "content", "red", "desc", "category", "keywords"], limit=4):
            t = render_doc(d, "规则", max_chars=500)
            if t not in blocks:
                blocks.append(t)

    if scope in ("all", "scripts"):
        db = client["clawdb"]
        for d in _search(db, "script_cache", query, ["content", "filepath", "title"], limit=2):
            blocks.append(render_doc(d, "剧本范例", max_chars=700))

    if scope in ("all",):
        db = client["clawdb"]
        for d in _search(db, "knowledge", query, ["title", "content", "keywords"], limit=2):
            blob = str(d.get("content", "")) + str(d.get("title", ""))
            if "短剧" in blob:
                blocks.append(render_doc(d, "短剧知识", max_chars=500))

    if scope in ("all", "dialogue"):
        db = client["novel"]
        for d in _search(db, "knowledge", query, ["title", "content", "tags", "representative_lines"], limit=3):
            blocks.append(render_doc(d, "台词/技法", max_chars=500))

    if scope in ("all", "tropes"):
        db = client["clawdb"]
        for d in _search(db, "novel_knowledge", query, ["title", "content", "tags"], limit=3):
            blocks.append(render_doc(d, "流派/套路", max_chars=400))

    if not blocks:
        return "（未在知识库中检索到与「%s」相关的短剧知识）" % query

    joined = "\n\n".join(blocks)
    if len(joined) > 6000:
        joined = joined[:6000] + "\n…(知识片段已截断)"
    return joined


if __name__ == "__main__":
    import sys
    q = sys.argv[1] if len(sys.argv) > 1 else "甜宠 反转 钩子"
    print(query_drama_knowledge(q, scope="all", top_n=6))
