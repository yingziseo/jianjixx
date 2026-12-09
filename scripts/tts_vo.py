# 生成英文配音 + 逐词时间：python3 scripts/tts_vo.py <台词json> <输出前缀> [声音] [语速]
# 台词 json：{"lines": ["第一句", ...]}；输出 <前缀>.mp3 和 <前缀>.json（lines + words）
import asyncio, json, sys, edge_tts
src, out = sys.argv[1], sys.argv[2]
voice = sys.argv[3] if len(sys.argv) > 3 else "en-US-AndrewNeural"
rate = sys.argv[4] if len(sys.argv) > 4 else "+12%"
LINES = json.load(open(src))["lines"]
async def main():
    c = edge_tts.Communicate(" ".join(LINES), voice, rate=rate, boundary="WordBoundary")
    words = []
    with open(out + ".mp3", "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
    json.dump({"lines": LINES, "words": words}, open(out + ".json", "w"), indent=1, ensure_ascii=False)
asyncio.run(main())
