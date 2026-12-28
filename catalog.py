"""One installation vocabulary shared by imports, manual editing and workers."""
import re
def profile(anchor,scenes,cut,check,thin=False,lit=36):
    return dict(anchor=anchor,scenes=scenes,cut=cut,check=check,thin=thin,light=lit)
TYPES={
'通用':profile('顶装',[0,1,2],'框住一件产品，检查接触物与背景','先选品类或手动指定安装面'),
'吊灯':profile('顶装',[0,1,2],'包括吊线和顶盘，排除手指、吊架','检查顶盘贴顶、吊线连续与灯头数量',True),
'水晶吊灯':profile('顶装',[1,8,7],'保留晶串、链节和高光，检查镂空','核对水晶串、吊高与顶部连接',True),
'线性吊灯':profile('顶装',[0,3,7],'保留两端细线与灯带转角','检查吊线是否齐全、灯体与桌面是否平行',True),
'玻璃吊灯':profile('顶装',[2,0,3],'点玻璃边与灯罩，排除手指。透过玻璃可见的旧背景须人工处理','检查玻璃透射、反光、吊线与顶盘',True),
'壁灯':profile('壁装',[5,11,1],'沿背板和灯臂选取，排除墙上投影','把背板中心对准墙面安装点，检查墙板与投影'),
'吸顶灯':profile('顶装',[4,2,7],'保留薄底盘，不带天花线条','底盘贴顶，不留悬空间隙'),
'风扇灯':profile('顶装',[7,4,1],'保留每片扇叶与叶缘，排除天花背景','核对扇叶数与周围净空',True),
'台灯':profile('台面',[10,0,3],'包含底座和开关，分清电线与支架','对齐台面，保留底座接触阴影'),
'落地灯':profile('落地',[7,1,2],'从灯罩到地脚完整框选，检查细杆','检查地脚与地板接触、家具遮挡',True),
'庭院灯':profile('落地',[6,11,9],'检查地脚、立柱和镂空，排除树枝','地脚落在硬地上，检查前景植物遮挡',True),
'婚庆吊灯':profile('顶装',[8,1,7],'同时覆盖吊点、链条、水晶串和分叉灯臂','核对悬挂点、串数、宴会厅净高和中轴线',True),
'烛台':profile('台面',[10,3,0],'保留灯芯、烛杯、弯臂和底座，去除托手','核对杯数、底座与桌面接触。不会自动添加火焰',True,0),
'花架':profile('落地',[11,9,8],'沿外框保留细杆和脚架，逐个查看孔洞','检查每个落脚点及框内透景，花材需有真实参考',True,0),
'路引':profile('落地',[9,11,8],'框选一支完整路引，包含顶部装饰、细杆和脚座','确认沿通道边线落地，远处应等比缩小',True,0),
'木艺灯':profile('顶装',[3,0,2],'核对木架榫接、纹理、灯罩开孔','确认吊挂连接及木纹方向',True),
'艺术灯':profile('顶装',[7,1,8],'检查异形轮廓、转角和负空间','核对安装方向和主体比例',True)
}
def classify(c):
    if c.get('category') in TYPES:return c['category']
    text=' '.join(c.get(k,'') for k in ['category','name','series','material'])
    for k in ['婚庆吊灯','路引','花架','烛台','壁灯','吸顶灯','风扇灯','庭院灯','台灯','落地灯','线性吊灯','玻璃吊灯','水晶吊灯','木艺灯','艺术灯','吊灯']:
        if k in text:return k
    for rule,k in [('壁装|床头','壁灯'),('婚庆|宴会','婚庆吊灯'),('玻璃|花瓣','玻璃吊灯'),('线性|餐吊','线性吊灯'),('水晶|黄铜','水晶吊灯'),('木|中式','木艺灯'),('风扇','风扇灯'),('庭院','庭院灯')]:
        if re.search(rule,text):return k
    return '通用'

def plan(c,i,preset,ratio='4:5'):
    k=classify(c)
    spec=TYPES[k]
    a=c.get('anchor') or spec['anchor']
    x,y,size=(preset[n] for n in ('x','y','size'))
    if a=='壁装':
        x,y,size={5:(24,35,17),11:(52,40,21),1:(72,40,15)}.get(i,(50,42,19))
    if a=='台面':
        x,y,size=50,{0:74,3:72,10:71}.get(i,70),23
    if a=='落地':
        x,y,size=({9:22,11:50,8:50,7:18,1:20,2:18}.get(i,44),86,18)
        if k=='花架':size=26
        if k=='路引':size=12
    if a=='顶装' and y>25:y=8
    measure=c.get('diameter') or c.get('width') or c.get('length')
    if measure:size=max(3,min(88,round(float(measure)*100/preset['mm'])))
    return dict(x=x,y=y,size=size,preset=i,anchor=a,light=spec['light'],ratio=ratio,category=k)
