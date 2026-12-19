"""Vertont ausgewählte Decks für den Video-Feed mit edge-tts (kostenlos, inoffiziell, nur zum Testen).
Schreibt video/feed/audio/<deck>-<karte>.mp3 und video/feed/feed.json (Texte, Stimme, Wort-Zeitstempel, Quiz)."""
import asyncio, json, os, re
import edge_tts

DECKS = ['himmel', 'coff', 'etf', 'polarlicht', 'schwaenzel', 'vulkan', 'koelnerdom', 'multitask', 'dm48', 'fledermaus']
STIMMEN = [('Amala', 'de-DE-AmalaNeural'), ('Killian', 'de-DE-KillianNeural')]
RATE = '+8%'
# Korrekturen am Sprechtext (fachlich oder Aussprache)
FIX = {('himmel', 3): 'Violett hat noch kürzere Wellen. Aber im Sonnenlicht steckt weniger Violett als Blau, und deine Augen sehen Blau viel besser. Darum siehst du Blau. Aber warum färbt sich derselbe Himmel abends plötzlich rot und gelb?'}
ZIEL = 'video/feed'

async def vertone(text, voice, pfad):
    try:
        com = edge_tts.Communicate(text, voice, rate=RATE, boundary='WordBoundary')
    except TypeError:  # ältere edge-tts-Versionen liefern WordBoundary von selbst
        com = edge_tts.Communicate(text, voice, rate=RATE)
    worte = []
    with open(pfad, 'wb') as f:
        async for ch in com.stream():
            if ch['type'] == 'audio':
                f.write(ch['data'])
            elif ch['type'] == 'WordBoundary':
                worte.append([round(ch['offset'] / 1e7, 3), round((ch['offset'] + ch['duration']) / 1e7, 3), ch['text']])
    return worte

async def main():
    alle = {d['id']: d for d in json.load(open('decks.json', encoding='utf-8'))}
    os.makedirs(f'{ZIEL}/audio', exist_ok=True)
    feed = []
    for i, did in enumerate(DECKS):
        d = alle[did]; name, voice = STIMMEN[i % 2]
        karten = []
        for k, (emoji, text) in enumerate(d['cards']):
            sprech = FIX.get((did, k), text)
            datei = f'audio/{did}-{k + 1}.mp3'
            worte = await vertone(sprech, voice, f'{ZIEL}/{datei}')
            karten.append({'emoji': emoji, 'text': sprech, 'audio': datei, 'words': worte})
            print(did, k + 1, len(worte), 'Wörter', flush=True)
        q = d.get('quiz') or []
        feed.append({'id': did, 'title': d['t'], 'k': d.get('k', ''), 'voice': name, 'cards': karten,
                     'quiz': q[-1] if q else None, 'sources': d.get('sources', [])[:3]})
    json.dump({'decks': feed}, open(f'{ZIEL}/feed.json', 'w', encoding='utf-8'), ensure_ascii=False)
    print('fertig', len(feed), 'Decks')

asyncio.run(main())
