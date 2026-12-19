"""Vertont ein Video-Deck mit Piper (kostenlos, läuft auf dem GitHub-Runner).

Liest video/script.json, spricht jeden Satz einzeln mit jeder Stimme aus STIMMEN,
fügt die Sätze pro Szene mit kurzen Pausen zusammen und schreibt:
  video/stimmen/<stimme>/voice1.mp3 ... voiceN.mp3
  video/stimmen/<stimme>/timing.json   (Szenenlänge und Startzeit jedes Satzes, für die Untertitel)
"""
import json, os, subprocess, sys, tempfile, urllib.request, wave

BASE = 'https://huggingface.co/rhasspy/piper-voices/resolve/main/de/de_DE'
# Name in der App: (Modell-Pfad, Tempo-Faktor für ffmpeg atempo)
STIMMEN = {
    'thorsten': ('thorsten/high/de_DE-thorsten-high', 1.08),
    'kerstin':  ('kerstin/low/de_DE-kerstin-low', 1.05),
    'ramona':   ('ramona/low/de_DE-ramona-low', 1.05),
}
PAUSE = 0.28  # Sekunden Pause zwischen Sätzen

# Alle deutschen Piper-Stimmen mit einem Sprecher, für die Hörprobe
PROBE_STIMMEN = {
    'thorsten-high': 'thorsten/high/de_DE-thorsten-high',
    'thorsten-medium': 'thorsten/medium/de_DE-thorsten-medium',
    'kerstin': 'kerstin/low/de_DE-kerstin-low',
    'ramona': 'ramona/low/de_DE-ramona-low',
    'eva': 'eva_k/x_low/de_DE-eva_k-x_low',
    'karlsson': 'karlsson/low/de_DE-karlsson-low',
    'pavoque': 'pavoque/low/de_DE-pavoque-low',
}
PROBE_TEXT = 'Schau mal nach oben. Da oben ist nur Luft, und trotzdem ist der Himmel blau. Wie kann das sein?'

def proben():
    from piper import PiperVoice
    cache = os.path.expanduser('~/.piper'); os.makedirs(cache, exist_ok=True)
    ziel = 'video/stimmen/proben'; os.makedirs(ziel, exist_ok=True)
    fertig = []
    for name, pfad in PROBE_STIMMEN.items():
        try:
            stimme = PiperVoice.load(lade(pfad, cache))
            with tempfile.TemporaryDirectory() as tmp:
                roh = os.path.join(tmp, 'p.wav'); sprich(stimme, PROBE_TEXT, roh)
                for tempo in ('1.0', '1.08'):
                    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', roh, '-af',
                                    f'atempo={tempo},loudnorm=I=-16:TP=-1.5', '-ar', '44100', '-ac', '1', '-b:a', '96k',
                                    f'{ziel}/{name}{"" if tempo == "1.0" else "-schnell"}.mp3'], check=True)
            fertig.append(name); print('Probe fertig:', name, flush=True)
        except Exception as e:
            print('Probe fehlgeschlagen:', name, e, flush=True)
    json.dump({'text': PROBE_TEXT, 'stimmen': fertig}, open(f'{ziel}/liste.json', 'w'), ensure_ascii=False, indent=1)

def lade(pfad, ziel):
    for ext in ('.onnx', '.onnx.json'):
        f = os.path.join(ziel, os.path.basename(pfad) + ext)
        if not os.path.exists(f):
            print('lade', pfad + ext, flush=True)
            urllib.request.urlretrieve(f'{BASE}/{pfad}{ext}', f)
    return os.path.join(ziel, os.path.basename(pfad) + '.onnx')

def sprich(stimme, text, wav_pfad):
    with wave.open(wav_pfad, 'wb') as wf:
        if hasattr(stimme, 'synthesize_wav'):   # piper-tts ab 1.3
            stimme.synthesize_wav(text, wf)
        else:                                   # piper-tts 1.2
            stimme.synthesize(text, wf)

def dauer(pfad):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', pfad],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())

def main():
    from piper import PiperVoice
    skript = json.load(open('video/script.json', encoding='utf-8'))
    cache = os.path.expanduser('~/.piper'); os.makedirs(cache, exist_ok=True)
    for name, (pfad, tempo) in STIMMEN.items():
        stimme = PiperVoice.load(lade(pfad, cache))
        ziel = f'video/stimmen/{name}'; os.makedirs(ziel, exist_ok=True)
        timing = []
        for si, szene in enumerate(skript['scenes'], 1):
            with tempfile.TemporaryDirectory() as tmp:
                teile, starts, t = [], [], 0.0
                for li, zeile in enumerate(szene['lines']):
                    roh = os.path.join(tmp, f'{li}.wav'); fertig = os.path.join(tmp, f'{li}.mp3')
                    sprich(stimme, zeile.get('say') or zeile['text'].replace('*', ''), roh)
                    # etwas schneller, Stille am Anfang/Ende weg, kurze Pause anhängen
                    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', roh, '-af',
                                    f'silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,atempo={tempo},apad=pad_dur={PAUSE}',
                                    '-ar', '44100', '-ac', '1', fertig], check=True)
                    starts.append(round(t, 2)); t += dauer(fertig); teile.append(fertig)
                liste = os.path.join(tmp, 'liste.txt')
                open(liste, 'w').write(''.join(f"file '{p}'\n" for p in teile))
                out = f'{ziel}/voice{si}.mp3'
                subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', liste,
                                '-af', 'loudnorm=I=-16:TP=-1.5', '-ar', '44100', '-ac', '1', '-b:a', '96k', out], check=True)
                timing.append({'t1': round(dauer(out) + 0.2, 2), 'at': starts})
        json.dump({'stimme': name, 'scenes': timing}, open(f'{ziel}/timing.json', 'w'), indent=1)
        print(name, 'fertig', [x['t1'] for x in timing], flush=True)

if __name__ == '__main__':
    sys.exit(proben() if '--proben' in sys.argv else main())
