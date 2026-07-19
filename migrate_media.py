"""
迁移 clawdb.media_assets -> AgensClaw media_store.json
"""
import json
import os
from datetime import datetime
from pymongo import MongoClient


def migrate():
    # 连接 MongoDB
    client = MongoClient('mongodb://localhost:27017/')
    db = client['clawdb']
    collection = db['media_assets']
    
    # 查询所有记录
    records = list(collection.find({}))
    print(f"找到 {len(records)} 条 media_assets 记录")
    
    if not records:
        print("没有数据需要迁移")
        return
    
    # 转换为 MediaStore 格式
    store_records = []
    for doc in records:
        # 检查是否已有 url 字段
        url = doc.get('url') or doc.get('image_url') or doc.get('video_url') or ''
        if not url:
            continue
        
        # 判断类型
        media_type = 'image'
        if 'video' in doc.get('type', '') or 'video_url' in doc:
            media_type = 'video'
        
        record = {
            "id": doc.get('_id', '') if isinstance(doc.get('_id'), str) else str(doc.get('_id', '')),
            "url": url,
            "type": media_type,
            "prompt": doc.get('prompt', ''),
            "created_at": doc.get('created_at', datetime.now().isoformat()),
        }
        
        # 保留其他字段
        for key in ['project_id', 'shot_id', 'episode_id', 'source', 'size', 'ratio']:
            if key in doc:
                record[key] = doc[key]
        
        store_records.append(record)
    
    # 保存到 media_store.json
    output_path = os.path.join(os.path.dirname(__file__), 'media_store.json')
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(store_records, f, ensure_ascii=False, indent=2)
    
    print(f"已导出 {len(store_records)} 条记录到 {output_path}")


if __name__ == '__main__':
    migrate()
