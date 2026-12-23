import json,re,subprocess,sys
def segs_of(f):
    out=subprocess.run(['ffmpeg','-hide_banner','-i',f,'-af','silencedetect=noise=-38dB:d=0.22','-f','null','-'],capture_output=True,text=True).stderr
    st=[float(x) for x in re.findall(r'silence_start: ([\d.]+)',out)];en=[float(x) for x in re.findall(r'silence_end: ([\d.]+)',out)]
    D=float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',f],capture_output=True,text=True).stdout)
    segs=[];t=0
    for a,b in zip(st,en):
        if a-t>0.05: segs.append((t,a))
        t=b
    if D-t>0.1: segs.append((t,D))
    return segs
def syl(t):
    for a,b in [('1968','neunzehnhundertachtundsechzig'),('1964','neunzehnhundertvierundsechzig'),('1948','neunzehnhundertachtundvierzig'),('1949','neunzehnhundertneunundvierzig'),('21-Jährige','einundzwanzig jährige'),('2,24','zwei komma zwei vier'),('16','sechzehn'),('60er','sechziger'),('200.000','zweihunderttausend'),('1,5','eins komma fünf'),('24.','vierundzwanzigster'),('12.','zwölfter'),('US','u es'),('D.','de')]:
        t=t.replace(a,b)
    t=re.sub(r'\d',' neun zehn ',t)  # übrige Zahlen grob: ~2 Silben pro Ziffer
    return max(1,len(re.findall(r'[aeiouäöüy]+',t.lower())))
def align(f,lines):
    S=segs_of(f);L=[syl(l) for l in lines];rate=sum(L)/sum(b-a for a,b in S)
    n,m=len(L),len(S);INF=1e18;dp=[[INF]*(m+1) for _ in range(n+1)];bk={};dp[0][0]=0
    for i in range(n+1):
        for j in range(m+1):
            if dp[i][j]>=INF: continue
            for a in range(1,4):
                for b in range(1,6):
                    if (a>1 and b>1) or i+a>n or j+b>m: continue
                    dur=S[j+b-1][1]-S[j][0];exp=sum(L[i:i+a])/rate
                    c=dp[i][j]+(dur-exp)**2/max(exp,.5)
                    if c<dp[i+a][j+b]: dp[i+a][j+b]=c;bk[(i+a,j+b)]=(i,j,a,b)
    i,j=n,m;starts=[None]*n
    while (i,j)!=(0,0):
        pi,pj,a,b=bk[(i,j)];t0=S[pj][0];dur=S[pj+b-1][1]-t0;tot=sum(L[pi:pi+a]);acc=0
        for k in range(a): starts[pi+k]=t0+dur*acc/tot;acc+=L[pi+k]
        i,j=pi,pj
    return S,starts
if __name__=='__main__':
    f,js=sys.argv[1],sys.argv[2];v=json.load(open(js));lines=[l.replace('*','') for s in v['scenes'] for l in s['lines']]
    S,st=align(f,lines)
    for l,t in zip(lines,st): print(round(t,2),l[:60])
