"""Local point and box prompting for transparent product masters."""
import threading
from functools import lru_cache
from pathlib import Path
import cv2 as cv
import numpy as np
import onnxruntime as ort
from PIL import Image
ROOT=Path(__file__).resolve().parent
_gate=threading.Lock()
_cache:dict={}

@lru_cache(2)
def model(part):
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=6
    opt.inter_op_num_threads=1
    opt.log_severity_level=3
    return ort.InferenceSession(str(ROOT/'models'/f'sam21-{part}.onnx'),sess_options=opt,providers=['CPUExecutionProvider'])

def encode(im,key):
    if key and key in _cache:return _cache[key]
    enc=model('encoder')
    x=np.asarray(im.convert('RGB').resize((1024,1024),Image.Resampling.BILINEAR),np.float32)/255
    x=(x-np.float32([.485,.456,.406]))/np.float32([.229,.224,.225])
    out=enc.run(None,{'image':x.transpose(2,0,1)[None].copy()})
    features={n.name:t for n,t in zip(enc.get_outputs(),out)}
    if key:
        _cache.clear()
        _cache[key]=features
    return features

def infer(im,key,points,box=None):
    pts=[]
    w,h=im.size
    if box:
        x,y,r,b=box
        if r<4 or b<4:raise ValueError('请框住完整的灯具')
        pts.extend([(x,y,2),(x+r,y+b,3)])
    for x,y,label in points:
        if label not in (0,1) or not 0<=x<w or not 0<=y<h:raise ValueError('请在图片内点选')
        pts.append((x,y,label))
    if not pts or len(pts)>50:raise ValueError('请保留 1–48 个识别点')
    if not box: pts.append((0,0,-1))
    data=np.asarray(pts,dtype=np.float32)
    with _gate:
        features=encode(im,key)
        masks,scores=model('decoder').run(None,dict(features,point_coords=(data[:,:2]*np.float32([1024/w,1024/h]))[None],
            point_labels=data[None,:,2],mask_input=np.zeros((1,1,256,256),np.float32),has_mask_input=np.zeros(1,np.float32)))
    return masks[0],scores[0]

def guided(im,logits,thin):
    """Refine a coarse probability field against luminance in overlapping strips."""
    width,height=im.size
    f=np.clip(logits.astype(np.float32),-12,12)
    radius=max(2,min(11,round(max(width,height)/320)))
    gray=np.asarray(im.convert('L'))
    result=np.empty((height,width),np.uint8)
    grid_x=np.arange(width,dtype='float32')*f.shape[1]/width
    def smooth(a):return cv.boxFilter(a,-1,(2*radius+1,2*radius+1))
    for start in range(0,height,512):
        y0=max(0,start-3*radius)
        y1=min(height,start+512+3*radius)
        xx,yy=np.meshgrid(grid_x,np.arange(y0,y1,dtype='float32')*f.shape[0]/height)
        l=cv.remap(f,xx+.5*f.shape[1]/width-.5,yy+.5*f.shape[0]/height-.5,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
        p=1/(1+np.exp(-l*1.3))
        guide=gray[y0:y1].astype('float32')/255
        mu,avg=smooth(guide),smooth(p)
        slope=(smooth(guide*p)-mu*avg)/(smooth(guide*guide)-mu*mu+.0009)
        q=smooth(slope)*guide+smooth(avg-slope*mu)
        if thin:q=np.maximum(q,p*.8)
        refined=np.clip((q-.5)*2.1+.5,0,1)
        result[start:start+512]=np.uint8(255*refined[start-y0:start-y0+min(512,height-start)])
    return Image.fromarray(result)

def region(seed,trim=False):
    a=np.array(seed)
    y,x=np.nonzero(a[::3,::3]>100)
    if len(x)<8:return [0,0,seed.width,seed.height]
    lo=.001
    x0,x1=[float(np.quantile(x,q))*3 for q in (lo,1-lo)]
    y0,y1=[float(np.quantile(y,q))*3 for q in (0,.98 if trim else 1)]
    return [round(x0),round(y0),max(5,round(x1-x0)),max(5,round(y1-y0))]

def smart_masks(im,key,seed,points,box,thin):
    # Prompt with the whole proposed object. Point-only SAM may select just the bulb.
    rects=[box] if box else [region(seed),region(seed,True)]
    if not box and not points:
        x,y,w,h=region(seed,True)
        margin=round(.108*w)
        rects.extend([[x+margin,y,w-margin,h],[x,y,w-margin,h]])
    pool=[]
    for rect in rects:
        if rect is None:continue
        masks,scores=infer(im,key,points,rect)
        for i,(f,score) in enumerate(zip(masks,scores)):
            threshold=f>0
            if not threshold.any() or threshold.mean()>.98:continue
            wrong=sum(int(threshold[min(255,int(y*256/im.height)),min(255,int(x*256/im.width))])!=label for x,y,label in points)
            # A second decoder output often selects parts. Prefer a complete object.
            rank=float(score)-wrong*1.5+(.07 if i==0 else 0)
            if box:
                x,y,w,h=box
                u,v=np.ogrid[:256,:256]
                f=f.copy()
                outside=(u*im.height/256<y-im.height/256)|(u*im.height/256>y+h)|(v*im.width/256<x-im.width/256)|(v*im.width/256>x+w)
                f[outside]=-16
            pool.append((rank,f,wrong))
    if not pool:raise ValueError('未能分离主体，请框住完整产品再识别')
    pool.sort(key=lambda t:t[0],reverse=True)
    primary=pool[0][1]
    choices=[('智能主体',guided(im,primary,thin))]
    other=next((f for _,f,n in pool[1:] if n==pool[0][2] and np.mean((f>0)!=(primary>0))>.005 and (f>0).sum()>(primary>0).sum()*.55),None)
    if other is not None:choices.append(('备选轮廓',guided(im,other,thin)))
    # Retain real fine branches only inside a narrow band around the selected object.
    if not points and not box:
        a=np.array(choices[0][1])
        reach=max(3,int(max(im.size)*.012))
        band=cv.dilate(a,np.ones((reach,reach),np.uint8))
        keep=np.where(band>50,np.maximum(a,np.asarray(seed)),a)
        choices.append(('细杆补回',Image.fromarray(keep)))
    return choices,pool[0][2]

def inspect_alpha(alpha):
    small=alpha.copy()
    small.thumbnail((1024,1024))
    binary=(np.array(small)>90).astype('uint8')
    n,labels,stats,_=cv.connectedComponentsWithStats(binary)
    parts=int((stats[1:,4]>binary.size*.001).sum())
    coverage=round(float(binary.mean()*100),2)
    warnings=[]
    if parts>1:warnings.append(f'检测到 {parts} 个分离区域，请核对细杆、链条或多件产品')
    if coverage>90 or coverage<.5:warnings.append('主体面积异常，建议框选后重算')
    for side,edge in zip('上下左右',[binary[0],binary[-1],binary[:,0],binary[:,-1]]):
        if edge.any():warnings.append(side+'侧触边，检查是否缺件或有支架残留')
    return dict(coverage=coverage,parts=parts,warnings=warnings)
