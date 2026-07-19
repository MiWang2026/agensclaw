"""
媒体存储 - 保存生成的图片/视频记录
使用 JSON 文件持久化存储
"""
import os
import json
from datetime import datetime
from typing import List, Dict, Optional


class MediaStore:
    """媒体存储"""
    
    def __init__(self, store_file: str = None):
        if store_file is None:
            store_file = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                "media_store.json"
            )
        self._store_file = store_file
        self._records: List[Dict] = []
        self._load()
    
    def _load(self):
        """从文件加载记录"""
        if os.path.exists(self._store_file):
            try:
                with open(self._store_file, "r", encoding="utf-8") as f:
                    self._records = json.load(f)
            except Exception:
                self._records = []
        else:
            self._records = []
    
    def _save(self):
        """保存记录到文件"""
        try:
            with open(self._store_file, "w", encoding="utf-8") as f:
                json.dump(self._records, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存媒体记录失败: {e}")
    
    def add(self, url: str, media_type: str, prompt: str = "", **kwargs) -> Dict:
        """添加一条记录"""
        record = {
            "id": f"media_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}",
            "url": url,
            "type": media_type,  # image, video
            "prompt": prompt,
            "created_at": datetime.now().isoformat(),
            **kwargs
        }
        self._records.insert(0, record)  # 最新的在前面
        self._save()
        return record
    
    def list_all(self, limit: int = 100, offset: int = 0) -> List[Dict]:
        """列出所有记录"""
        return self._records[offset:offset + limit]
    
    def get(self, record_id: str) -> Optional[Dict]:
        """获取单条记录"""
        for r in self._records:
            if r["id"] == record_id:
                return r
        return None
    
    def delete(self, record_id: str) -> bool:
        """删除记录"""
        for i, r in enumerate(self._records):
            if r["id"] == record_id:
                self._records.pop(i)
                self._save()
                return True
        return False
    
    def update_video(self, video_id: str, patch: Dict) -> bool:
        """按 video_id 更新视频记录"""
        for record in self._records:
            if record.get("video_id") == video_id:
                record.update(patch)
                self._save()
                return True
        return False
    
    def get_pending_videos(self) -> List[Dict]:
        """获取所有待处理的视频记录"""
        return [r for r in self._records if r.get("type") == "video" and r.get("status") in ("queued", "in_progress")]
    
    def clear(self):
        """清空所有记录"""
        self._records = []
        self._save()


# 全局存储实例
media_store = MediaStore()
