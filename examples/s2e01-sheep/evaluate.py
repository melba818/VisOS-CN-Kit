"""A held-out clip, four fixed frames. Count raw detections and matched sheep separately."""
from pathlib import Path
import numpy as np,cv2,json,os,sys,torch
os.environ['YOLO_OFFLINE']='true'
torch.set_num_threads(3)
from ultralytics import YOLO
root=Path(__file__).resolve().parent
gt=json.load(open('video2_annotations_hbb.json'))['annotations']
def iou(a,b):
    x,y,r,t=a[:4];l,u,c,d=b[:4]
    q=max(0,min(c,r)-max(l,x))*max(0,min(t,d)-max(u,y))
    return q/((r-x)*(t-y)+(c-l)*(d-u)-q+1e-9)
def score(pred,ref):
    matched=[];unused=set(range(len(ref)));extra=[]
    for j,p in enumerate(pred):
        i=max(unused,key=lambda i:iou(p,ref[i]),default=None)
        if i is not None and iou(p,ref[i])>=.5:
            unused.remove(i);matched.append([j,i])
        else:extra.append(j)
    return dict(pred=pred,matched=matched,missed=sorted(unused),extra=extra)
def run(model,im,tiles=False):
    candidates=[]
    for x,y,w,h in ([(i,j,1920,1440) for i in [0,960,1920] for j in [0,720]] if tiles else [(0,0,3840,2160)]):
        r=model(im[y:y+h,x:x+w],device='cpu',imgsz=640,conf=.25,verbose=False)[0]
        obb=r.obb
        if obb is None:
            for a,b,c,d,s,k in r.boxes.data.tolist():
                if model.names[int(k)]=='sheep': candidates.append([a+x,b+y,c+x,d+y,s,[]])
        else:
            for pts,s in zip(obb.xyxyxyxy.numpy(),obb.conf.tolist()):
                p=pts+[x,y]
                candidates.append([*p.min(0).tolist(),*p.max(0).tolist(),s,p.tolist()])
    out=[]
    for p in sorted(candidates,key=lambda p:-p[4]):
        if not tiles or not any(iou(p,a)>.42 for a in out):out.append(p)
    return out
def evaluate(name,path):
    m=YOLO(path)
    v=cv2.VideoCapture('research_b/video2.mp4')
    out={}
    for i in range(90):
        assert v.grab()
        if i not in (0,30,60,89):continue
        _,im=v.retrieve()
        ref=[[x,y,x+w,y+h] for a in gt if a['image_id']==i+1 and a['category_id']==1 for x,y,w,h in [a['bbox']]]
        assert len(ref)==19
        a=out[i]=dict(ref=ref)
        for method in ('full','tiles'):
            b=a[method]=score(run(m,im,method=='tiles'),ref)
            if method=='tiles':
                a['tiles60']=score([p for p in b['pred'] if p[4]>=.60],ref)
            print(name,i,method,*(len(b[k]) for k in ['pred','matched','missed','extra']),flush=True)
    Path('training/'+name+'.json').write_text(json.dumps(out))
if __name__=='__main__':
    if 'base' in sys.argv: evaluate('base','yolo26s.pt')
    if 'obb' in sys.argv: evaluate('obb','training/sheep26/weights/last.pt')
