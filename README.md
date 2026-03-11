# VoceChat Webhook 消息转发脚本

将 VoceChat 消息转发给 OpenClaw AI 助手的 Python 脚本。

## 背景与痛点

之前我用 Telegram、飞书等平台和 AI 助手对话，但遇到了这些问题：

| 平台 | 痛点 |
|------|------|
| 🚫 Telegram | 在国内使用极不稳定，频繁掉线、消息发不出去，必须开代理才能正常使用 |
| 🚫 飞书 | API 有很多限制，消息回调有频率限制，部分功能需要企业认证 |

**于是我决定：自己部署一个聊天平台！**

## 方案亮点

| 亮点 | 说明 |
|------|------|
| 🇨🇳 国产开源 | VoceChat 是国产开源聊天软件，国内可直接访问，无需任何代理 |
| 🏠 私有部署 | 所有数据存在自己的服务器，隐私安全，自己掌控 |
| ⚡ 稳定可靠 | 服务器 24 小时运行，消息秒发秒到，不存在第三方平台的各种不稳定因素 |
| 🔗 灵活可扩展 | Webhook 机制可以对接任何 AI 服务，你想接什么 AI 都可以 |

## 架构图

```
┌─────────────┐    Webhook     ┌─────────────────┐    API      ┌────────────┐
│  VoceChat   │ ──────────────→│  main.py 脚本   │─────────────→│  OpenClaw  │
│  用户发消息  │                │   (消息转发)     │              │   AI 处理   │
└─────────────┘                └─────────────────┘              └────────────┘
                                        ↓
                                 ┌─────────────────┐
                                 │ 发回 VoceChat   │
                                 │ (群或私聊)       │
                                 └─────────────────┘
```

## 功能特性

1. **接收 VoceChat Webhook 消息** - 监听 `/webhook` 路由，接收用户发送的消息
2. **消息过滤** - 自动过滤无效消息（机器人自己发的消息、文件消息、编辑/删除消息等）
3. **消息去重** - 5 分钟内相同消息不重复处理，防止 AI 重复回复
4. **智能回复目标** - 群组消息回复到群组，私聊消息回复到用户
5. **调用 AI API** - 将用户消息转发给 OpenClaw 处理
6. **重试机制** - 失败时最多重试 2 次，指数退避
7. **异步处理** - 使用线程池并发处理，Webhook 请求毫秒级响应

## 环境配置

脚本通过环境变量配置（可在 `main.py` 顶部查看）：

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| VOCECHAT_BASE_URL | VoceChat 服务地址 | http://127.0.0.1:3000 |
| BOT_API_KEY | 机器人 API Key | (需配置) |
| BOT_UID | 机器人 UID | 2 |
| OPENCLAW_URL | OpenClaw API 地址 | http://127.0.0.1:18789/v1/chat/completions |
| OPENCLAW_API_KEY | OpenClaw API Key | (需配置) |
| OPENCLAW_AGENT_ID | 使用的 Agent ID | main |
| OPENCLAW_USER | 对话用户名 | (需配置) |

## 启动服务

```bash
# 安装依赖
pip install flask requests

# 使用 nohup 后台运行
nohup python3 main.py &

# 查看运行状态
ps aux | grep main.py

# 查看日志
tail -f nohup.out
```

脚本默认监听 `172.17.0.1:3001`（需要与 Docker 容器内的 VoceChat 通信）。

## 配置 VoceChat Webhook

在 VoceChat 管理后台：
1. 进入「设置」→「Webhook」
2. 添加新 Webhook：
   - **URL**: `http://127.0.0.1:3001/webhook`
   - **事件**: 勾选「消息事件」
3. 保存并启用

## 服务器推荐

**需要一台有公网 IP 的 VPS 服务器！**

我用的是**野草云 VPS**（WNRI5X）：
- 4核 8G 内存
- 年付仅 **299 元**
- 续费保持原价，不涨价
- 👉 [点此注册](https://my.yecaoyun.com/affiliates.php)

我是通过 1Panel 面板一键部署的 VoceChat，安装和管理都非常方便。

## 演示环节

（待补充使用截图）

---

有问题欢迎提 Issue 或评论交流！