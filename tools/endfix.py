"""Entfernt das Gemini-End-Knacken aus einer fertigen mp3.
Signatur: nach Stille ein kurzer lauter Stoß (<=60 ms), dessen Nulldurchgänge steigen (Rauschen), danach nichts mehr."""
import subprocess, shutil
import numpy as np
SR = 24000
def _pcm(f):
    b = subprocess.run(['ffmpeg', '-v', 'quiet', '-i', f, '-f', 's16le', '-ac', '1', '-ar', str(SR), '-'], capture_output=True).stdout
    return np.frombuffer(b, np.int16) / 32768
def _fenster(x):
    w = SR // 100
    return [(np.abs(x[i*w:(i+1)*w]).max(), int((np.diff(np.sign(x[i*w:(i+1)*w])) != 0).sum())) for i in range(len(x) // w)]
def finde(f):
    b = _fenster(_pcm(f))
    last = max(i for i, (e, z) in enumerate(b) if e > .3)
    s = last
    while s > 0 and b[s-1][0] > .3: s -= 1
    if last - s + 1 <= 6 and max(e for e, _ in b[max(0, s-2):s]) < .05 and max(z for _, z in b[s:last+1]) > 55 and b[last][1] > b[s][1]:
        return s * 0.01 - 0.01
    return None
def sprachende(f):
    b = _fenster(_pcm(f)); return max(i for i, (e, _) in enumerate(b) if e > .03) * 0.01
def putzen(f):
    cut = finde(f)
    if cut is not None:
        tmp = f + '.tmp.mp3'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', f, '-af', f'atrim=0:{cut:.2f},areverse,afade=t=in:d=0.03,areverse,apad=pad_dur=0.12', '-ar', '44100', '-b:a', '128k', tmp], check=True)
        shutil.move(tmp, f)
    return cut, round(sprachende(f) + .05, 2)
