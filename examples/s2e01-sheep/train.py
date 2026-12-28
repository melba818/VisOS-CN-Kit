"""Local training only. Six VisOS frames from video3. video2 never used by trainer."""
import os
os.environ.update(YOLO_OFFLINE="true",OMP_NUM_THREADS="3",MKL_NUM_THREADS="3",OPENBLAS_NUM_THREADS="1")
import torch, cv2, shutil, numpy as np
from pathlib import Path
from ultralytics import YOLO
root=Path(__file__).resolve().parent
snap=root/'training/visos_snapshot'
def prepare():
    if (root/'training/sheep26').exists():
        raise FileExistsError('Back up and rename training/sheep26 before retraining')
    dest=root/'training/six'
    for sub in ('images','labels'): (dest/sub).mkdir(exist_ok=True,parents=True)
    pics=sorted((snap/'images').glob('*.jpg'))
    assert len(pics)==6
    for p in pics:
        txt=snap/'labels'/(p.stem+'.txt')
        a=np.loadtxt(txt);assert a.shape==(19,9) and not a[:,0].any() and a.min()>=0 and a.max()<=1
        im=cv2.imread(str(p))
        cv2.imwrite(str(dest/'images'/p.name),cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA),[1,96])
        shutil.copy2(txt,dest/'labels')
    # the internal sanity split is NOT a holdout. Only evaluate.py uses video2.
    yaml=dest/'sheep.yaml'
    yaml.write_text(f"path: '{dest.as_posix()}'\ntrain: images\nval: images\nnames: [sheep]\n")
    return yaml
if __name__=='__main__':
    torch.set_num_threads(3)
    model=YOLO(root/'yolo26n-obb.pt')
    assert model.task=='obb'
    model.train(data=str(prepare()),device='cpu',epochs=80,workers=0,batch=3,imgsz=512,cache='ram',
        project=str(root/'training'),name='sheep26',seed=42,optimizer='AdamW',lr0=.002,lrf=.08,
        weight_decay=.0005,cos_lr=True,nbs=3,warmup_epochs=3,amp=False,plots=False,save_period=20,
        freeze=10,scale=.4,translate=.15,degrees=75,flipud=.5,fliplr=.5,mosaic=.35,close_mosaic=18,
        hsv_h=.015,hsv_s=.4,hsv_v=.35,val=False,patience=0)
