"""Offline CPU fixtures. No remote calls or identifiable factory data."""
import os,sys,unittest,uuid,io,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ['LAMP_DATA']='.test-suite/'+uuid.uuid4().hex
from server import *

def fixture(kind='八头吊灯',n=8,color='#b48952',busy=False):
    im=Image.new('RGBA',(600,420))
    d=ImageDraw.Draw(im)
    if kind=='壁灯':
        d.rectangle((235,140,280,330),fill=color)
        d.arc((252,155,445,260),180,360,fill=color,width=9)
        d.ellipse((361,169,477,285),fill='#eee0c4')
    elif kind=='吸顶灯':
        d.ellipse((132,87,468,190),fill=color)
        d.ellipse((135,97,465,197),fill='ivory')
    elif kind in ('烛台','花架','路引'):
        d.rectangle((237,390,363,405),fill=color)
        for x in ([253,347] if kind=='花架' else [300]):
            d.line((x,86,x,391),fill=color,width=4)
        if kind=='花架':
            d.rectangle((229,72,371,88),outline=color,width=5)
        elif kind=='烛台':
            for x in [220,300,380]:
                d.line((300,250,x,145,x,105),fill=color,width=5)
                d.rectangle((x-8,40,x+8,108),fill='ivory',outline=color)
        else:d.ellipse((245,23,355,122),fill='#ded0a6')
    else:
        d.rectangle((258,19,342,35),fill=color)
        d.line((275,34,175,182),fill=color,width=2)
        d.line((325,34,425,182),fill=color,width=2)
        d.rectangle((48,181,552,193),fill=color)
        if kind!='线性吊灯':
            for x in range(71,71+n*64,64):
                d.line((x,190,x,245),fill=color,width=4)
                d.ellipse((x-22,230,x+22,270),fill=(221,218,201,108 if kind=='透明玻璃灯' else 255))
    if busy:
        bg=Image.new('RGB',im.size,'#cccac7')
        for i in range(0,640,11):ImageDraw.Draw(bg).line((i,0,i-15,430),fill='#b2b6c0',width=3)
        bg.paste(im,mask=im);im=bg
    b=io.BytesIO();im.save(b,'PNG');return b.getvalue()
def project(i=1,kind='八头吊灯',n=8):
    p=create(ingest(fixture(kind,n))|dict(view='正面',name='测试.png'),dict(sku='LY-'+str(i),name='双色可调节法式客厅多头全铜灯具特别长的中文品名排版测试',variant='800',diameter=800,english='Pendant',temp='三档可选'))
    im=read(p['sources'][0]['file'])
    set_master(p,master(im,segment(im)),{})
    accept_master(p)
    return p
class Studio(unittest.TestCase):
    def test_category_placement(self):
        self.assertEqual(classify({'name':'婚庆吊灯配套路引','category':'路引'}),'路引')
        for k,anchor in [('壁灯','壁装'),('吊灯','顶装'),('婚庆吊灯','顶装'),('烛台','台面'),('花架','落地'),('路引','落地')]:
            p=project('类别'+k,k)
            c={'category':k}
            i=TYPES[classify(c)]['scenes'][0]
            opt=plan(c,i,PRESETS[i])
            self.assertEqual(anchor,opt['anchor'])
            if k=='路引':opt['pairs']=3
            ans=scene(current(p),opt)
            x,y,w,h=ans['bounds']
            self.assertTrue(x>=0 and y>=0 and x+w<=1080 and y+h<=1350)
            if anchor in ('台面','落地'):self.assertAlmostEqual(y+h,1350*opt['y']/100,delta=1)
            if k=='路引':
                self.assertEqual(6,len(ans['instances']))
                self.assertLess(ans['instances'][0][2],ans['instances'][-1][2])
            print(k,PRESETS[i]['name'],anchor,ans['bounds'],len(ans['instances']))
    def test_photo_and_interactive(self):
        im=room(0)
        lamp=Image.open(ROOT/'web/lamp.png').resize((280,188))
        im.paste(lamp,(165,40),lamp)
        f=save(im)
        old=read(select_old(im,f,[140,21,356,238],5))
        self.assertTrue(old.getbbox() and old.getbbox()[1]>0)
        m,bad=smart_masks(im,f,segment(im.convert('RGBA')),[[304,120,1],[12,15,0]],[140,21,356,238],True)
        self.assertTrue(m[0][1].getbbox())
        self.assertEqual(m[0][1].getpixel((12,15)),0)
        p=project('phone-free')
        result=scene(current(p),dict(room=f,ratio='原幅',x=50,y=8,size=46))
        self.assertEqual(read(result['file']).size,im.size)
        self.assertIn('direction',analyze_space(im,'顶装'))
        storyboard=movie(p,{'seconds':6},lambda _:None,True)
        self.assertEqual(len(storyboard['shots']),3)
        self.assertEqual(len(storyboard['shots'][0]['pictures']),2)
    def test_recycle(self):
        p=project('recycle')
        a,b=p['assets']
        for x in (a,b):review(p,dict(aid=x['id'],decision='通过',required=True))
        archive=path(package(p)['file'])
        before=archive.read_bytes()
        req=dict(id=p['id'],rev=p['rev'],aid=a['id'])
        p=recycle(req)
        with self.assertRaises(ValueError):recycle(req)
        with zipfile.ZipFile(path(package(p,False)['file'])) as z:
            self.assertFalse(any(a['title'] in s for s in z.namelist()))
        self.assertEqual(before,archive.read_bytes())
        newer=asset(p,a['kind'],a['title'],dict(file=a['file']),{})
        self.assertGreater(newer['version'],a['version'])
        change(p,p['card']|dict(color='白色'))
        p=recycle(dict(req,rev=p['rev']),True)
        old=item(p['assets'],a['id'])
        self.assertEqual(old['state'],'旧版')
        self.assertFalse(old['selected'] or old['required'])
        j=enqueue(p['id'],'batch',{})
        whole=dict(id=p['id'],rev=p['rev'])
        with self.assertRaises(ValueError):recycle(whole)
        control(j['id'],'取消')
        recycle(whole)
        with self.assertRaises(ValueError):get(p['id'])
        with self.assertRaises(ValueError):control(j['id'],'继续')
        recycle(dict(whole,rev=get(p['id'],'trash')['rev']),True)
        self.assertEqual(get(p['id'])['archives'],p['archives'])
    def test_fixtures(self):
        for k in ['复杂背景细吊线','八头吊灯','透明玻璃灯','线性吊灯','吸顶灯','壁灯']:
            im=Image.open(io.BytesIO(fixture(k,busy=k.startswith('复杂')))).convert('RGBA')
            alpha=segment(im)
            self.assertIsNotNone(alpha.getbbox())
            if k.startswith('复杂'):
                self.assertGreater(alpha.getbbox()[0],30)
                self.assertGreater(alpha.getpixel((225,108)),90)
            if not k.startswith('复杂'):self.assertTrue(np.array_equal(alpha,im.getchannel('A')))
            print(k,alpha.getbbox())
    def test_model_and_presets(self):
        lamp=Image.open(ROOT/'web/lamp.png').resize((400,265))
        background=room(0)
        background.paste(lamp,(110,20),lamp)
        alpha=segment(background.convert('RGBA'),engine='U²-Net')
        self.assertGreater(np.mean(np.array(alpha)>127),.01)
        self.assertLess(np.mean(np.array(alpha)>127),.7)
        p=project('presets')
        for i,q in enumerate(PRESETS):
            a=scene(current(p),dict(q,preset=i,anchor={5:'壁装',6:'落地'}.get(i,'顶装'),ratio='4:5'))
            self.assertEqual(read(a['file']).size,(1080,1350))
    def test_cloud_recovery_no_charge(self):
        # Simulate loss after an accepted request. Only the original task may be queried.
        from unittest.mock import patch
        p=project('disconnect')
        j=put('job',dict(id=uid(),pid=p['id'],state='处理中',intent=True,remote='mock-accepted',token='lost',mode='cloud',opt=dict(cloud='空景',preset=0),version=p['rev']))
        recover()
        self.assertEqual(get(j['id'],'job')['state'],'排队中')
        with patch('cloud.api',side_effect=TimeoutError) as fake:
            with self.assertRaises(TimeoutError): remote(p,j,lambda *args,**kwargs:None)
            fake.assert_called_once_with('/api/v1/tasks/mock-accepted')
    def test_clip_lengths(self):
        p=project('movie')
        for duration,ratio in [(6,'9:16'),(10,'16:9'),(15,'1:1')]:
            info=movie(p,dict(seconds=duration,ratio=ratio,brand=True),lambda t:None)
            self.assertEqual(info['duration'],duration)
            self.assertFalse(info['hardFail'])
            print('H.264',info['dimensions'],info['duration'],info['fps'],info['issues'])
    def test_archive(self):
        p=project('test')
        old=p['assets'][0]
        review(p,dict(aid=old['id'],required=True))
        with self.assertRaises(ValueError):package(p)
        for reason,raw in [('少一个灯头',fixture(n=7)),('换错色',fixture(color='red')),('悬空',fixture()),('残留旧灯',fixture())]:
            f=ingest(raw)['file']
            if reason in ['悬空','残留旧灯']:
                roomim=room(0)
                lampim=read(f).resize((260,182))
                roomim.paste(lampim,(140,190),lampim)
                if reason=='残留旧灯':roomim.paste(lampim,(260,0),lampim)
                f=save(roomim)
            a=asset(p,'场景',reason,dict(file=f),{})
            review(p,dict(aid=a['id'],decision='退回',reason=reason))
            with self.assertRaises(ValueError):review(p,dict(aid=a['id'],selected=True))
        review(p,dict(aid=old['id'],decision='通过'))
        pkg=path(package(p)['file'])
        with zipfile.ZipFile(pkg) as z:
            self.assertIsNone(z.testzip());self.assertEqual(len(z.namelist()),3)
            self.assertNotIn('功率',z.read('产品资料.csv').decode('utf8'))
        a=asset(p,'套图','尺寸图',dict(file=old['file']),{})
        change(p,p['card']|dict(diameter=600))
        self.assertEqual(a['state'],'旧版')
        self.assertEqual(old['state'],'通过')
        m=current(p)
        set_master(p,{k:m[k] for k in ['file','mask','glow','edge','white','box','warnings']},{})
        self.assertFalse(old['selected'])
        self.assertTrue(pkg.exists())
        self.assertEqual(get(p['id'])['archives'][0]['card']['diameter'],'800')
    def test_swap(self):
        orig=room(1);w,h=orig.size;erase=Image.new('L',orig.size);prot=erase.copy()
        ImageDraw.Draw(erase).rectangle((202,91,246,160),fill=255)
        ImageDraw.Draw(prot).rectangle((290,0,310,h),fill=255)
        opts=dict(room=save(orig),erase=save(erase),protect=save(prot),x=50,y=7,size=55)
        for i in range(2):
            p=project('swap'+str(i),'线性吊灯' if i else '八头吊灯')
            a=scene(current(p),opts,True)
            maskarr=np.asarray(read(a['zone'],'L'))==0
            out=np.asarray(read(a['file'],'RGB'))
            self.assertTrue(np.array_equal(out[maskarr],np.asarray(orig)[maskarr]))
            self.assertTrue(np.array_equal(out[:,290:311],np.asarray(orig)[:,290:311]))
            self.assertGreater(np.count_nonzero(~maskarr),500)
            self.assertEqual(a['protectedDiff'],0)
        with self.assertRaises(ValueError):scene(current(p),opts|dict(x=0),True)
    def test_layout(self):
        p=project('layout')
        for i in range(3):
            for lang in ('CN','EN'):
                pages,skip=cards(p,dict(template=i,lang=lang,width=800,long=True))
                self.assertTrue(any('亮灯' in m for m in skip))
                for title,info in pages:
                    im=read(info['file'],'RGB')
                    self.assertGreater(np.asarray(im).std(),1)
                    if title in ('尺寸图','规格表'):print(title,lang,i,info['file'])
    def test_batch(self):
        self.assertEqual(table((ROOT/'examples/批量导入.xlsx').read_bytes()),table((ROOT/'examples/批量导入.csv').read_bytes()))
        with self.assertRaises(Exception):ingest(b'broken')
        ids=[]
        for i in range(30):
            p=project('batch'+str(i));ids.append(p['id'])
            j=enqueue(p['id'],'batch',dict(steps=['场景'],x=50 if i!=5 else 0,y=6,size=40,ratio='1:1'))
            if i==0:control(j['id'],'暂停');control(j['id'],'继续')
            if i==1:control(j['id'],'取消');control(j['id'],'继续')
            j=get(j['id'],'job');j['state']='处理中';put('job',j)
            if i==5:
                with self.assertRaises(ValueError):runjob(j)
                j['opt']['x']=50;put('job',j)
            runjob(j);runjob(get(j['id'],'job'))
            p=get(p['id'])
            self.assertEqual(len(p['assets']),3)
            review(p,dict(aid=p['assets'][2]['id'],decision='通过'))
            j=get(j['id'],'job');j['state']='已完成';put('job',j)
        dup=project('batch1')
        with self.assertRaises(ValueError):package(get(ids[1]))
        change(dup,dup['card']|dict(variant='600'))
        with zipfile.ZipFile(path(bulk(ids)['file'])) as z:
            self.assertEqual(len([n for n in z.namelist() if n.endswith('.png')]),30)
            self.assertIsNone(z.testzip())
        j=put('job',dict(id=uid(),state='处理中',intent=True,token='offline',mode='cloud'))
        recover()
        self.assertEqual(get(j['id'],'job')['state'],'暂停')
        with self.assertRaises(ValueError):control(j['id'],'继续')
        self.assertEqual(enqueue(ids[0],'cloud',{},'offline')['id'],j['id'])
        print('30 local renders + retry + archive + ambiguous intent PASS')
    def test_browser_package(self):
        pkg=ROOT/'.testui/pack.zip'
        if not pkg.exists():self.skipTest('run browser.cjs first')
        with zipfile.ZipFile(pkg) as z:
            print(z.namelist())
            self.assertIsNone(z.testzip())
            self.assertEqual(len(z.namelist()),3)
            self.assertEqual(len([s for s in z.namelist() if '胡桃木餐厅' in s]),1)
if __name__=='__main__':
    print(DATA);unittest.main(verbosity=2)
