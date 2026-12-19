"""Hörprobe mit Microsoft-Edge-Neural-Stimmen über edge-tts (kostenlos, inoffiziell, nur zum Testen).
Schreibt video/stimmen/edge/<stimme>.mp3 und <stimme>-schnell.mp3."""
import asyncio, json, os
import edge_tts

TEXT = 'Schau mal nach oben. Da oben ist nur Luft, und trotzdem ist der Himmel blau. Wie kann das sein?'
STIMMEN = {
    'seraphina': 'de-DE-SeraphinaMultilingualNeural',
    'florian': 'de-DE-FlorianMultilingualNeural',
    'katja': 'de-DE-KatjaNeural',
    'conrad': 'de-DE-ConradNeural',
    'amala': 'de-DE-AmalaNeural',
    'killian': 'de-DE-KillianNeural',
}
ZIEL = 'video/stimmen/edge'

async def main():
    os.makedirs(ZIEL, exist_ok=True)
    fertig = []
    for name, voice in STIMMEN.items():
        try:
            for suffix, rate in (('', '+0%'), ('-schnell', '+10%')):
                await edge_tts.Communicate(TEXT, voice, rate=rate).save(f'{ZIEL}/{name}{suffix}.mp3')
            fertig.append(name); print('fertig:', name, flush=True)
        except Exception as e:
            print('fehlgeschlagen:', name, e, flush=True)
    json.dump({'text': TEXT, 'stimmen': fertig}, open(f'{ZIEL}/liste.json', 'w'), ensure_ascii=False, indent=1)

asyncio.run(main())
