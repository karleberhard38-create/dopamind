"""Schneidet das Störgeräusch ab, das Gemini TTS ans Ende jeder Aufnahme hängt
(kurze Pause, dann ein lauter Knack von ~50 ms). Gibt die Länge der sauberen Sprache zurück."""
import subprocess, sys, numpy as np
def sauberes_ende(f):
    raw = subprocess.run(['ffmpeg','-v','error','-i',f,'-f','s16le','-ac','1','-ar','44100','-'],capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(float) / 32768; w = 441
    env = [np.abs(a[i:i+w]).max() for i in range(0, len(a) - w, w)]
    n = len(env); last = max(i for i in range(n) if env[i] > .03)
    # vom Ende rückwärts: Knack-Blöcke überspringen, die hinter einer Stille-Lücke liegen und kurz sind
    end = last
    for _ in range(3):
        j = end
        while j > 0 and env[j] > .03: j -= 1           # Anfang des letzten lauten Blocks
        block = end - j
        k = j
        while k > 0 and env[k] <= .03: k -= 1          # Lücke davor
        gap = j - k
        if gap >= 2 and block <= 25 and n - j < 120:   # kurzer Block nach Lücke am Schluss = Störgeräusch
            end = k
        else: break
    return (end + 1) * w / 44100
if __name__ == '__main__':
    for f in sys.argv[1:]: print(f, round(sauberes_ende(f), 3))
