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
LEER = set()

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
    # Szenenwechsel per DP: Pausen so wählen, dass jede Szene zu ihrer Silbenzahl passt (lange Pausen bevorzugt)
    from align import syl
    ss = [sum(syl(l) for l in L) for L in sc_lines]; rate = sum(ss) / sum(b - a for a, b in S)
    P = [(0.0, 0.0)] + [((S[j-1][1] + S[j][0]) / 2, S[j][0] - S[j-1][1]) for j in range(1, len(S))] + [(D, 0.0)]
    n = len(sc_lines); m = len(P); INF = 1e18
    def kosten(i0, i1, k): e = ss[k] / rate; return (P[i1][0] - P[i0][0] - e) ** 2 / max(e, 1) - .6 * P[i1][1]
    dp = [[INF] * m for _ in range(n + 1)]; bk = [[-1] * m for _ in range(n + 1)]; dp[0][0] = 0
    for k in range(n):
        for i0 in range(m):
            if dp[k][i0] >= INF: continue
            for i1 in range(i0 + 1, m):
                if (k == n - 1) != (i1 == m - 1): continue
                c = dp[k][i0] + kosten(i0, i1, k)
                if c < dp[k+1][i1]: dp[k+1][i1] = c; bk[k+1][i1] = i0
    idx = [m - 1]
    for k in range(n, 0, -1): idx.append(bk[k][idx[-1]])
    cuts = [P[i][0] for i in reversed(idx)][:-1]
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
    fertig = 0
    for v in req['videos']:
        out = f"video/tts/{v['id']}"
        if os.path.exists(f'{out}/timing.json') and not v.get('force'): log(v['id'], 'schon vertont, übersprungen'); continue
        sk = json.load(open(v['script'], encoding='utf-8')); os.makedirs(out, exist_ok=True)
        stimme = v.get('voice') or voice
        versuche = [tuple(t) for t in v.get('tries', [])] or [(m, stimme) for m in ([m for m in (v.get('models') or []) if m in ms] or reihe)]
        versuche = [(m, st) for m, st in versuche if m in ms]
        text = '\n\n'.join(' '.join((l if isinstance(l, str) else l['text']).replace('*', '') for l in sc['lines']) for sc in sk['scenes'])
        erg = None
        for m, st in versuche:
            if m in LEER: continue
            AKTIV['i'] = 0
            try: erg = sprich([m], text, st) + (st,); break
            except RuntimeError: LEER.add(m) if 'PerDay' in ''.join(LOG[-2:]) else None; log(v['id'], 'kein Erfolg mit', m, st)
            except Exception as e: log(v['id'], 'Fehler', m, st, repr(e)[:300])
        if not erg: log(v['id'], 'NICHT vertont (Kontingent?)'); continue
        pcm, mime, model, st = erg
        rate = int(mime.split('rate=')[1].split(';')[0]) if 'rate=' in mime else 24000
        wav = f'{out}/ganz.wav'
        with wave.open(wav, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
        try: timing = szenen_aus_einem(wav, sk, out, v['id'])
        except Exception as e: log(v['id'], 'Schnitt-Fehler', repr(e)[:300]); continue
        finally:
            if os.path.exists(wav): os.remove(wav)
        json.dump({'model': model, 'voice': st, 'scenes': timing}, open(f'{out}/timing.json', 'w'), indent=1)
        fertig += 1; log(v['id'], 'fertig', model, st); time.sleep(25)
    log('FERTIG', fertig, 'von', len(req['videos']))

if __name__ == '__main__':
    try: main()
    finally: open('video/tts/log.txt', 'w').write('\n'.join(LOG))
