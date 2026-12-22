import json,subprocess,sys
from align import align
f,vid=sys.argv[1],sys.argv[2];js=f'/home/claude/dopamind/video/kit/videos/{vid}.json';v=json.load(open(js))
lines=[l.replace('*','') for s in v['scenes'] for l in s['lines']];S,st=align(f,lines)
idx=0;A=[]
for si,sc in enumerate(v['scenes']):
    n=len(sc['lines']);ls=st[idx:idx+n];idx+=n
    a=max(0,ls[0]-.05);nxt=st[idx] if idx<len(st) else S[-1][1]+1
    b=max(e for s,e in S if e<=nxt+1e-6)+.12
    out=f'audio/{vid}-v{si}.mp3'
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',f,'-ss',str(a),'-to',str(b),'-af','afade=t=in:d=0.03,loudnorm=I=-16:TP=-1.5','-ac','1','-ar','44100','-b:a','128k','/home/claude/dopamind/video/kit/'+out],check=True)
    A.append({'src':out,'at':[round(max(0,x-a-.06),2) for x in ls],'t1':round(b-a,2)})
v['audio']=A;v['voiceName']='Gemini TTS · Bodi';json.dump(v,open(js,'w'),ensure_ascii=False,indent=1);print(vid,A)
