from render import *
from urllib import request,error,parse
import math

cfg={}
if (ROOT/'.env').is_file():
    for line in (ROOT/'.env').read_text('utf-8-sig').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k,v=line.split('=',1)
            cfg[k.strip()]=v.strip().strip('"')
def env(k,default=''):return os.getenv(k,cfg.get(k,'')) or default
KEY=env('DASHSCOPE_API_KEY')
KEY_ERROR=''
if not KEY and cfg.get('DASHSCOPE_KEY_DPAPI'):
    try:
        from credentials_win import protect_bytes
        KEY=protect_bytes(base64.b64decode(cfg['DASHSCOPE_KEY_DPAPI']),decrypt=True).decode('ascii')
    except (OSError,ValueError,AttributeError):
        KEY_ERROR='本机密钥解密失败，请用配置时的 Windows 账户启动或更换密钥。'
SPACE=env('WORKSPACE_ID')
HOST=f'{SPACE}.cn-beijing.maas.aliyuncs.com' if SPACE else 'dashscope.aliyuncs.com'
MODELS=dict(vision=env('VISION_MODEL','qwen3.6-plus'),image=env('IMAGE_MODEL','qwen-image-3.0'),video=env('VIDEO_MODEL','wan2.7-i2v-2026-04-25'))
PROMPTS={
'抠图':'输出用于抠图的黑白蒙版。严格对齐原图，保持原始机位、主体位置、大小和比例不变。将整件产品涂成纯白色实心剪影，非产品区域涂成纯黑。保留原有细杆、吊线、链条、底座和每个分支，产品内部真实镂空为黑色。去除手、包装、支架、投影、光晕与房间。不要裁切、居中重排、加边框或文字。只输出一张黑白遮罩。',
'商品场景':'以图一白底产品为唯一商品参考，创作真实的商业摄影场景。保持原款造型、材质、色彩、各部件数量与比例，不添加同类装饰。安装点合理，光影与周围环境一致。不添加文字、标志、水印。',
'识别':'你是灯具质检员。仅记录可见事实。只返回 JSON，包括轮廓、安装面、连接关系、灯头、灯臂、吊线、底盘、发光区、易损细节、可数数量、证据区域、候选区域、不可判断项。不确定数量填 null，不推测工厂参数。',
'质检':'图一是原片，图二是候选图。对照确认字段，检查是否同款、头数、连接、安装、边缘、光影。只输出 JSON，结论 pass/review/fail，问题列表给出类别、严重度、证据坐标和修复动作。不能确认填 review。',
'空景':'制作建筑摄影空景。镜头略仰，保持垂直线端正，上方留出完整天花和空白安装区，家具在下方。无任何灯具、吊线、人物、文字或水印。如有参考图只借用配色、构图与材料。',
'修补':'图一为标了洋红色的原房间。只在洋红色区域补全移除旧灯后的墙面、线条和纹理，不画新灯，保留相机、透视及家具，去除所有洋红色。',
'动态':'单个连续镜头，摄影机缓慢推进，灯体静止，保持原灯数量、连接、材质、位置和轮廓。曝光平稳，无漂移、旋转、切镜、文字、音频或标志。'}
def engine(kind):
    return 'vision' if kind in ('识别','质检') else 'video' if kind=='动态' else 'image'
def price(kind):
    try:
        n=float(env(engine(kind).upper()+'_PRICE'))
        if n>0 and math.isfinite(n):return n
    except ValueError: pass
    return None
def image_input_price():
    try:
        n=float(env('IMAGE_INPUT_PRICE','0.02' if MODELS['image']=='qwen-image-3.0' else '0'))
    except ValueError:return None
    return n if n>=0 and math.isfinite(n) else None

def config():
    return dict(ready=bool(KEY and re.fullmatch('[a-zA-Z0-9-]*',SPACE)),issue=KEY_ERROR,models=MODELS,prompts=PROMPTS,prices={k:price(k) for k in PROMPTS},imageInput=image_input_price(),host=HOST)
def diagnose():
    if not config()['ready']:raise ValueError(KEY_ERROR or '请先在本机配置百炼密钥')
    res=api('/compatible-mode/v1/models')
    visible=any(a.get('id')==MODELS['image'] for a in res.get('data',[]))
    return dict(visible=visible,message='百炼鉴权成功，'+MODELS['image']+(' 在模型列表中。未发起出图。' if visible else ' 未出现在模型列表中，请核对权限。'))

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def api(endpoint,body=None,async_mode=False):
    if not config()['ready']:raise ValueError(KEY_ERROR or '请检查百炼密钥或业务空间 ID')
    headers={'Authorization':'Bearer '+KEY,'Content-Type':'application/json'}
    if async_mode:headers['X-DashScope-Async']='enable'
    req=request.Request('https://'+HOST+endpoint,headers=headers,data=dumps(body).encode() if body else None)
    try:
        with request.build_opener(NoRedirect).open(req,timeout=100 if body else 18) as r:return json.load(r)
    except error.HTTPError as e:
        reason={400:'检查提示词、画幅和图片格式',401:'密钥无效或地域不匹配',403:'检查模型授权与业务空间',429:'请求频率或额度受限'}.get(e.code,'请在百炼控制台核对原任务')
        raise ValueError('百炼 HTTP '+str(e.code)+'，'+reason) from None
    except (error.URLError,TimeoutError):
        raise ValueError('连接百炼超时或网络不可用，请核对任务状态。') from None
def photo(f):
    im=flatten(read(f))
    im.thumbnail((1920,1920))
    if min(im.size)<240:raise ValueError('云端副本短边不足 240px，请换用清晰原片')
    if max(im.size)>10*min(im.size):raise ValueError('百炼输入图片长宽比不能超过 10 比 1')
    b=io.BytesIO()
    im.save(b,'JPEG',quality=94)
    return 'data:image/jpeg;base64,'+base64.b64encode(b.getvalue()).decode()
def download(url):
    u=parse.urlsplit(url)
    if u.scheme!='https' or not (u.hostname or '').endswith(('.aliyuncs.com','.alicdn.com')):raise ValueError('返回域名异常，请检查任务')
    with request.build_opener(NoRedirect).open(url,timeout=120) as r:data=r.read(160000001)
    if not 0<len(data)<=160000000:raise ValueError('返回文件异常')
    return data
def quote(d):
    kind=d['cloud']
    if kind not in PROMPTS:raise ValueError('未知的云端操作')
    rate=price(kind)
    if not config()['ready'] or not rate:raise ValueError(KEY_ERROR or '请检查百炼密钥和计费单价')
    n=int(d.get('seconds',6)) if kind=='动态' else 1
    cost=rate*n
    if engine(kind)=='image':
        fee=image_input_price()
        if fee is None:raise ValueError('请检查图片输入单价')
        refs=int(kind in ('抠图','商品场景','修补'))+int(bool((kind=='商品场景' and d.get('room')) or (kind in ('空景','商品场景') and d.get('style'))))
        cost+=refs*fee
    cost=round(cost,6)
    if not 1<=n<=15 or d.get('consent') is not True or not cost<=float(d.get('cap',0))<100000:
        raise ValueError('请确认本次发送与费用，且预算不能低于估算')
    return cost

def image_size(d,files):
    if d['cloud']=='抠图' or d.get('ratio')=='原幅' or d['cloud']=='修补':
        ref=d.get('room') if d['cloud']!='抠图' else files[0]
        with Image.open(path(ref)) as im:w,h=im.size
    else:w,h=dimensions(d.get('ratio','4:5'),1080)
    if max(w,h)>8*min(w,h):raise ValueError('千问输出画幅不能超过 8 比 1，请先裁切')
    scale=min(2048/max(w,h),max(1,600/math.sqrt(w*h)))
    w,h=[max(8,round(t*scale/8)*8) for t in (w,h)]
    if max(w,h)>8*min(w,h) or not 512**2<=w*h<=2048**2:raise ValueError('输出画幅不符合百炼要求')
    return f'{w}*{h}'

def qwen_cut(source,generated):
    # Never substitute generated colors for the original product pixels.
    from focus import guided
    im=read(source)
    ref=read(generated)
    if abs((ref.width/ref.height)/(im.width/im.height)-1)>.045:
        raise ValueError('千问蒙版画幅与原片不一致，未覆盖原母版。请改用本地精修')
    if ref.getchannel('A').getextrema()[0]<20:
        matte=ref.getchannel('A')
    else:
        rgb=np.asarray(ref.convert('RGB'))
        matte=ref.convert('L')
        a=np.asarray(matte)
        if np.mean(np.ptp(rgb,axis=2)>28)>.05 or np.mean((a>48)&(a<207))>.24:
            raise ValueError('千问没有返回有效的黑白蒙版，原片和母版已保留。可切换本地识别')
    m=np.asarray(matte,dtype='float32')/255
    if not .001<float((m>.5).mean())<.97:raise ValueError('千问蒙版范围异常，请用本地勾边')
    logits=np.log((m+.001)/(1.001-m))
    mask_img=guided(im,logits,True)
    alpha=Image.fromarray(np.minimum(np.asarray(im.getchannel('A')),np.asarray(mask_img)))
    if not alpha.getbbox():raise ValueError('未检测到有效主体，原母版已保留')
    im.putalpha(alpha)
    f=save(im)
    im.thumbnail((240,210))
    info=inspect_alpha(alpha)
    info['warnings'].insert(0,'千问生成的轮廓可能偏移，请核对原片、吊线、镂空和数量。')
    return dict(name='千问抠图',file=f,thumb=save(im),**info)

def remote(p,j,tick):
    d=j['opt']; kind=d['cloud']; typ=engine(kind)
    model=MODELS[typ]
    files=[]
    prompt=d.get('prompt') or PROMPTS[kind]
    if kind=='抠图':
        files=[p['sources'][0]['file']]
    elif kind=='商品场景':
        if not p['confirmed'] and not j.get('remote'):raise ValueError('请先确认母版')
        files=[d.get('product') or current(p)['white']]
        if d.get('room') or d.get('style'):files.append(d.get('room') or d['style'])
    elif kind in ['识别','质检']:
        files=[p['sources'][0]['file']]
        if kind=='质检':
            a=item(p['assets'],d['aid'])
            files.append(a['file'])
            prompt+=' 工厂确认：'+dumps(p['card'])
    elif kind=='动态':
        a=approved(p,d.get('aid'))
        if not a: raise ValueError('需先通过场景审核')
        files=[a['file']]
        if d.get('last'): files.append(item([x for x in p['assets'] if x['state']=='通过' and x['kind'] in ('场景','换灯')],d['last'])['file'])
        prompt+=str(d['seconds'])+'秒。'
    elif kind=='空景':
        if d.get('style'):files=[d['style']]
        if not d.get('prompt'):
            q=PRESETS[int(d['preset'])]
            prompt+=q['name']+'，'+q['style']+'，'+d.get('day','日景')+'，'+d.get('ratio','4:5')
    elif kind=='修补':
        im=read(d['room'],'RGB')
        zone=mask(d.get('erase'),im.size)
        if not zone.getbbox(): raise ValueError('请先涂抹旧灯')
        im.paste('#ff00ff',(0,0,*im.size),zone)
        files=[save(im)]
    else: raise ValueError('不支持的操作')
    meta=dict(template='DY-1',prompt=prompt,model=model,inputs=files)
    if not j.get('remote'):
        imgs=[photo(f) for f in files]
        if typ=='image':size=image_size(d,files)
        tick('已记录提交意图',intent=True,meta=meta)
        if typ=='vision':
            content=[dict(type='image_url',image_url=dict(url=v)) for v in imgs]+[dict(type='text',text=prompt)]
            res=api('/compatible-mode/v1/chat/completions',dict(model=model,messages=[dict(role='user',content=content)],enable_thinking=False,max_tokens=1500))
            tick('已收到视觉结果',usage=res.get('usage'))
            return dict(**meta,result=res['choices'][0]['message']['content'],kind=kind,time=now(),aid=d.get('aid'))
        if typ=='image':
            body=dict(model=model,input=dict(messages=[dict(role='user',content=[dict(image=v) for v in imgs]+[dict(text=prompt)])]),parameters=dict(size=size,n=1,watermark=False,prompt_extend=False))
            endpoint='image-generation/generation'
        else:
            body=dict(model=model,input=dict(prompt=prompt,media=[dict(type=k,url=v) for k,v in zip(['first_frame','last_frame'],imgs)]),parameters=dict(resolution='720P',duration=int(d['seconds']),prompt_extend=False,watermark=False))
            endpoint='video-generation/video-synthesis'
        out=api('/api/v1/services/aigc/'+endpoint,body,True)['output']
        j['remote']=out['task_id']
        tick('云端已受理',remote=j['remote'])
    for _ in range(100):
        tick('百炼正在处理 · 已等待 '+str(_*6)+' 秒')
        res=api('/api/v1/tasks/'+parse.quote(j['remote'],safe=''))
        out=res['output']
        if out['task_status']=='SUCCEEDED':break
        if out['task_status'] not in ['PENDING','RUNNING']:raise ValueError('远端状态 '+out['task_status']+'，请核对百炼任务记录')
        time.sleep(6)
    else: raise ValueError('查询超时，请继续查询原任务')
    tick('下载并校验',usage=res.get('usage'))
    if typ=='image':
        f=ingest(download(out['choices'][0]['message']['content'][0]['image']))['file']
        if kind=='抠图':
            return dict(**meta,kind=kind,**qwen_cut(files[0],f),time=now())
        if kind=='商品场景':
            with Image.open(path(f)) as im:sz=list(im.size)
            return dict(**meta,file=f,dimensions=sz)
        if kind=='修补':
            original=read(d['room'],'RGB')
            patch=read(f,'RGB').resize(original.size,R)
            original.paste(patch,(0,0),mask(d['erase'],original.size))
            f=save(original)
        return dict(**meta,kind=kind,file=f,time=now(),room=d.get('room'),erase=d.get('erase'),protect=d.get('protect'),preset=d.get('preset'))
    raw=write(download(out['video_url']),'mp4')
    f=uid()+'.mp4'
    subprocess.run([ff.get_ffmpeg_exe(),'-loglevel','error','-protocol_whitelist','file,pipe','-i',str(path(raw)),'-an','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(path(f))],check=True,timeout=180,creationflags=0x08000000)
    return dict(**meta,**video_check(f,int(d['seconds']),[]))
