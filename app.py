import os
import random
import sys
from datetime import datetime

from test import chat_openai
from test1 import chat_anthropic
from test2 import chat_gemini


def call_model(prompt: str, backend: str, base_url: str, model: str) -> str:
    if backend == "openai":
        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("API_KEY", "")
        return chat_openai(prompt, f"{base_url}/v1", api_key, model)
    if backend == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("API_KEY", "")
        return chat_anthropic(prompt, base_url, api_key, model)
    if backend == "gemini":
        api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("API_KEY", "")
        api_endpoint = os.environ.get("GOOGLE_API_ENDPOINT", base_url)
        return chat_gemini(prompt, api_key, api_endpoint, model)
    raise SystemExit("MODEL_BACKEND 仅支持 openai、anthropic、gemini")


def main() -> None:
    backend = os.environ.get("MODEL_BACKEND", "openai").lower()
    base_url = os.environ.get("API_BASE_URL", "http://127.0.0.1:8045")
    model = os.environ.get("MODEL_NAME", "gemini-3-flash")

    style_prefix = ""
    topics = [
        "用一句话解释量子纠缠",
        "用比喻讲讲区块链",
        "写一个三行小诗",
        "推荐一首适合夜晚的歌",
        "提出一个提升专注力的小技巧",
    ]
    emojis = ["✨", "🎯", "🧠", "🌙", "🎵", "📚", "🧩", "⚡", "🍀", "🚀"]

    initial_prompt = " ".join(sys.argv[1:]).strip()
    if initial_prompt:
        prompt = f"{style_prefix}{initial_prompt}"
        print(call_model(prompt, backend, base_url, model))

    while True:
        try:
            user_input = input("你：").strip()
        except KeyboardInterrupt:
            print("\n已退出")
            break

        if not user_input:
            continue

        if user_input.lower() in {"/exit", "/quit", "exit", "quit"}:
            print("已退出")
            break

        if user_input == "/help":
            print("指令：/exit /quit /help /roll /emoji /topic /time /style")
            continue

        if user_input.startswith("/roll"):
            parts = user_input.split()
            sides = 6
            if len(parts) > 1 and parts[1].isdigit():
                sides = max(2, int(parts[1]))
            print(f"掷骰结果：{random.randint(1, sides)}")
            continue

        if user_input == "/emoji":
            print(random.choice(emojis))
            continue

        if user_input == "/topic":
            print(random.choice(topics))
            continue

        if user_input == "/time":
            print(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
            continue

        if user_input.startswith("/style"):
            style_prefix = user_input.replace("/style", "", 1).strip()
            if style_prefix:
                style_prefix = f"{style_prefix}\n"
                print("风格已更新")
            else:
                style_prefix = ""
                print("风格已清空")
            continue

        prompt = f"{style_prefix}{user_input}"
        print(call_model(prompt, backend, base_url, model))


if __name__ == "__main__":
    main()
