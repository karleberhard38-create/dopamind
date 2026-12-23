"""Schneidet das Störgeräusch ab, das Gemini TTS ans Ende jeder Aufnahme hängt.
Erkennungsmerkmal (gemessen): nach mindestens 40 ms Stille kommen 3–6 Fenster (je 10 ms) mit fast
gleich hohem Pegel um 0,8 – ein "flacher" Knack – und danach ein kurzer abklingender Nachhall.
Echte Wörter (z. B. das letzte "Blau") haben einen schwankenden Pegel und bleiben erhalten."""
import subprocess, sys, numpy as np

def huelle(f, w=441):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', f, '-f', 's16le', '-ac', '1', '-ar', '44100', '-'], capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(float) / 32768
    return [float(np.abs(a[i:i + w]).max()) for i in range(0, len(a) - w, w)]

def sauberes_ende(f):
    env = huelle(f); n = len(env); fenster = 0.01
    start = max(0, n - 120)                       # nur in der letzten 1,2 s suchen
    for i in range(n - 3, start, -1):
        flach = env[i:i + 3]
        if min(flach) > .7 and max(flach) - min(flach) < .06 and max(env[max(0, i - 3):i]) < .08:
            return i * fenster                    # alles ab dem Knack weg; die Stille davor bleibt
    letzte = max((i for i in range(n) if env[i] > .03), default=n - 1)
    return (letzte + 1) * fenster                 # kein Knack gefunden: nur Stille am Ende kürzen

if __name__ == '__main__':
    for f in sys.argv[1:]: print(f, round(sauberes_ende(f), 2))

def sprachende(f, bis=None):
    env = huelle(f); k = len(env) if bis is None else int(round(bis / .01))
    return (max((i for i in range(min(k, len(env))) if env[i] > .03), default=0) + 1) * .01

def schnitt(f):
    """Schnittpunkt: hinter dem letzten Wort (plus 80 ms Ausklang), aber immer vor dem Knack."""
    k = sauberes_ende(f)
    return min(k, sprachende(f, k) + .08)
