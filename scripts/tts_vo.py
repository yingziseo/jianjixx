import asyncio, json, sys, edge_tts
LINES = ["Meet the CYRIL R1-PRO.",
         "DOT and ECE certified.",
         "Magnetic quick-release visor.",
         "Sport spoiler built in.",
         "Now 20% off, with free U.S. shipping.",
         "Tap Shop Now."]
voice, rate, out = sys.argv[1], sys.argv[2], sys.argv[3]
async def main():
    c = edge_tts.Communicate(" ".join(LINES), voice, rate=rate, boundary="WordBoundary")
    words = []
    with open(out + ".mp3", "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append({"w": ch["text"], "s": ch["offset"]/1e7, "e": (ch["offset"]+ch["duration"])/1e7})
    json.dump({"lines": LINES, "words": words}, open(out + ".json", "w"), indent=1)
asyncio.run(main())
