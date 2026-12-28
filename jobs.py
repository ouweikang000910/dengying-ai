from cloud import *
import traceback
class StopJob(Exception):pass

def enqueue(pid,mode,opt,token=None):
    with lock:
        if token:
            for row in records('job'):
                if row.get('token')==token: return row
        p=get(pid)
        for key in ('erase','area','protect'):
            if str(opt.get(key,'')).startswith('data:image/png;base64,'):
                sz=dimensions(opt.get('ratio','4:5'),1080) if key=='area' and opt.get('ratio')!='原幅' else read(opt['room']).size
                opt[key]=save(mask(opt[key],sz))
        if mode=='cloud':
            if not token:raise ValueError('缺少本次授权编号')
            if opt.get('cloud')=='商品场景':
                if not p['confirmed']:raise ValueError('请先确认母版')
                opt['product']=current(p)['white']
            opt['model']=MODELS[engine(opt['cloud'])]
        return put('job',dict(id=uid(),pid=pid,mode=mode,operation=opt.get('cloud',''),opt=opt,token=token,time=now(),state='排队中',stage='等待处理',estimate=quote(opt) if mode=='cloud' else 0,title=label(p),version=p['rev']))
def control(jid,action):
    with lock:
        j=get(jid,'job')
        if j['state']=='已完成':return j
        if j.get('intent') and not j.get('remote') and action=='继续':
            raise ValueError('远端受理情况未知，请核账，禁止自动重提')
        if action=='继续':
            if j.get('pid'):get(j['pid'])
            if j['state'] not in ('暂停','失败','取消'): return j
            j.update(state='排队中',stage='继续原任务',error='')
        elif action in ['暂停','取消']:
            j.update(state=action,stage='远端可能继续计费' if j.get('intent') else '在步骤边界停止')
        return put('job',j)
def recover():
    for j in records('job'):
        if j['state']=='处理中':
            j['state']='暂停' if j.get('intent') and not j.get('remote') else '排队中'
            j['stage']='需核对远端账单' if j['state']=='暂停' else '重启恢复'
            put('job',j)

def runjob(j):
    jid=j['id']
    p=get(j['pid']); d=j['opt']; mode=j['mode']
    def tick(msg,**extra):
        with lock:
            live=get(jid,'job')
            if live['state']!='处理中':
                if extra.get('remote'):
                    live.update(extra);put('job',live)
                raise StopJob()
            live.update(stage=msg,**extra)
            put('job',live)
    def check():
        if get(p['id'])['rev']!=p['rev']:raise ValueError('制作期间项目发生改变，请检查最新版本再继续')
    if mode=='cloud':
        if j['version']!=p['rev'] and not j.get('remote'):raise ValueError('项目已变更，请重新核对发送范围')
        if not j.get('remote'):
            if d.get('model')!=MODELS[engine(d['cloud'])] or quote(d)!=j['estimate']:raise ValueError('模型或价格发生变化，请重新确认')
        result=remote(p,j,tick)
        with lock:
            tick('保存云端候选')
            q=get(p['id'])
            if d['cloud']=='商品场景':
                a=asset(q,'场景','千问商品场景',result,{k:v for k,v in d.items() if k not in ('token','cap','consent')})
                if q['rev']!=j['version']:
                    a.update(state='旧版',master=next((m['id'] for m in q['masters'] if m['white']==d['product']),a['master']))
            elif d['cloud']=='动态' and q['rev']==j['version']:
                asset(q,'视频','AI 动态候选',result,d,list(FIELDS))
            else:
                q['insights'].append(result)
                if d['cloud']=='质检':
                    a=item(q['assets'],d['aid'])
                    a['inspection']=result['result']
                    if re.search(r'"(?:status|verdict|结论|result)"\s*:\s*"fail"',a['inspection'],re.I):
                        if a['state']!='旧版':
                            a.update(state='退回',selected=False,hardFail=True,reason='视觉质检返回 fail，请查看证据并重做')
                            q['closed']=False
            log(q,'云端'+d['cloud']+' · 需人工复核')
        return
    steps=d.get('steps',['抠图','场景']) if mode=='batch' else [mode]
    done=j.get('done',[])
    notes=[]
    for step in steps:
        if step in done:continue
        tick(step+' · 本地计算')
        results:list[tuple]=[]
        if step=='抠图':
            if not p['masters']:
                im=read(p['sources'][0]['file'])
                versions,_=candidates(im,p['sources'][0],classify(p['card']),{})
                info=master(im,versions[0][1])
                with lock:
                    check();tick('保存母版')
                    set_master(p,info,dict(engine=versions[0][0]))
        elif not p['confirmed']:
            with lock:
                live=get(jid,'job')
                live.update(state='暂停',stage='请打开该款核对并确认母版，再继续')
                put('job',live)
            return
        elif step in ('场景','换灯'):
            for i in d.get('picks',[d.get('preset',TYPES[classify(p['card'])]['scenes'][0])]):
                m=current(p)
                opt={**d,'preset':i}
                preset=PRESETS[i]
                if len(d.get('picks',[]))>1 or 'x' not in opt:
                    opt.update(plan(p['card'],i,preset,d.get('ratio','4:5')))
                if mode=='batch':
                    for key in ('anchor','ax','ay'): opt.pop(key,None)
                opt['anchor']=opt.get('anchor') or p['card'].get('anchor') or {5:'壁装',6:'落地'}.get(i,'顶装')
                if opt.get('anchor') in ('落地','台面') and opt['y']<50: opt['y']=82
                if opt.get('anchor')=='壁装' and opt['y']<20: opt['y']=42
                if opt['anchor']=='顶装' and opt['y']>25 and mode!='换灯' and 'ay' not in opt: opt['y']=8
                title='指定空间' if step=='换灯' else '实拍空间' if d.get('room') else preset['name']
                if mode=='batch' and d.get('missing') and any(a['title']==title and a['state'] not in ('旧版','退回') for a in p['assets']):continue
                results.append((step,title,scene(m,opt,step=='换灯'),opt,None))
        elif step=='套图':
            pages,skipped=cards(p,d.get('shop',d))
            notes.extend(skipped)
            for title,info in pages:
                common=['sku','variant','category','color','shape','heads','arms','lines','rings','links','mount','material','emission','diameter','length','width','height','drop','anchor']
                deps=common+['brand','name','english']
                if info.get('page') in (0,1):deps=common
                if info.get('page')==5:deps+=['points','enpoints']
                if info.get('page') in (6,None):deps=list(FIELDS)
                results.append((step,title,info,d.get('shop',d),deps))
        elif step=='视频':
            opt=d.get('video',d)
            results.append((step,'保真剪辑',movie(p,opt,tick),opt,list(FIELDS)))
        else:raise ValueError('不支持的步骤')
        with lock,db:
            check();tick('保存 '+step)
            for args in results:asset(p,*args)
            if results:log(p,step+'完成 · '+str(len(results))+' 项待复核')
            done.append(step)
            tick('已完成 '+step,done=done,notes=notes)
def worker():
    while True:
        j=None
        with lock:
            for q in reversed(records('job')):
                if q['state']=='排队中':
                    j=q; j.update(state='处理中',stage='准备输入')
                    put('job',j);break
        if not j:
            time.sleep(.45);continue
        try:
            runjob(j)
            with lock:
                live=get(j['id'],'job')
                if live['state']=='处理中':
                    live.update(state='已完成',stage='已落盘')
                    put('job',live)
        except StopJob:pass
        except Exception as e:
            with lock:
                live=get(j['id'],'job')
                if live['state']=='处理中':
                    err=str(e) if isinstance(e,ValueError) else type(e).__name__+'，请检查文件、网络和模型配置'
                    if live.get('intent'):err+=' · 已提交可能计费，请核账'
                    live.update(state='失败',error=err)
                    put('job',live)
            if not j.get('intent'): traceback.print_exc()
