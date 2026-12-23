"""Vertont Video-Decks mit Gemini TTS (Stimme Bodi) über GEMINI_API_KEY.
Liest video/tts/request.json: {"videos":[{"id":..., "script": Pfad zur JSON mit scenes[].lines}]}
Pro Szene eine Anfrage (schont das Gratis-Kontingent). Danach werden die Satzanfänge an den Sprechpausen ausgerichtet.
Schreibt video/tts/<id>/s<n>.mp3, video/tts/<id>/timing.json und video/tts/log.txt."""
import base64, json, os, subprocess, sys, time, urllib.request, urllib.error, wave
sys.path.insert(0, os.path.dirname(__file__))
from align import align
from trim_tts import schnitt
from endfix import putzen

KEY = os.environ['GEMINI_API_KEY']; BASE = 'https://generativelanguage.googleapis.com/v1beta'
VOICE = os.environ.get('TTS_VOICE', 'Bodi'); LOG = []
def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)

def get(url):
    with urllib.request.urlopen(url, timeout=60) as r: return json.load(r)

def modelle():
    ms = get(f'{BASE}/models?key={KEY}&pageSize=200').get('models', [])
    tts = [m['name'] for m in ms if 'tts' in m['name'].lower() and 'generateContent' in m.get('supportedGenerationMethods', [])]
    tts.sort(key=lambda n: (('flash' not in n), n), reverse=False)
    return tts

AKTIV = {'i': 0}
def sprich(modelle_, text, voice):
    """Probiert die Modelle der Reihe nach; ist das Tageskontingent eines Modells weg, geht es zum nächsten."""
    while AKTIV['i'] < len(modelle_):
        model = modelle_[AKTIV['i']]
        body = {'contents': [{'parts': [{'text': text}]}],
                'generationConfig': {'responseModalities': ['AUDIO'],
                                     'speechConfig': {'voiceConfig': {'prebuiltVoiceConfig': {'voiceName': voice}}}}}
        req = urllib.request.Request(f'{BASE}/{model}:generateContent?key={KEY}', data=json.dumps(body).encode(),
                                     headers={'Content-Type': 'application/json'})
        weiter = False
        for versuch in range(3):
            try:
                with urllib.request.urlopen(req, timeout=180) as r: res = json.load(r)
                part = res['candidates'][0]['content']['parts'][0]['inlineData']
                return base64.b64decode(part['data']), part.get('mimeType', ''), model
            except urllib.error.HTTPError as e:
                msg = e.read().decode(); log('HTTP', e.code, model, msg[:1500])
                if e.code == 429 and ('quota' in msg.lower() or 'exhausted' in msg.lower()) and versuch >= 1: weiter = True; break
                if e.code in (429, 500, 503): time.sleep(25 * (versuch + 1)); continue
                if e.code == 400 and 'voice' in msg.lower(): weiter = True; break
                raise
        AKTIV['i'] += 1; log('wechsle Modell ->', modelle_[AKTIV['i']] if AKTIV['i'] < len(modelle_) else 'keins mehr')
    raise RuntimeError('Kein Modell mit freiem Kontingent')

def main():
    req = json.load(open('video/tts/request.json', encoding='utf-8'))
    ms = modelle(); log('TTS-Modelle:', ms)
    if not ms: raise SystemExit('Kein TTS-Modell verfügbar')
    wunsch = req.get('models') or [req.get('model') or ms[0]]
    reihe = [m for m in wunsch if m in ms] + [m for m in ('models/gemini-3.8-flash-lite-tts', 'models/gemini-3.8-flash-tts', 'models/gemini-3.1-flash-tts-preview') if m in ms and m not in wunsch]
    voice = req.get('voice') or VOICE; log('Reihenfolge', reihe, voice)
    for v in req['videos']:
        sk = json.load(open(v['script'], encoding='utf-8')); out = f"video/tts/{v['id']}"; os.makedirs(out, exist_ok=True); timing = []
        for si, sc in enumerate(sk['scenes']):
            lines = [l.replace('*', '') if isinstance(l, str) else l['text'].replace('*', '') for l in sc['lines']]
            pcm, mime, model = sprich(reihe, ' '.join(lines), voice)
            rate = 24000
            if 'rate=' in mime: rate = int(mime.split('rate=')[1].split(';')[0])
            wav = f'{out}/s{si}.wav'
            with wave.open(wav, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
            mp3 = f'{out}/s{si}.mp3'
            ende = schnitt(wav)  # Gemini hängt am Schluss ein Knacken an
            subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', wav, '-af', f'atrim=0:{ende:.3f},loudnorm=I=-16:TP=-1.5,afade=t=in:d=0.04,areverse,afade=t=in:d=0.04,areverse,apad=pad_dur=0.12,adelay=150:all=1', '-ac', '1', '-ar', '44100', '-b:a', '128k', mp3], check=True)
            S, st = align(wav, lines); os.remove(wav)
            knack, dur = putzen(mp3); log('  End-Knacken', 'entfernt bei %.2f' % knack if knack else 'keins')
            timing.append({'src': f"s{si}.mp3", 'at': [round(max(0, t - .05) + (.15 if i else 0), 2) for i, t in enumerate(st)], 't1': round(dur, 2)})
            log(v['id'], 'Szene', si, 'fertig', model, timing[-1]); time.sleep(8)
        json.dump({'model': reihe[min(AKTIV['i'], len(reihe) - 1)], 'voice': voice, 'scenes': timing}, open(f'{out}/timing.json', 'w'), indent=1)

try: main()
finally: open('video/tts/log.txt', 'w').write('\n'.join(LOG))
