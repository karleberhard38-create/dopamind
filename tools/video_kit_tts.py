"""Vertont die Drehbücher in video/kit/videos/*.json Satz für Satz mit edge-tts (Platzhalter-Stimme, nur Test).
Schreibt video/kit/audio/<video>-<szene>-<satz>.mp3 und video/kit/videos/<video>.audio.json (Wort-Zeitstempel)."""
import asyncio, glob, json, os
import edge_tts
RATE = '+14%'

async def vertone(text, voice, pfad):
    try: com = edge_tts.Communicate(text, voice, rate=RATE, boundary='WordBoundary')
    except TypeError: com = edge_tts.Communicate(text, voice, rate=RATE)
    w = []
    with open(pfad, 'wb') as f:
        async for ch in com.stream():
            if ch['type'] == 'audio': f.write(ch['data'])
            elif ch['type'] == 'WordBoundary': w.append([round(ch['offset']/1e7, 3), round((ch['offset']+ch['duration'])/1e7, 3), ch['text']])
    return w

async def main():
    os.makedirs('video/kit/audio', exist_ok=True)
    for f in sorted(glob.glob('video/kit/videos/*.json')):
        if f.endswith('.audio.json'): continue
        vid = os.path.basename(f)[:-5]; v = json.load(open(f, encoding='utf-8')); out = []
        for si, s in enumerate(v['scenes']):
            row = []
            for li, line in enumerate(s['lines']):
                say = line.replace('*', '') if isinstance(line, str) else line.get('say')
                a = f'audio/{vid}-{si}-{li}.mp3'
                row.append({'a': a, 'w': await vertone(say, v['voice'], 'video/kit/' + a)})
            out.append(row); print(vid, si, flush=True)
        json.dump(out, open(f'video/kit/videos/{vid}.audio.json', 'w'), ensure_ascii=False)

asyncio.run(main())
