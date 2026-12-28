import io, json, os, sys, uuid, base64, re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'.packages'))
import cv2 as cv
import numpy as np
from catalog import TYPES, classify, plan
from focus import smart_masks,inspect_alpha
from PIL import Image, ImageOps, ImageCms, ImageFilter, ImageDraw, ImageFont, ImageColor
cv.setNumThreads(2)
DATA=ROOT/os.getenv("LAMP_DATA","data")
FILES=DATA/'files'
FILES.mkdir(parents=True,exist_ok=True)
PRESETS=json.loads((ROOT/'presets.json').read_text('utf8'))
Image.MAX_IMAGE_PIXELS=32000000
R=Image.Resampling.LANCZOS

def uid():
    return uuid.uuid4().hex

def path(f):
    if not re.fullmatch(r'[0-9a-f]{32}\.(png|jpg|webp|mp4|zip|wav|mp3|m4a|xlsx|csv)',str(f)):
        raise ValueError('文件标识无效')
    return FILES/f

def write(data,ext):
    f=uid()+'.'+ext
    path(f).write_bytes(data)
    return f

def save(im):
    f=uid()+'.png'
    im.save(path(f),compress_level=2)
    return f

def read(f,mode='RGBA'):
    with Image.open(path(f)) as im:
        return im.convert(mode)

def flatten(im,color='white'):
    out=Image.new('RGB',im.size,color)
    out.paste(im,mask=im.getchannel('A') if 'A' in im.getbands() else None)
    return out

def mask(data,sz):
    if not data:
        return Image.new('L',sz)
    if data.startswith('data:image/png;base64,'):
        im=Image.open(io.BytesIO(base64.b64decode(data.split(',')[1])))
        if im.size!=sz: raise ValueError('画笔与原图分辨率不一致，请重新打开')
        return im.getchannel('A') if 'A' in im.getbands() else im.convert('L')
    im=read(data,'L')
    if im.size!=sz: raise ValueError('蒙版尺寸不匹配')
    return im

def ingest(raw):
    with Image.open(io.BytesIO(raw)) as src:
        ext={'JPEG':'jpg','PNG':'png','WEBP':'webp'}.get(src.format)
        if not ext or min(src.size)<16 or src.width*src.height>32000000:
            raise ValueError('请使用 16 像素以上、3200 万像素内的 JPG / PNG / WebP')
        img=ImageOps.exif_transpose(src)
        im=img.convert('RGBA')
        warns=[]
        if img.info.get('icc_profile'):
            try:
                rgb=ImageCms.profileToProfile(img if img.mode=='CMYK' else im.convert('RGB'),io.BytesIO(img.info['icc_profile']),ImageCms.createProfile('sRGB'),outputMode='RGB')
                rgb.putalpha(im.getchannel('A'))
                im=rgb
            except Exception: warns.append('色彩配置无法转换，请核对颜色')
    if not im.getbbox(): raise ValueError("全透明图片，请换图")
    thumb=im.copy()
    thumb.thumbnail((800,800))
    g=np.array(flatten(thumb).convert('L'))
    alpha=im.getchannel('A').getextrema()[0]<255
    border=np.concatenate((g[0],g[-1],g[:,0],g[:,-1]))
    if min(im.size)<720: warns.append('短边不足 720 像素，建议补高清原片')
    if cv.Laplacian(g,cv.CV_32F).var()<22: warns.append('细节可能模糊，请检查吊线和灯臂')
    if np.mean(g>251)>.12 and np.median(border)<235: warns.append('局部可能过曝，请检查发光区')
    if not alpha and border.std()>24: warns.append('背景复杂，请框选目标并检查遮挡、重叠与出框')
    if g.std()<27: warns.append('前景与背景相近，请检查玻璃和镂空')
    return dict(raw=write(raw,ext),file=save(im),thumb=save(thumb),w=im.width,h=im.height,
                kind='透明 PNG / WebP' if alpha else '白底图' if np.median(border)>235 else '工厂实拍',warnings=warns)

def predict(a):
    weights=ROOT/'models/u2netp.onnx'
    net=cv.dnn.readNetFromONNX(np.fromfile(weights,np.uint8))
    x=cv.resize(a,(320,320),interpolation=cv.INTER_AREA).astype('float32')
    x=(x/max(1,float(x.max()))-[.485,.456,.406])/[.229,.224,.225]
    net.setInput(np.float32(x.transpose(2,0,1)[None]))
    prob=net.forward('1959')[0,0]
    return cv.resize(prob,(a.shape[1],a.shape[0]),interpolation=cv.INTER_LINEAR)

def segment(im,box=None,point=None,tol=18,engine='自动'):
    w,h=im.size
    if im.getchannel('A').getextrema()[0]<255:
        original=im.getchannel('A')
        if box:
            x,y,b,c=map(int,box)
            if b<2 or c<2: raise ValueError('请框住完整灯体')
            selected=Image.new('L',im.size)
            selected.paste(original.crop((x,y,x+b,y+c)),(x,y))
            return selected
        if point:
            data=np.array(original)
            _,labels=cv.connectedComponents((data>0).astype('uint8'))
            label=labels[min(h-1,max(0,int(point[1]))),min(w-1,max(0,int(point[0])))]
            if not label: raise ValueError('请点选灯体')
            data[labels!=label]=0
            return Image.fromarray(data)
        return original
    s=min(1,1320/max(w,h))
    a=np.asarray(im.resize((round(w*s),round(h*s)),R).convert('RGB'))
    H,W=a.shape[:2]
    bg=np.vstack([a[0],a[-1],a[:,0],a[:,-1]]).astype('float32')
    delta=np.max(np.abs(a-np.median(bg,0)),axis=2)
    spread=np.max(np.abs(bg-np.median(bg,0)),axis=1)
    simple=bool(np.percentile(spread,90)<12)
    if simple:
        # Repeated narrow stripes and studio backdrops can have a second edge colour.
        for v in np.unique(bg.astype('uint8').reshape(-1,3),axis=0,return_counts=True)[0][:32]:
            if np.max(np.abs(v-np.median(bg,0)))>10 and (np.max(np.abs(bg-v),axis=1)<3).mean()>.035:
                delta=np.minimum(delta,np.max(np.abs(a.astype('float32')-v),axis=2))
    if box or (not simple and engine!='底色') or engine in ['U²-Net','GrabCut']:
        x,y,b,c=[int(v*s) for v in box] if box else [1,1,W-2,H-2]
        x=max(1,x); y=max(1,y)
        rect=(x,y,min(W-x-1,b),min(H-y-1,c))
        if min(rect[2:])<3: raise ValueError('请框住完整灯体')
        m=np.zeros((H,W),np.uint8)
        if not box and engine!='GrabCut' and (ROOT/'models/u2netp.onnx').exists():
            prob=predict(a)
            m[:]=cv.GC_PR_BGD
            m[prob>.38]=cv.GC_PR_FGD
            m[prob<.006]=cv.GC_BGD
            m[prob>.94]=cv.GC_FGD
            if np.unique(m%2).size!=2:raise ValueError('模型无法区分主体，请框选')
            cv.grabCut(a,m,None,None,None,3,cv.GC_INIT_WITH_MASK)
            alpha=(np.clip((m%2)*.88+prob*.12,0,1)*255).astype('uint8')
            alpha[(m%2==0)&(prob<.25)]=0
        else:
            cv.grabCut(a,m,rect,None,None,4,cv.GC_INIT_WITH_RECT)
            alpha=(m%2)*255
        if not np.any(alpha): raise ValueError('未找到清晰主体，请重新框选或手绘保留区')
    else:
        alpha=np.clip((delta-float(tol)*.45)*255/max(3,float(tol)),0,255).astype('uint8')
    if point:
        _,labels=cv.connectedComponents((alpha>20).astype('uint8'))
        label=labels[min(H-1,int(point[1]*s)),min(W-1,int(point[0]*s))]
        if not label: raise ValueError('点在背景上，请点灯体或框选')
        alpha[labels!=label]=0
    full=Image.fromarray(alpha).resize((w,h),Image.Resampling.BICUBIC)
    return full.filter(ImageFilter.GaussianBlur(.45))

def candidates(im,source,category,params):
    engine=params.get('engine','自动')
    box=params.get('box')
    points=params.get('points',[])
    tol=params.get('tol',18)
    if im.getchannel('A').getextrema()[0]<255 and not (box or points):
        return [('原始透明通道',im.getchannel('A'))],0
    if engine not in ('自动','精细识别') and not points and not box:
        return [(engine,segment(im,tol=tol,engine=engine))],0
    try:seed=segment(im,tol=tol)
    except (ValueError,cv.error):
        seed=Image.new('L',im.size,255)
    if source['kind']=='白底图' and engine=='自动' and not (points or box):
        return [('原色去底',seed)],0
    thin=TYPES.get(category,TYPES['通用'])['thin'] or category=='通用'
    versions,bad=smart_masks(im,source['file'],seed,points,box,thin)
    if not (points or box):versions.append(('原始分割',seed))
    if im.getchannel('A').getextrema()[0]<255:
        versions=[(k,Image.fromarray(np.minimum(np.asarray(a),np.asarray(seed)))) for k,a in versions]
    return versions,bad

def master(im,alpha,glow=None,clean=False):
    box=alpha.getbbox()
    if not box: raise ValueError('未保留任何像素，请补画或重新框选')
    if clean:
        a=np.array(im.convert("RGB"),dtype=np.float32)
        k=np.maximum(.25,np.asarray(alpha,dtype=np.float32)[:,:,None]/255)
        im=Image.fromarray(np.clip((a-255*(1-k))/k,0,255).astype('uint8'))
    im.putalpha(alpha)
    edge=Image.fromarray(cv.morphologyEx(np.array(alpha),cv.MORPH_GRADIENT,np.ones((3,3),np.uint8)))
    if not glow or not glow.getbbox():
        glow=Image.fromarray(cv.bitwise_and(np.uint8(np.asarray(im.convert('L'))>208)*255,np.array(alpha)))
    sides=[s for s,v in zip('左上右下',[box[0],box[1],im.width-box[2],im.height-box[3]]) if v<=1]
    n,_,stats,_=cv.connectedComponentsWithStats((np.asarray(alpha)>100).astype('uint8'))
    warns=['检查'+''.join(sides)+'侧是否有出框结构'] if sides else []
    if sum(stats[1:,4]>im.width*im.height*.012)>1: warns.append('存在多个独立区域，请核对是否同款、是否断线')
    return dict(file=save(im),mask=save(alpha),edge=save(edge),glow=save(glow),white=save(flatten(im)),box=box,warnings=warns)

def room(i):
    n=PRESETS[int(i)]['tile']
    sheet=Image.open(ROOT/('web/wedding.png' if n>=8 else 'web/rooms2.png' if n>=4 else 'web/rooms.png'))
    w=sheet.width//2
    split=705 if 4<=n<8 else sheet.height//2
    x=n%2*w
    y,bot=(0,split) if n%4<2 else (split,sheet.height)
    return sheet.crop((x+2,y+2,x+w-2,bot-2)).convert('RGB')

def dimensions(ratio,width):
    if ratio not in ['1:1','3:4','4:5','9:16','16:9']: raise ValueError('画幅不支持')
    a,b=map(int,ratio.split(':'))
    return width,round(width*b/a)

def analyze_space(im,anchor):
    """Suggest a surface using measured horizontal edges. Never infer real-world scale."""
    im=im.convert('RGB')
    im.thumbnail((900,900))
    gray=np.asarray(im.convert('L'))
    h,w=gray.shape
    left,right=gray[:,:w//3].mean(),gray[:,2*w//3:].mean()
    direction='左侧' if left-right>9 else '右侧' if right-left>9 else '均匀'
    edges=cv.Canny(cv.GaussianBlur(gray,(5,5),0),35,100)
    lines=cv.HoughLinesP(edges,1,np.pi/180,max(18,w//12),minLineLength=w*.18,maxLineGap=w*.055)
    ranges={'顶装':(.075,.42,.2),'壁装':(.2,.64,.42),'台面':(.48,.87,.7),'落地':(.56,.93,.75)}
    ymin,ymax,ref=ranges[anchor]
    ranked=[]
    for x,y,u,v in ([] if lines is None else lines[:,0,:]):
        mid=(y+v)/(2*h)
        if not ymin<=mid<=ymax or abs(v-y)>abs(x-u)*.105:continue
        ranked.append((abs(x-u)/w-abs(mid-ref)*.9,round(mid*100)))
    line=int(max(ranked)[1]) if ranked and anchor!='壁装' else None
    y={'顶装':8,'壁装':42,'台面':70,'落地':85}[anchor]
    if line:y={'顶装':max(2,round(line*.45)),'台面':min(91,line+3),'落地':min(92,line+9)}[anchor]
    return dict(direction=direction,brightness=int(gray.mean()),line=line,y=y)

def select_old(im,key,box,pad):
    from focus import infer
    if not box:raise ValueError('请框住待换主体，包含吊线和底盘')
    masks,scores=infer(im,key,[],box)
    x,y,w,h=map(int,box)
    draw=Image.new('L',im.size)
    x0,y0,x1,y1=max(0,x),max(0,y),min(im.width,x+w),min(im.height,y+h)
    if x1<=x0 or y1<=y0:raise ValueError('请在图片内框选原灯')
    best=int(np.argmax(scores+np.float32([.075,0,0])))
    binary=cv.resize(masks[best],im.size)[y0:y1,x0:x1]>0
    if not binary.any():raise ValueError('没找到旧灯，请收紧选框或用清除笔刷')
    draw.paste(Image.fromarray(binary.astype('uint8')*255),(x0,y0))
    radius=max(1,min(48,int(pad)))
    a=cv.dilate(np.asarray(draw),cv.getStructuringElement(cv.MORPH_ELLIPSE,(radius*2+1,)*2))
    out=Image.new('RGBA',im.size,'white')
    out.putalpha(Image.fromarray(a))
    return save(out)

def scene(m,p,swap=False):
    i=int(p.get('preset',0))
    base=read(p['room'],'RGB') if p.get('room') else room(i)
    if not swap and p.get('ratio')!='原幅':
        base=ImageOps.fit(base,dimensions(p.get('ratio','4:5'),1080),R,centering=(.5,0))
    W,H=base.size
    if W*H>14000000: raise ValueError('空间图超过 1400 万像素，请缩小后重试')
    orig=np.array(base)
    erase=np.array(mask(p.get('erase'),base.size))
    protect=np.array(mask(p.get('protect'),base.size))>0
    erase[protect]=0
    clean=orig.copy()
    if erase.any():
        if np.mean(erase>0)>.55: raise ValueError('清除区域过大，请缩小选区')
        fixed=np.asarray(read(p['patch'],'RGB')) if p.get('patch') else cv.inpaint(orig,erase,4,cv.INPAINT_TELEA)
        if fixed.shape!=orig.shape:raise ValueError('修补图与原空间尺寸不匹配')
        fade=cv.GaussianBlur(erase,(5,5),1)
        weight=np.minimum(erase,fade).astype('float32')[:,:,None]/255
        clean=np.uint8(np.round(orig*(1-weight)+fixed*weight))
    bg=Image.fromarray(clean)
    if not swap:
        tone={'日景':1,'黄昏':.78,'夜景':.46}.get(p.get('day'),1)
        bg=Image.fromarray(np.uint8(clean*tone))
        if p.get('tint'):
            tint=Image.new('RGB',base.size,ImageColor.getrgb(p['tint']))
            bg.paste(Image.blend(bg,tint,.24),mask=mask(p.get('area'),base.size) if p.get('area') else None)
    lamp=read(m['file']).crop(m['box'])
    glow=read(m['glow'],'L').crop(m['box'])
    scale=min(W*float(p.get('size',40))/100/lamp.width,H*(.84 if p.get('anchor')=='落地' else .68 if p.get('anchor')=='台面' else .88)/lamp.height)
    w,h=max(1,round(lamp.width*scale)),max(1,round(lamp.height*scale))
    lamp=lamp.resize((w,h),R)
    anchor=p.get('anchor','顶装')
    ax,ay=p.get('ax',50),p.get('ay',{'顶装':0,'壁装':50,'落地':100,'台面':100}[anchor])
    cx,cy=round(W*float(p['x'])/100),round(H*float(p['y'])/100)
    x,y=round(cx-w*float(ax)/100),round(cy-h*float(ay)/100)
    if x<0 or y<0 or x+w>W or y+h>H:
        raise ValueError('灯体将出框，请调整锚点或缩小比例')
    a=lamp.getchannel('A')
    body=Image.new('L',base.size)
    body.paste(a,(x,y))
    shadow=Image.new('L',base.size)
    strength=max(0,min(100,float(p.get('shadow',46))))/100
    off=int(float(p.get('direction',18))*w/1000)
    if anchor=='壁装':
        shadow.paste(a.point(lambda v:v*strength*.64),(x+off,y+max(2,w//50)))
        shadow=shadow.filter(ImageFilter.GaussianBlur(max(2,w*.028)))
    else:
        lower=anchor in ('台面','落地')
        footprint=a.crop((0,round(h*.91),w,h)).getbbox() if lower else None
        r=max(3,(footprint[2]-footprint[0])//2 if footprint else w//11)
        if lower:
            ground=ImageDraw.Draw(shadow)
            ground.ellipse((cx-r+off,cy-max(2,r//8),cx+r+off,cy+max(2,r//8)),fill=int(210*strength))
        else:
            ImageDraw.Draw(shadow).ellipse((cx-r,cy-r//6,cx+r,cy+r//6),fill=int(200*strength))
        shadow=shadow.filter(ImageFilter.GaussianBlur(max(1,r/(11 if lower else 6))))
    bg.paste((25,20,14),(0,0,W,H),shadow)
    amount=float(p.get('light',30))/100
    lit=Image.new('L',base.size)
    if amount:
        lit.paste(glow.resize((w,h),R),(x,y),a)
        halo=lit.filter(ImageFilter.GaussianBlur(max(2,w*.06)))
        pool=Image.new('L',base.size)
        yc=round(y+h*.8)
        ImageDraw.Draw(pool).ellipse((x,yc-h*.3,x+w,yc+h*.55),fill=82)
        pool=pool.filter(ImageFilter.GaussianBlur(max(3,w*.19)))
        lit=Image.fromarray(cv.addWeighted(np.array(halo),.6,np.array(pool),.85,0)).point(lambda v:v*amount)
        bg.paste((255,225,173) if p.get('warm',True) else (221,239,255),(0,0,W,H),lit)
        lamp.paste((255,244,216,255),(0,0,w,h),glow.resize((w,h)).point(lambda v:v*.27*amount))
    instances=[[x,y,w,h]]
    if p.get('pairs') and not swap and anchor=='落地':
        # Reuse the same unmirrored product on both sides. Scale linearly toward a vanishing point.
        count=max(1,min(5,int(p['pairs'])))
        horizon=H*float(p.get('horizon',57))/100
        if cy<=horizon or abs(cx-W*.5)<w*.53:raise ValueError('请将第一支路引放在通道一侧，且落点低于消失点')
        placements=[]
        for j in reversed(range(count)):
            t=1/(1+j*.57)
            rw,rh=max(1,round(w*t)),max(1,round(h*t))
            by=round(horizon+(cy-horizon)*t)
            for sign in (-1,1):
                bx=round(W*.5+sign*abs(cx-W*.5)*t)
                left=bx-round(rw*float(ax)/100)
                top=by-round(rh*float(ay)/100)
                if min(left,top)<0 or left+rw>W or top+rh>H:raise ValueError('路引超出画面，请缩小或向内移动')
                placements.append([left,top,rw,rh])
                obj=lamp.resize((rw,rh),R)
                foot=Image.new('L',(rw,max(6,rw//4)))
                ImageDraw.Draw(foot).ellipse((rw*.12,foot.height*.28,rw*.88,foot.height*.72),fill=int(192*strength))
                bg.paste((23,19,14),(left,by-foot.height//2,left+rw,by-foot.height//2+foot.height),foot.filter(ImageFilter.GaussianBlur(max(1,rw*.026))))
                bg.paste(obj,(left,top),obj)
        instances=placements
    else:
        bg.paste(lamp,(x,y),a)
    out=np.array(bg)
    zone=(erase>0)|(np.asarray(body)>0)|(np.asarray(shadow)>0)
    if not swap or p.get('wide'):
        zone|=np.asarray(lit)>0
    if not swap: zone[:]=True
    zone[protect]=False
    if not np.any((np.asarray(body)>0)&zone): raise ValueError('灯具被完全遮挡')
    out[~zone]=orig[~zone]
    diff=np.max(cv.absdiff(out,orig),axis=2)
    count=int(np.count_nonzero(diff[~zone]))
    if count: raise ValueError("保护区变化，禁止出稿")
    out_file=save(Image.fromarray(out))
    if swap:
        check=np.asarray(read(out_file,'RGB'))
        count=int(np.count_nonzero(cv.absdiff(check,orig)[~zone]))
        if count:raise ValueError('落盘保护区校验失败')
    info=dict(file=out_file,bounds=[x,y,w,h],sourceSize=base.size,protectedDiff=count,instances=instances)
    if swap:
        info.update(clean=save(Image.fromarray(clean)),heat=save(Image.fromarray(cv.applyColorMap(diff,cv.COLORMAP_INFERNO)[:,:,::-1])),zone=save(Image.fromarray(np.uint8(zone)*255)),lightMap=save(lit))
    return info
