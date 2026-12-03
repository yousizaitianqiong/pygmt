import json, sys
from pathlib import Path
import numpy as np
from PIL import Image
roots=[Path(a) for a in sys.argv[1:]]
def read(root, name):
    with Image.open(root/name/'colorbar.png') as img:
        return np.asarray(img.convert('RGB')).copy()
def measure(a,b):
    if a.shape!=b.shape:
        return {'sizes':[list(a.shape[1::-1]),list(b.shape[1::-1])]}
    delta=np.any(a!=b,axis=2); coords=np.argwhere(delta)
    return {'size':list(a.shape[1::-1]),'different_pixels':int(delta.sum()),'bbox':([int(coords[:,1].min()),int(coords[:,0].min()),int(coords[:,1].max()+1),int(coords[:,0].max()+1)] if len(coords) else None)}
result={}
for producer in ('makecpt','grd2cpt'):
    r=read(roots[0],producer+'-reference'); natural=[read(p,producer+'-natural') for p in roots]; changed=read(roots[0],producer+'-changed');
    result[producer]={'main':measure(natural[0],r),'candidate':measure(natural[1],r),'reference_cross_tree':measure(read(roots[1],producer+'-reference'),r),'sensitivity':measure(changed,r)}
print(json.dumps(result))