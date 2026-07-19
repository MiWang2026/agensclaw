"""
后台任务 - 轮询视频生成状态
"""
import json
import asyncio
import urllib.request
import urllib.parse
from core.config import get_config
from core.storage import media_store


async def poll_pending_videos():
    """轮询所有待处理的视频任务"""
    config = get_config()
    root_url = config.agnes.base_url.rstrip("/").rsplit("/v1", 1)[0]
    
    while True:
        try:
            pending = media_store.get_pending_videos()
            for record in pending:
                video_id = record.get("video_id")
                if not video_id:
                    continue
                
                try:
                    url = f"{root_url}/agnesapi?video_id={urllib.parse.quote(str(video_id))}"
                    req = urllib.request.Request(
                        url,
                        headers={"Authorization": f"Bearer {config.agnes.api_key}"},
                        method="GET"
                    )
                    with urllib.request.urlopen(req, timeout=30) as r:
                        result = json.loads(r.read().decode("utf-8"))
                    
                    status = result.get("status")
                    if status in ("completed", "failed"):
                        update = {"status": status}
                        if status == "completed":
                            update["url"] = result.get("url", "")
                        elif status == "failed":
                            update["error"] = str(result.get("error", ""))
                        
                        media_store.update_video(video_id, update)
                except Exception as e:
                    print(f"轮询视频状态失败: {video_id} - {e}")
        except Exception as e:
            print(f"轮询任务异常: {e}")
        
        await asyncio.sleep(10)  # 每10秒轮询一次


def start_background_poll():
    """启动后台轮询"""
    import json
    loop = asyncio.new_event_loop()
    
    def run_loop():
        asyncio.set_event_loop(loop)
        loop.run_until_complete(poll_pending_videos())
    
    import threading
    thread = threading.Thread(target=run_loop, daemon=True)
    thread.start()
    print("后台视频轮询已启动")
