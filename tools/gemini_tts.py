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
                if e.code == 429 and 'PerDay' in msg: weiter = True; break
                if e.code in (429, 500, 503): time.sleep(30 * (versuch + 1)); continue
                if e.code == 400 and 'voice' in msg.lower(): weiter = True; break
                raise
        AKTIV['i'] += 1; log('wechsle Modell ->', modelle_[AKTIV['i']] if AKTIV['i'] < len(modelle_) else 'keins mehr')
    raise RuntimeError('Kein Modell mit freiem Kontingent')

def szenen_aus_einem(wav, sk, out, log_id):
    """Ein Clip fürs ganze Video -> an den Sprechpausen in Szenen schneiden."""
    sc_lines = [[(l if isinstance(l, str) else l['text']).replace('*', '') for l in sc['lines']] for sc in sk['scenes']]
    flat = [l for L in sc_lines for l in L]
    ende = schnitt(wav)
    norm = wav.replace('.wav', '_n.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-af', f'atrim=0:{ende:.3f},loudnorm=I=-16:TP=-1.5', '-ar', '44100', norm], check=True)
    S, st = align(norm, flat)
    D = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', norm], capture_output=True, text=True).stdout)
    firsts = []; k = 0
    for L in sc_lines: firsts.append(k); k += len(L)
    cuts = [0.0]
    for fi in firsts[1:]:
        # Szenenwechsel = längste Sprechpause in der Nähe (Gemini macht dort eine Absatzpause)
        t = st[fi]; kand = [j for j in range(1, len(S)) if abs(S[j][0] - t) < 1.8 and S[j][0] > cuts[-1] + .5] or [min(range(1, len(S)), key=lambda j: abs(S[j][0] - t))]
        j = max(kand, key=lambda j: (S[j][0] - S[j-1][1]) - .08 * abs(S[j][0] - t))
        cuts.append((S[j-1][1] + S[j][0]) / 2); st = st[:fi] + [S[j][0]] + st[fi+1:]
    cuts.append(D); timing = []
    for si in range(len(sc_lines)):
        a, b = cuts[si], cuts[si+1]; mp3 = f'{out}/s{si}.mp3'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', norm, '-af', f'atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,areverse,afade=t=in:d=0.03,areverse,apad=pad_dur=0.12,adelay=150:all=1', '-ac', '1', '-ar', '44100', '-b:a', '128k', mp3], check=True, stderr=subprocess.DEVNULL)
        knack, t1 = putzen(mp3)
        _, st_s = align(mp3, sc_lines[si])  # pro Szene neu ausrichten, robuster als global
        at = [0] + [round(max(0, x - .05), 2) for x in st_s[1:]]
        timing.append({'src': f's{si}.mp3', 'at': at, 't1': t1}); log(log_id, 'Szene', si, 'geschnitten', timing[-1], 'Knacken' if knack else '')
    os.remove(norm)
    return timing

def main():
    req = json.load(open('video/tts/request.json', encoding='utf-8'))
    ms = modelle(); log('TTS-Modelle:', ms)
    if not ms: raise SystemExit('Kein TTS-Modell verfügbar')
    wunsch = req.get('models') or [req.get('model') or ms[0]]
    reihe = [m for m in wunsch if m in ms] + [m for m in ('models/gemini-3.8-flash-lite-tts', 'models/gemini-3.8-flash-tts', 'models/gemini-3.1-flash-tts-preview') if m in ms and m not in wunsch]
    voice = req.get('voice') or VOICE; log('Reihenfolge', reihe, voice)
    for v in req['videos']:
        sk = json.load(open(v['script'], encoding='utf-8')); out = f"video/tts/{v['id']}"; os.makedirs(out, exist_ok=True)
        stimme = v.get('voice') or voice
        eigene = [m for m in (v.get('models') or []) if m in ms]
        modelle_v = eigene or reihe
        if eigene: AKTIV['i'] = 0
        text = '\n\n'.join(' '.join((l if isinstance(l, str) else l['text']).replace('*', '') for l in sc['lines']) for sc in sk['scenes'])
        pcm, mime, model = sprich(modelle_v, text, stimme)
        rate = int(mime.split('rate=')[1].split(';')[0]) if 'rate=' in mime else 24000
        wav = f'{out}/ganz.wav'
        with wave.open(wav, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
        timing = szenen_aus_einem(wav, sk, out, v['id']); os.remove(wav)
        json.dump({'model': model, 'voice': stimme, 'scenes': timing}, open(f'{out}/timing.json', 'w'), indent=1)
        log(v['id'], 'fertig', model, stimme); time.sleep(25)

if __name__ == '__main__':
    try: main()
    finally: open('video/tts/log.txt', 'w').write('\n'.join(LOG))
