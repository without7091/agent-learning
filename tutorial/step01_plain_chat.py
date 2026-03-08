from common import Client, strip_think_blocks

# 改这里来换任务
TASK = "用一句中文介绍什么是 Agent loop。"

client = Client()

messages = [
    {"role": "system", "content": "You are a concise tutor for beginners building AI agents."},
    {"role": "user",   "content": TASK},
]

message = client.chat(messages)
print(message["content"])
print(strip_think_blocks(message["content"]))
