from flask import Flask, request, jsonify
import requests
import logging
import time
import os
from concurrent.futures import ThreadPoolExecutor

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ========== 配置区（优先读取环境变量）==========
BASE_URL = os.getenv('VOCECHAT_BASE_URL', 'http://127.0.0.1:3000')
BOT_API_KEY = os.getenv('BOT_API_KEY', '***')
BOT_UID = os.getenv('BOT_UID', '2')
OPENCLAW_URL = os.getenv('OPENCLAW_URL', 'http://127.0.0.1:18789/v1/chat/completions')
OPENCLAW_API_KEY = os.getenv('OPENCLAW_API_KEY', 'Bearer ***')
OPENCLAW_AGENT_ID = os.getenv('OPENCLAW_AGENT_ID', 'main')
OPENCLAW_USER = os.getenv('OPENCLAW_USER', 'zhangxiangxiang')
# ============================

# 后台线程池，最多 5 个并发 AI 请求
_executor = ThreadPoolExecutor(max_workers=5)

# 消息去重缓存：{mid: timestamp}，TTL 5 分钟
_seen_mids: dict[str, float] = {}
_seen_lock = __import__('threading').Lock()
_MID_TTL = 300  # 秒


def _is_duplicate(mid) -> bool:
    """返回 True 表示该消息已处理过（重复），同时清理过期记录。"""
    if mid is None:
        return False
    now = time.time()
    with _seen_lock:
        # 清理过期
        expired = [k for k, t in _seen_mids.items() if now - t > _MID_TTL]
        for k in expired:
            del _seen_mids[k]
        mid_str = str(mid)
        if mid_str in _seen_mids:
            return True
        _seen_mids[mid_str] = now
        return False


@app.route('/webhook', methods=['GET'])
def demo_get():
    return jsonify({'msg': 'success'}), 200


@app.route('/webhook', methods=['POST'])
def demo_post():
    data = request.get_json(silent=True)
    if not data:
        logger.warning("收到无效请求体")
        return jsonify({'msg': 'invalid json'}), 400

    from_uid = data.get('from_uid')
    target = data.get('target', {})
    detail = data.get('detail', {})
    mid = data.get('mid')

    # 过滤非新消息事件（编辑、删除等不触发 AI）
    if detail.get('type') != 'normal':
        logger.info(f"忽略非新消息事件 type={detail.get('type')}")
        return jsonify({'msg': 'ignored'}), 200

    # 过滤 Bot 自身发出的消息，防止无限循环
    if BOT_UID and str(from_uid) == str(BOT_UID):
        logger.info("忽略 Bot 自身消息")
        return jsonify({'msg': 'ignored'}), 200

    # 过滤文件类消息，无法传给 AI
    content_type = detail.get('content_type', '')
    if content_type == 'vocechat/file':
        logger.info("忽略文件类消息")
        return jsonify({'msg': 'ignored'}), 200

    content = detail.get('content', '').strip()
    if not content:
        return jsonify({'msg': 'empty content'}), 200

    # 去重：同一条消息不重复处理
    if _is_duplicate(mid):
        logger.info(f"忽略重复消息 mid={mid}")
        return jsonify({'msg': 'duplicate'}), 200

    # 判断回复目标：群组消息回复到群组，私聊消息回复到用户
    gid = target.get('gid')
    reply_target = ('group', gid) if gid else ('user', from_uid)

    logger.info(f"收到消息 mid={mid} from_uid={from_uid} target={target} content={content}")

    # 关键词直接处理
    if content == 'ping':
        send_message(reply_target, 'pong')
        return jsonify({'msg': 'success'}), 200

    # 耗时任务提交到线程池，立即返回 200
    _executor.submit(handle_ai_reply, reply_target, content, mid)

    return jsonify({'msg': 'success'}), 200


def handle_ai_reply(reply_target, content, mid=None):
    """线程池工作线程：调用 AI 并发送回复"""
    reply_result = call_openclaw_chat(content, mid)
    if reply_result is None:
        logger.error(f"OpenClaw 调用失败，跳过回复 mid={mid}")
        return

    choices = reply_result.get('choices', [])
    for choice in choices:
        reply_text = choice.get('message', {}).get('content', '')
        if reply_text:
            send_message(reply_target, reply_text)


def send_message(reply_target, message):
    """
    reply_target: ('user', uid) 或 ('group', gid)
    """
    target_type, target_id = reply_target
    if target_type == 'group':
        endpoint = f'{BASE_URL}/api/bot/send_to_group/{target_id}'
    else:
        endpoint = f'{BASE_URL}/api/bot/send_to_user/{target_id}'

    headers = {
        'Content-Type': 'text/markdown',
        'x-api-key': BOT_API_KEY,
        'accept': 'application/json; charset=utf-8'
    }
    try:
        response = requests.post(endpoint, data=message.encode('utf-8'), headers=headers, timeout=10)
        response.raise_for_status()
        logger.info(f"消息发送成功 to {target_type}={target_id}")
        return response.json()
    except Exception as e:
        logger.error(f"消息发送失败: {e}")
        return None


def call_openclaw_chat(message, mid=None):
    """调用 OpenClaw，失败时最多重试 2 次（仅对连接/超时类错误重试）。"""
    headers = {
        "Authorization": OPENCLAW_API_KEY,
        "Content-Type": "application/json",
        "x-openclaw-agent-id": OPENCLAW_AGENT_ID
    }
    payload = {
        "model": "openclaw:main",
        "user": OPENCLAW_USER,
        "messages": [{"role": "user", "content": message}]
    }

    max_retries = 2
    retry_delay = 3  # 秒

    for attempt in range(1, max_retries + 2):  # 1, 2, 3 次尝试
        try:
            response = requests.post(url=OPENCLAW_URL, headers=headers, json=payload, timeout=120)
            response.raise_for_status()
            result = response.json()
            logger.info(f"OpenClaw 调用成功 mid={mid}" + (f" (第{attempt}次尝试)" if attempt > 1 else ""))
            return result
        except requests.exceptions.Timeout:
            logger.warning(f"OpenClaw 请求超时 mid={mid} (第{attempt}次)")
        except requests.exceptions.ConnectionError:
            logger.warning(f"OpenClaw 连接失败 mid={mid} (第{attempt}次)")
        except requests.exceptions.HTTPError:
            status = response.status_code
            logger.error(f"OpenClaw HTTP 错误 {status} mid={mid}: {response.text}")
            # 5xx 可重试，4xx 不重试
            if status < 500:
                return None
        except Exception as e:
            logger.error(f"OpenClaw 未知错误 mid={mid}: {e}")
            return None

        if attempt <= max_retries:
            logger.info(f"等待 {retry_delay}s 后重试...")
            time.sleep(retry_delay)
            retry_delay *= 2  # 指数退避

    logger.error(f"OpenClaw 重试耗尽，放弃 mid={mid}")
    return None


if __name__ == '__main__':
    app.run(host='172.17.0.1', port=3001, debug=False, threaded=True)
