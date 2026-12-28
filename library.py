from imaging import *
import sqlite3, datetime, threading, zipfile, csv, time, shutil
from openpyxl import Workbook, load_workbook
from contextlib import contextmanager

lock=threading.RLock()
db=sqlite3.connect(DATA/'library.sqlite3',check_same_thread=False)
db.execute('PRAGMA journal_mode=WAL')
db.execute('CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, kind TEXT, body TEXT)')
db.commit()
FIELDS=dict(zip('sku name variant series category anchor color material shape heads arms lines rings links mount emission diameter width height length drop watts temp dim brand points english enpoints'.split(),
'款号 品名 规格 系列 类别 安装方式 颜色 表面材质 主体轮廓 灯头数 灯臂数 吊线数 灯圈数 连接关系 底盘与锚点 发光区域 直径mm 宽mm 灯体高mm 长mm 吊线长mm 功率W 支持色温 调光能力 品牌 已确认卖点 英文品名 英文卖点'.split()))
VIEW=['正面','侧面','细节','亮灯','灭灯']
def now():
    return datetime.datetime.now().isoformat(timespec='seconds')
def dumps(x):
    return json.dumps(x,ensure_ascii=False,allow_nan=False)
def put(kind,obj):
    with lock,db:
        db.execute('REPLACE INTO records VALUES(?,?,?)',(obj['id'],kind,dumps(obj)))
    return obj
def get(key,kind='project'):
    with lock:
        row=db.execute('SELECT body FROM records WHERE id=? AND kind=?',(key,kind)).fetchone()
    if not row: raise ValueError('记录不存在，请刷新')
    return json.loads(row[0])
def records(kind):
    with lock:
        return [json.loads(r[0]) for r in db.execute('SELECT body FROM records WHERE kind=? ORDER BY rowid DESC',(kind,))]
def log(p,msg,kind='project'):
    p['time']=now()
    p['events'].append([p['time'],msg])
    p['rev']+=1
    return put(kind,p)
def create(src,card=None):
    p=dict(id=uid(),rev=0,card={},sources=[src],masters=[],assets=[],archives=[],events=[],insights=[],confirmed=False)
    if card: change(p,card,save_now=False)
    return log(p,'原片已保存 · 草稿')
def attach_room(p,src):
    if src['w']*src['h']>14000000:
        scaled=read(src['file'])
        scaled.thumbnail((3600,3600))
        src=dict(src,file=save(scaled),w=scaled.width,h=scaled.height)
    p.setdefault('rooms',[]).append(src)
    return log(p,'添加实拍空间底图')
def status(p):
    if p.get('closed'): return '已归档'
    if p['assets']: return '待审核'
    return '制作中' if p['masters'] else '草稿'
def summary(p):
    return dict(id=p['id'],rev=p['rev'],time=p['time'],card=p['card'],state=status(p),thumb=p['sources'][0]['thumb'],batch=p.get('batch',''),filename=p['sources'][0].get('name',''))

def recycle_list():
    with lock:
        rows=[dict(**summary(p),deleted=p['deleted']) for p in records('trash')]
        for p in records('project'):
            for a in p.get('removed',[]):
                rows.append(dict(**summary(p),aid=a['id'],title=a['title'],version=a['version'],
                                 preview=a.get('cover') or a['file'],deleted=a['deleted']))
        return sorted(rows,key=lambda q:q['deleted'],reverse=True)

def recycle(d,restore=False):
    with lock:
        pid=d['id']
        aid=d.get('aid')
        p=get(pid,'trash' if restore and not aid else 'project')
        if p['rev']!=d.get('rev'):raise ValueError('项目已更新，请刷新后重新选择')
        if any(j.get('pid')==pid and j['state'] in ('排队中','处理中') for j in records('job')):
            raise ValueError('该产品还有任务，请等任务结束或在任务中心取消后再操作')
        if not aid:
            if restore:
                p.pop('deleted')
                log(p,'从回收站恢复产品')
            else:
                p['deleted']=now()
                log(p,'整款产品移入回收站','trash')
            return {'id':pid}
        removed=p.setdefault('removed',[])
        source,target=(removed,p['assets']) if restore else (p['assets'],removed)
        a=item(source,aid)
        source.remove(a)
        a.update(required=False,selected=False)
        if restore:
            a.pop('deleted')
            target.append(a)
            target.sort(key=lambda x:(x['time'],x['version']))
        else:
            a['deleted']=now()
            target.append(a)
        p['closed']=False
        return log(p,('恢复素材 · ' if restore else '移入回收站 · ')+a['title']+' v'+str(a['version']))
def item(arr,key):
    for obj in arr:
        if obj['id']==key: return obj
    raise ValueError("请先选择可用版本")
def current(p):
    if not p['masters']: raise ValueError('请先制作母版')
    return p['masters'][-1]
def invalidate(p,fields=None):
    p['closed']=False
    for a in p['assets']+p.get('removed',[]):
        if fields is None or set(a['deps'])&fields:
            a.update(state='旧版',selected=False)
def change(p,card,save_now=True):
    values={k:str(v).strip() for k,v in card.items() if k in FIELDS and v is not None and str(v).strip()}
    for k,v in values.items():
        if len(v)>300: raise ValueError(FIELDS[k]+'文字过长')
        if k in 'diameter width height length drop watts heads arms lines rings'.split() and not re.fullmatch(r'\d{1,6}(\.\d{1,3})?',v):
            raise ValueError(FIELDS[k]+'请只填数字，未知留空')
        if k in ['heads','arms','lines','rings'] and '.' in v: raise ValueError('数量必须是整数')
    changed={k for k in FIELDS if values.get(k)!=p['card'].get(k)}
    if changed:
        invalidate(p,changed)
        if changed.intersection(('sku','variant','color','heads','arms','lines','rings','shape','links')):
            p['confirmed']=False
        p['card']=values
        p['cardSource']=p['sources'][0]['file']
        p['cardTime']=now()
    if save_now: return log(p,'已确认产品资料 · '+'、'.join(FIELDS[k] for k in sorted(changed)))
def set_master(p,info,params):
    invalidate(p)
    m=dict(**info,id=uid(),version=len(p['masters'])+1,source=p['sources'][0]['file'],card=p['card'],params=params,time=now())
    p['masters'].append(m)
    p['confirmed']=False
    return log(p,'母版 v%d 已保存，请核对结构'%m['version'])
def asset(p,kind,title,info,params,deps=None):
    m=current(p)
    if deps is None:
        deps=['sku','variant','category','color','shape','heads','arms','lines','rings','links','mount','material','emission','diameter','length','width','height','drop','anchor']
    versions=[a['version'] for a in p['assets']+p.get('removed',[]) if a['title']==title]
    a=dict(id=uid(),kind=kind,title=title,version=1+max(versions,default=0),time=now(),master=m['id'],state='待复核',favorite=False,selected=False,required=False,deps=deps,params=params,**info)
    p['assets'].append(a)
    p['closed']=False
    return a

def accept_master(p):
    m=current(p)
    if not p['confirmed']:
        p['confirmed']=True
        for title,key in [('透明灯具','file'),('白底主图','white')]:
            asset(p,'母版',title,dict(file=m[key]),{},['sku','variant','color','heads','arms','lines','rings','shape','links'])
    return log(p,'工厂确认商品主体与母版')
def review(p,d):
    a=item(p['assets'],d['aid'])
    if 'favorite' in d: a['favorite']=bool(d['favorite'])
    if 'required' in d:
        a['required']=bool(d['required'])
        p['closed']=False
    if 'decision' in d:
        decision=d['decision']
        if decision not in ['通过','退回','待复核'] or a['state']=='旧版': raise ValueError('版本无效，请按当前母版重做')
        if decision=='通过' and (a.get('hardFail') or a.get('protectedDiff',0)!=0 or not p['confirmed']):
            raise ValueError('存在硬性缺陷，请先重做')
        a.update(state=decision,selected=decision=='通过',reason=d.get('reason',''),reviewed=now())
        p['closed']=False
    if 'selected' in d:
        if a['state']!='通过': raise ValueError('请先通过该版本')
        a['selected']=bool(d['selected'])
        p['closed']=False
    return log(p,a['title']+' v'+str(a['version'])+' · '+a['state']+' '+a.get('reason',''))
def safe(s):
    t=re.sub(r'[\\/:*?"<>|\x00-\x1f]','_',str(s)).strip(' .')[:52].strip(' .') or '未命名'
    if re.match(r'^(CON|PRN|AUX|NUL|COM\d|LPT\d)(\.|$)',t,re.I): t='_'+t
    return t
def csvdata(rows):
    s=io.StringIO()
    csv.writer(s).writerows([["'"+str(v) if str(v).lstrip().startswith(('=','+','-','@')) else v for v in row] for row in rows])
    return s.getvalue().encode('utf-8-sig')
def label(p):
    return safe(p['card'].get('sku',p['id'][:8]))+'_'+safe(p['card'].get('variant','单规格'))
def package(p,archive=True):
    card=p['card']
    if not card.get('sku') or not card.get('name') or not p['confirmed']: raise ValueError('请确认商品主体，填写款号与品名')
    def key(c): return (c.get('sku','').casefold(),c.get('variant','单规格').casefold())
    if any(q['id']!=p['id'] and key(q['card'])==key(card) for q in records('project')): raise ValueError('款号与规格重复，请区分变体')
    chosen=[a for a in p['assets'] if a['selected'] and a['state']=='通过' and a['master']==current(p)['id'] and not a.get('hardFail')]
    missing=[a['title'] for a in p['assets'] if a['required'] and a not in chosen]
    if archive and missing: raise ValueError('必交项尚未通过并选入：'+'、'.join(missing))
    if not chosen: raise ValueError('请先审核通过并选入成品')
    f=uid()+'.zip'
    names=set()
    rows=[['文件','类别','版本','审核时间']]
    with zipfile.ZipFile(path(f),'w',zipfile.ZIP_DEFLATED) as z:
        for a in chosen:
            for k in ['file','cover']:
                if not a.get(k): continue
                src=path(a[k])
                if not src.is_file() or not src.stat().st_size: raise ValueError('文件缺失，请重新生成')
                if src.suffix=='.png':
                    with Image.open(src) as im: im.verify()
                title=safe(a['title'])+('_封面' if k=='cover' else '')
                ratio=safe(a['params'].get('ratio','原幅').replace(':','x'))
                stem=f"{label(p)}_{title}_{ratio}_v{a['version']:02}"
                name=stem+src.suffix
                while name.lower() in names: name=stem+'_'+uid()[:5]+src.suffix
                names.add(name.lower())
                z.write(src,name)
                rows.append([name,a['kind'],a['version'],a['reviewed']])
        z.writestr('产品资料.csv',csvdata([['字段','确认值']]+[[FIELDS[k],v] for k,v in card.items()]))
        z.writestr('文件清单.csv',csvdata(rows))
        if missing: z.writestr('缺失清单.csv',csvdata([[v] for v in missing]))
    if archive:
        p['archives'].append(dict(time=now(),file=f,card=card,ids=[a['id'] for a in chosen],master=current(p)['id']))
        p['closed']=True
        log(p,'完成上新 · 归档第 %d 版'%len(p['archives']))
    return dict(file=f,name=label(p)+'_素材包.zip')
def backup(p):
    f=uid()+'.zip'
    body=dumps({k:v for k,v in p.items() if k!='removed'})
    with zipfile.ZipFile(path(f),'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('工程.json',body)
        for s in set(re.findall(r'"([a-f0-9]{32}\.(?:png|webp|jpg|mp4|wav|mp3|m4a))"',body)):
            if path(s).exists(): z.write(path(s),'files/'+s)
    return dict(file=f,name=label(p)+'_工程备份.zip')

HEAD=['文件名','视角']+list(FIELDS.values())
def examples():
    rows=[HEAD,['LY-8012_800_正面.png','正面','LY-8012','六头吊灯','800mm','星轨','吊灯','顶装','香槟金','','',6,'','','','','','',800],['LY-8012_600_正面.jpg','正面','LY-8012','六头吊灯','600mm','星轨','吊灯','顶装','香槟金','','',6,'','','','','','',600]]
    wb=Workbook()
    ws=wb.active
    ws.title='产品导入'
    for row in rows: ws.append(row)
    ws.freeze_panes='C2'
    for col in ws.columns: ws.column_dimensions[col[0].column_letter].width=26 if col[0].column==1 else 16
    wb.save(ROOT/'examples/批量导入.xlsx')
    (ROOT/'examples/批量导入.csv').write_bytes(csvdata(rows))
    (ROOT/'examples/试用记录.csv').write_bytes(csvdata([['日期','款号','品类','首轮产出','首轮可用','首轮可用率','总产出','最终通过','最终通过率','修图分钟','重试次数','实付元','通过均价元','退回原因','本地样本编号']]))
def table(raw):
    if raw.startswith(b'PK'):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(i.file_size for i in z.infolist())>30000000: raise ValueError('表格太大')
        ws=load_workbook(io.BytesIO(raw),read_only=True,data_only=True).active
        rows=ws.iter_rows(max_row=min(ws.max_row or 1001,1001),max_col=len(HEAD),values_only=True)
    else:
        try: s=raw.decode('utf-8-sig')
        except UnicodeError: s=raw.decode('gb18030')
        rows=csv.reader(io.StringIO(s))
    keys=next(rows)
    if '文件名' not in keys: raise ValueError('请使用中文模板，缺少文件名列')
    out=[]
    for row in rows:
        rec={k:str(v).strip() for k,v in zip(keys,row) if v is not None and str(v).strip()}
        if rec: out.append(dict(name=rec.get('文件名',''),view=rec.get('视角','正面'),card={k:rec[v] for k,v in FIELDS.items() if v in rec}))
    return out[:1000]
if __name__=='__main__': examples()
