from library import *
import imageio_ffmpeg as ff
import subprocess
from functools import lru_cache

@lru_cache(120)
def font(sz,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/msyh'+('bd' if bold else '')+'.ttc',max(8,int(sz)))
def textfit(im,text,rect,color,sz,bold=False,center=False):
    if not text: return
    d=ImageDraw.Draw(im)
    x,y,w,h=rect
    for size in range(int(sz),max(8,int(sz*.44))-1,-1):
        f=font(size,bold)
        lines=['']
        for c in str(text):
            if c=='\n' or d.textlength(lines[-1]+c,font=f)>w-3: lines.append('')
            if c!='\n': lines[-1]+=c
        step=int(size*1.43)
        if step*len(lines)<=h:
            for j,line in enumerate(lines):
                d.text((x+w/2 if center else x,y+j*step),line,font=f,fill=color,anchor='mt' if center else 'lt')
            return
    raise ValueError('文字溢出，请缩短：'+str(text)[:22])
def contain(bg,img,rect):
    x,y,w,h=map(int,rect)
    img=ImageOps.contain(img,(w,h),R)
    pos=(x+(w-img.width)//2,y+(h-img.height)//2)
    bg.paste(img,pos,img if img.mode=='RGBA' else None)
    return pos+img.size

def approved(p,aid=None):
    return next((a for a in reversed(p['assets']) if a['state']=='通过' and a['kind'] in ['场景','换灯'] and (not aid or a['id']==aid)),None)

def cards(p,opt):
    m=current(p); c=p['card']
    W=int(opt.get('width',1080))
    if not 640<=W<=2400: raise ValueError('宽度需在 640–2400 px')
    W,H=dimensions(opt.get('ratio','1:1'),W)
    en=opt.get('lang')=='EN'
    style=int(opt.get('template',0))
    bg,ink,muted=[('#ffffff','#222728','#83765e'),('#f3ece0','#503728','#9b613a'),('#202328','#fff8eb','#deb978')][style]
    bg=opt.get('bg') or bg
    pad=int(W*float(opt.get('margin',7))/100)
    inner=W-2*pad
    product=read(m['file']).crop(m['box'])
    scene_a=approved(p,opt.get('scene'))
    source=lambda v:next((s for s in p['sources'] if s['view']==v),None)
    names=['白底主图','场景主图','材质细节','尺寸图','亮灭对比','核心卖点','规格表']
    english=['Product','In context','Details','Dimensions','Light on / off','Highlights','Specifications']
    name=c.get('english' if en else 'name',c.get('sku',''))
    points=c.get('enpoints' if en else 'points','')
    keys=['diameter','length','width','height','drop','watts','temp','dim','material','color']
    labels=['Diameter','Length','Width','Body height','Suspension','Power','CCT','Dimming','Material','Color']
    facts=[(labels[i] if en else FIELDS[k].replace('mm','').replace('W',''),c[k]+(' mm' if i<5 else ' W' if i==5 else '')) for i,k in enumerate(keys) if c.get(k) and (not en or not re.search('[\u4e00-\u9fff]',c[k]))]
    pages=[]; skipped=[]
    for idx in opt.get('pages',[0,1,2,3,4,5,6]):
        idx=int(idx)
        title=names[idx]
        im=Image.new('RGB',(W,H),'white' if idx==0 else bg)
        d=ImageDraw.Draw(im)
        if idx==0:
            contain(im,product,(pad,pad,inner,H-pad*2))
        elif idx==1:
            if not scene_a: skipped.append('场景主图需通过审核的场景');continue
            sc=read(scene_a['file'],'RGB')
            contain(im,sc,(0,0,W,H))
        else:
            header=english[idx] if en else title
            if style==1:
                d.rounded_rectangle((pad//2,H*.21,W-pad//2,H*.82),radius=W//18,fill='#fffbf5')
            if style==2:
                d.line((pad,H*.16,W-pad,H*.16),fill=muted,width=2)
            textfit(im,header,(pad,H*.05,inner,H*.1),ink,min(W*.052,H*.062),True,style==1)
            top=int(H*.22); content=int(H*.55)
            if idx==2:
                ref=source('细节')
                if ref: detail=read(ref['file'])
                elif product.width>=850 and product.height>=500: detail=product
                else: skipped.append('缺少细节图或高清原片');continue
                im.paste(ImageOps.fit(flatten(detail,bg),(inner,content),R,centering=(.46,.64)),(pad,top))
            if idx==3:
                dim=next((k for k in ['diameter','width','length'] if c.get(k)),None)
                if not dim: skipped.append('尺寸图需确认直径、宽或长');continue
                xx,yy,ww,hh=contain(im,product,(pad,top,inner,H*.39))
                a,b=opt.get('line',[xx/W*100,(xx+ww)/W*100])
                left,right=round(W*float(a)/100),round(W*float(b)/100)
                y=round(H*.665)
                col='#875f39' if style==1 else muted
                d.line((left,y,right,y),fill=col,width=2)
                for x in (left,right):d.line((x,y-10,x,y+10),fill=col,width=3)
                textfit(im,dict(diameter='Ø ',width='W ',length='L ')[dim]+c[dim]+' mm',(pad,H*.695,inner,H*.09),col,W*.035,True,True)
            if idx==4:
                if not all(source(v) for v in VIEW[3:]): skipped.append('对比页需亮灯、灭灯两张实拍');continue
                for j,v in enumerate(VIEW[3:]):
                    x=pad+j*inner//2
                    view=source(v)
                    assert view is not None
                    contain(im,read(view['file']),(x,top,inner//2-6,H*.44))
                    textfit(im,['ON','OFF'][j] if en else v,(x,H*.69,inner//2,H*.08),('#63442b' if style==1 else ink),W*.03,True,True)
            if idx==5:
                if not points: skipped.append('缺少对应语言的确认卖点');continue
                contain(im,product,(pad,top,inner*.48,content))
                textfit(im,points,(W*.53,top+H*.05,W*.47-pad,content*.86),('#63442b' if style==1 else ink),W*.04,True)
            if idx==6:
                if not facts: skipped.append('缺少对应语言的确认参数');continue
                row=content/len(facts)
                for j,(k,v) in enumerate(facts):
                    y=top+j*row
                    col='#63442b' if style==1 else ink
                    d.line((pad,y,W-pad,y),fill=muted)
                    for a,x,w in [(k,pad,inner*.37),(v,pad+inner*.39,inner*.61)]:
                        textfit(im,a,(x,y+row*.13,w,row*.86),col,min(W*.032,row*.5),a==v)
            textfit(im,'  ·  '.join(filter(None,[c.get('brand'),name])),(pad,H*.855,inner,H*.124),ink,min(W*.034,H*.052),True,style==1)
        if opt.get('logo') and idx!=0: contain(im,read(opt['logo']),(W-pad-W*.15,H*.01,W*.15,H*.055))
        info=dict(file=save(im),page=idx,sourceFields=list(c),dimensions=im.size)
        pages.append((title,info))
    if opt.get('long') and pages:
        step=max(1,12000//H)
        for j in range(0,len(pages),step):
            group=pages[j:j+step]
            full=Image.new('RGB',(W,H*len(group)),bg)
            for offset,(_,info) in enumerate(group): full.paste(read(info['file'],'RGB'),(0,H*offset))
            pages.append(('详情长图 '+str(j//step+1),dict(file=save(full),dimensions=full.size)))
    if not pages: raise ValueError('；'.join(skipped) or '请选择页面')
    return pages,skipped

def shots(p,seconds,scene_id=None):
    a=approved(p,scene_id)
    src=p['sources'][0]
    cover=a['file'] if a else src['file']
    detail=next((s['file'] for s in p['sources'] if s['view']=='细节'),current(p)['white'])
    seq=[(cover,'全景推近',3),(cover,'渐亮',3),(detail,'细节平移',4),(cover,'全景平移',3),(current(p)['white'],'定版',2)]
    if seconds==6: seq=[(cover,'全景推近',2),(detail,'渐亮',2),seq[-1]]
    if seconds==10: seq=[seq[0],seq[1],(detail,'细节平移',2),seq[-1]]
    return [dict(file=f,motion=motion,seconds=t) for f,motion,t in seq]

def video_check(f,seconds,cuts):
    cap=cv.VideoCapture(str(path(f)))
    fps=cap.get(cv.CAP_PROP_FPS)
    w,h=[int(cap.get(i)) for i in (3,4)]
    if not fps: raise ValueError('视频解码失败')
    frames=0; issues=[]; last=None; diffs=[]; still=0; cover=None
    while True:
        ok,bgr=cap.read()
        if not ok:break
        if frames==0: cover=save(Image.fromarray(bgr[:,:,::-1]))
        if frames%max(1,round(fps/5))==0:
            g=cv.cvtColor(cv.resize(bgr,(160,90)),cv.COLOR_BGR2GRAY)
            t=frames/fps
            if last is not None:
                shift,_=cv.phaseCorrelate(np.float32(last),np.float32(g))
                move=np.float32([[1,0,shift[0]],[0,1,shift[1]]])
                aligned=cv.warpAffine(last,move,(160,90),borderMode=cv.BORDER_REPLICATE)
                delta=float(cv.absdiff(aligned,g).mean())
                diffs.append(round(delta,2))
                still=still+1 if delta<.09 else 0
                msg='黑帧' if g.max()<10 else ('疑似突变' if delta>22 and not any(abs(t-c)<.26 for c in cuts) else '疑似静帧' if still==9 else '')
                if msg: issues.append(dict(t=round(t,2),issue=msg,before=save(Image.fromarray(last)),after=save(Image.fromarray(g))))
            last=g
        frames+=1
    cap.release()
    if not cover or abs(frames/fps-seconds)>.35: raise ValueError('成片时长与分镜不符，请检查编码')
    return dict(file=f,cover=cover,fps=fps,dimensions=[w,h],duration=round(frames/fps,3),issues=issues,changes=diffs,hardFail=any(i['issue']=='黑帧' for i in issues))

def movie(p,opt,tick,preview=False):
    sec=int(opt.get('seconds',6))
    board=opt.get('shots') or shots(p,sec,opt.get('scene'))
    if not (2<=sec<=15) or sum(int(s['seconds']) for s in board)!=sec: raise ValueError('请让各镜头时长之和等于片长')
    allowed={s['file'] for s in p['sources']}|{current(p)['white']}|{a['file'] for a in p['assets'] if a['state']=='通过' and a['kind'] in ['场景','换灯']}
    W,H={'9:16':(720,1280),'16:9':(1280,720),'1:1':(960,960)}[opt.get('ratio','9:16')]
    f=uid()+'.mp4'; fps=24
    cmd=[ff.get_ffmpeg_exe(),'-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(fps),'-i','pipe:0']
    if opt.get('audio'):
        vol=max(0,min(1,float(opt.get('volume',40))/100))
        cmd+=['-protocol_whitelist','file,pipe','-stream_loop','-1','-i',str(path(opt['audio'])),'-map','0:v','-map','1:a:0','-af',f'volume={vol},afade=t=in:d=0.5,afade=t=out:st={sec-1}:d=1','-c:a','aac']
    cmd+=['-t',str(sec),'-c:v','libx264','-preset','veryfast','-pix_fmt','yuv420p','-movflags','+faststart',str(path(f))]
    proc=None if preview else subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=0x08000000)
    filmstrip=[]
    cuts=[]; clock=0; sizes=[]
    try:
        for j,s in enumerate(board):
            tick('镜头 %s / %s'%(j+1,len(board)))
            if s['file'] not in allowed: raise ValueError('视频仅可用本款原片、确认母版或已通过场景')
            cuts.append(clock)
            duration=int(s['seconds'])
            if duration<1: raise ValueError('镜头至少 1 秒')
            clock+=duration
            img=flatten(read(s['file']))
            sizes.append(img.size)
            motion=s['motion']
            bg=ImageOps.fit(img,(W,H),R).filter(ImageFilter.GaussianBlur(42))
            brand=opt.get('brand') and j==len(board)-1
            base=Image.blend(bg,Image.new('RGB',(W,H),'#27221d'),.48)
            contain(base,img,(0,0,W,H*(.79 if brand else 1)))
            if brand:
                base.paste('#211f1c',(0,int(H*.79),W,H))
                textfit(base,'  ·  '.join(p['card'][k] for k in ['brand','name','sku'] if k in p['card']),(W*.08,H*.84,W*.84,H*.125),'white',min(W,H)*.044,True,True)
                if opt.get('logo'): contain(base,read(opt['logo']),(W*.37,H*.79,W*.26,H*.05))
            arr=np.array(base)
            if motion=='渐亮':
                yy,xx=np.ogrid[:H,:W]
                light=np.exp(-((xx-W*.5)**2+(yy-H*.45)**2)/(W*.16*H))
                dark=np.uint8(arr*(1-.38*light[:,:,None]))
            n=duration*fps
            pictures=[]
            for k in ([0,n-1] if preview else range(n)):
                t=(1-np.cos(np.pi*k/(n-1)))/2
                if motion=='渐亮': frame=cv.addWeighted(dark,1-t,arr,t,0)
                elif motion=='定版': frame=arr
                else:
                    slide='平移' in motion
                    z=1.045 if slide else 1+.052*t
                    mat=cv.getRotationMatrix2D((W/2,H/2),0,z)
                    if slide: mat[0,2]+=(t-.5)*W*.04
                    frame=cv.warpAffine(arr,mat,(W,H),borderMode=cv.BORDER_REPLICATE)
                if preview:
                    pictures.append(save(Image.fromarray(frame)))
                else:
                    assert proc and proc.stdin is not None
                    proc.stdin.write(frame.tobytes())
            if preview:filmstrip.append(dict(start=cuts[-1],end=clock,pictures=pictures,motion=motion,source=img.size))
        if preview:return dict(shots=filmstrip,dimensions=[W,H],duration=sec)
        assert proc and proc.stdin is not None
        proc.stdin.close()
        if proc.wait(timeout=60): raise ValueError('编码失败，请检查音轨或磁盘空间')
    finally:
        if proc:
            if proc.poll() is None: proc.kill();proc.wait()
            if proc.stdin is not None and not proc.stdin.closed: proc.stdin.close()
            if proc.stderr is not None: proc.stderr.close()
    tick('解码与帧间检查')
    info=video_check(f,sec,cuts)
    info['issues']=[q for q in info['issues'] if q['issue']!='疑似静帧' or not any(
        start<=q['t']<start+int(s['seconds']) and s['motion']=='定版' for s,start in zip(board,cuts))]
    return dict(**info,sources=sizes,shots=board)
