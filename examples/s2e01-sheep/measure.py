"""Local baseline and pre-label proposals. AUTH labels used for comparison only."""
from pathlib import Path
import json,os
os.environ['YOLO_OFFLINE']='true'
import cv2,numpy as np
from ultralytics import YOLO
root=Path(__file__).resolve().parent
data=root/'training/visos_snapshot'
gt=json.loads((root/'video3_annotations_hbb.json').read_text())['annotations']
def refs(i):
    return [[x,y,x+w,y+h,1,a['category_id']] for a in gt if a['image_id']==i+1 for x,y,w,h in [a['bbox']]]
def iou(a,b):
    l,t,r,d=a[:4];x,y,u,v=b[:4]
    inter=max(0,min(r,u)-max(l,x))*max(0,min(d,v)-max(t,y))
    return inter/((r-l)*(d-t)+(u-x)*(v-y)-inter+1.e-6)
def assess(pred,g):
    unused={i for i,b in enumerate(g) if b[5]==1}
    hit=[]
    for j,p in enumerate(pred):
        i=max(unused,key=lambda i:iou(p,g[i]),default=None)
        if i is not None and iou(p,g[i])>=.5:
            unused.remove(i);hit.append((j,i))
    return {'matches':hit,'missed':sorted(unused),'extra':[i for i in range(len(pred)) if i not in {j for j,k in hit}]}
def run(im,size):
    return model(im,imgsz=size,conf=.25,verbose=False,device='cpu')[0].boxes.data.tolist()
def merge(im):
    h,w=im.shape[:2]
    allp=[]
    for k in range(4):
        for x,y,r,b,s,c in run(np.ascontiguousarray(np.rot90(im,k)),1536):
            if c!=18: continue
            box=[[x,y,r,b],[w-b,x,w-y,r],[w-r,h-b,w-x,h-y],[y,h-r,b,h-x]][k]
            allp.append(box+[s,c])
    keep=[]
    for p in sorted(allp,key=lambda p:-p[4]):
        if not any(iou(p,z)>.42 for z in keep): keep.append(p)
    return keep
if __name__=='__main__':
    model=YOLO(root/'yolo26s.pt')
    assert model.names[18]=='sheep'
    cap=cv2.VideoCapture(str(root/'research_b/video3.mp4'))
    _,im=cap.read()
    a=run(im,640);b=run(im,1280)
    print('raw:',[(model.names[int(p[5])],round(p[4],2),round(max(iou(p,g) for g in refs(0)),2)) for p in a],flush=True)
    print('1280',len([p for p in b if p[5]==18]),flush=True)
    res={'640':a,'1280':b,'reference':refs(0),'frames':{}}
    for f in sorted((data/'images').glob('*.jpg')):
        idx=int(f.stem.split('_')[-1])
        g=refs(idx);p=merge(cv2.imread(str(f)));test=assess(p,g)
        print(idx,len(p),len(test['matches']),len(test['missed']),len(test['extra']),flush=True)
        res['frames'][f.stem]=dict(proposals=p,reference=g,**test)
        (root/'results.json').write_text(json.dumps(res,indent=1))

if __name__ == '__main__':
    import shutil
    dest = root / 'training/prelabels'
    if dest.exists():
        raise FileExistsError('Protecting existing prelabels: ' + str(dest))
    shutil.copytree(data / 'images', dest / 'images')
    (dest / 'labels').mkdir()
    shutil.copy2(data / 'data.yaml', dest)
    for stem, record in res['frames'].items():
        rows = []
        for x1, y1, x2, y2, confidence, category in record['proposals']:
            coords = ((x1+x2)/7680, (y1+y2)/4320, (x2-x1)/3840, (y2-y1)/2160)
            rows.append('0 ' + ' '.join(f'{v:.8f}' for v in coords))
        (dest / 'labels' / (stem + '.txt')).write_text('\n'.join(rows) + '\n')
