"""Editable PowerPoint illustrations. Run after render_bay.py, then export with LibreOffice."""
import math
from pathlib import Path
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE as Shape,MSO_CONNECTOR as Connector
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.dml.color import RGBColor
from pptx.oxml.xmlchemy import OxmlElement

HERE=Path(__file__).resolve().parent
INK='192F43'; SEA='006E67'; RED='AC4228'; W='FFFFFF'
MIST='DFF1EC'; ROSE='FBEBE3'; LIGHT='EDF2F5'; RULE='ABBBC3'; MUTED='475B6B'
WIDTH=372*72/72.27
def start(h):
    global doc,slide,height
    height=h
    doc=Presentation()
    doc.slide_width=Pt(WIDTH);doc.slide_height=Pt(h)
    slide=doc.slides.add_slide(doc.slide_layouts[6])
    doc.core_properties.author='Zixi Wang and Weimin Wu'
    doc.core_properties.comments=''
def rgb(v):return RGBColor.from_string(v)
def rgba(obj,c):
    obj.solid();obj.fore_color.rgb=rgb(c)
def shape(x,y,w,h,fill=W,edge=None,lw=.7,kind=Shape.RECTANGLE):
    o=slide.shapes.add_shape(kind,Pt(x),Pt(y),Pt(w),Pt(h))
    rgba(o.fill,fill) if fill else o.fill.background()
    if edge:o.line.color.rgb=rgb(edge);o.line.width=Pt(lw)
    else:o.line.fill.background()
    o.shadow.inherit=False

    return o
def txt(x,y,w,s,fs=8.4,c=INK,b=False,align='c',mathtext=False):
    h=fs*1.52
    o=slide.shapes.add_textbox(Pt(x),Pt(y-h/2),Pt(w),Pt(h))
    tf=o.text_frame;tf.word_wrap=False;tf.auto_size=MSO_AUTO_SIZE.NONE
    tf.margin_left=tf.margin_right=tf.margin_top=tf.margin_bottom=Pt(0)
    tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    p=tf.paragraphs[0];p.alignment={'l':PP_ALIGN.LEFT,'r':PP_ALIGN.RIGHT,'c':PP_ALIGN.CENTER}[align]
    p.space_before=p.space_after=Pt(0);p.line_spacing=Pt(fs*1.18)
    for k,part in enumerate(s.split('_')):
        r=p.add_run();r.text=part
        r.font.name='Times New Roman'
        r.font.size=Pt(fs*(1.005 if k%2 else 1));r.font.bold=b;r.font.italic=mathtext
        r.font.color.rgb=rgb(c)
        if k%2:r._r.get_or_add_rPr().set('baseline','-21000')
    return o
def line(x,y,x2,y2,col=INK,sw=.85,arr=False,dash=False):
    a=slide.shapes.add_connector(Connector.STRAIGHT,*map(Pt,[x,y,x2,y2]))
    a.line.color.rgb=rgb(col);a.line.width=Pt(sw)
    ln=a._element.spPr.get_or_add_ln()
    if dash:
        el=OxmlElement('a:prstDash');el.set('val','dash');ln.append(el)
    if arr:
        el=OxmlElement('a:tailEnd');el.set('type','triangle');el.set('w','med');el.set('len','med');ln.append(el)
def link(path,col=INK,thick=.9,arrow=True):
    for k,(a,b) in enumerate(zip(path,path[1:])):
        line(*a,*b,col,thick,arrow and k==len(path)-2)
def edge(a,b,col=INK,r=10,sw=.9):
    x,y=a;u,v=b;d=math.hypot(u-x,v-y);dx,dy=(u-x)/d,(v-y)/d
    line(x+dx*r,y+dy*r,u-dx*(r+.65),v-dy*(r+.65),col,sw,True)
def node(pt,key,col=INK,fill=W,r=10):
    x,y=pt
    shape(x-r,y-r,r*2,r*2,fill,col,.95,Shape.OVAL)
    txt(x-r,y-.25,2*r,key,11 if '_' in key else 9,col,False,'c','_' in key)
def save(name):
    for s in slide.shapes:
        for ref in s._element.xpath('.//a:effectRef'):
            ref.set('idx','0')
        assert s.left>=-10 and s.top>=-10 and s.left+s.width<=doc.slide_width+12 and s.top+s.height<=doc.slide_height+12, (name,s.name)
    doc.save(HERE/(name+'.pptx'))

def residence():
    start(225)
    for x,key,title in [(1,'before','(a)  Original order'),(190,'after','(b)  After contraction')]:
        txt(x+1,7,178,title,9,INK,True,'l')
        slide.shapes.add_picture(str(HERE/'bay'/(key+'.png')),Pt(x),Pt(15),width=Pt(179))
    line(1,113,369,113,RULE,.6)
    txt(2,123,175,'(c)  Event positions',9,INK,True,'l')
    txt(170,123,198,'Bar = residence of I',8.1,SEA,False,'r')
    x=lambda t:81+54.2*(t-1)
    for t in range(1,7):
        for y1,y2 in [(144,157),(171,184),(198,210)]:line(x(t),y1,x(t),y2,RULE,.6,False,True)
        txt(x(t)-11,217,22,str(t),8.4,MUTED)
    for j,(key,lo,hi) in enumerate([('Original',2,5),('Retimed',3.22,3.78),('Swapped',2,5)]):
        y=144+27*j
        txt(2,y,65,key,8.5,INK,True,'l')
        line(x(1),y,x(6),y,RULE,.58)
        if j<2:
            shape(x(lo),y-2.1,x(hi)-x(lo),4.2,SEA)
            for t in (lo,hi):line(x(t),y-4,x(t),y+4,SEA,1.6)
        else:
            line(x(3),y,x(4),y,RED,1.15,False,True)
            txt(x(3)+7,y,40,'×',12,RED,True)
            for t in (lo,hi):line(x(t),y-4,x(t),y+4,SEA,1.5)
        for t,key in [(1,'s_P'),(3,'s_T' if j==2 else 'c_P'),(4,'c_P' if j==2 else 's_T'),(6,'c_T')]:
            c=RED if j==2 and t in (3,4) else INK
            shape(x(t)-2.3,y-2.3,4.6,4.6,c,None,kind=Shape.OVAL)
            txt(x(t)-12,y-9,24,key,10.7,c,False,'c',True)
        if j==0:
            for t,k in [(lo,'s_I'),(hi,'c_I')]:txt(x(t)-11,y-9,22,k,10.7,SEA,False,'c',True)
    save('fig01_residence')

def support():
    start(158)
    txt(2,8,177,'(a)  Either supporter suffices',9,INK,True,'l')
    txt(197,8,172,'(b)  Neither order works',9,INK,True,'l')
    line(186,2,186,156,RULE,.6)
    for j,owner in enumerate('PIT'):
        y=34+34*j
        c=SEA if j==1 else INK
        for x,op in [(49,'s'),(137,'c')]:node((x,y),op+'_'+owner,c,MIST if j==1 else W)
        edge((49,y),(137,y),c)
    for x,y in [(137,34),(49,68)]:edge((x,y),(x,y+34),SEA,10,1.12)
    for x,dx in [(49,-1),(137,1)]:
        a=x+dx*10;z=x+dx*31
        link([(a,34),(z,34),(z,102),(a,102)],MUTED)
    txt(0,126,184,'Select P or T with I',8.5,SEA,True)
    txt(0,144,184,'x_I_ ≤ x_P_ + x_T',12,INK,False,'c',True)
    for y,k in [(42,'i'),(94,'j')]:
        for x,op in [(237,'s'),(328,'c')]:node((x,y),op+'_'+k)
        edge((237,y),(328,y))
    edge((237,42),(328,94),RED,10,1.25)
    edge((237,94),(328,42),RED,10,1.25)
    txt(194,126,175,'Select at most one',8.5,RED,True)
    txt(194,144,175,'x_i_ + x_j_ ≤ 1',12,INK,False,'c',True)
    save('fig02_support')

def repair():
    start(166)
    for k,(title,sub,count) in enumerate([('A alone','4 need not precede 2','28 / 30'),('B alone','0 need not precede 5','28 / 30'),('A and B','A precedes B','30 / 30')]):
        x=61.1+124*k
        if k:line(x-62,1,x-62,164,RULE,.5)
        txt(x-58,8,116,'('+chr(97+k)+')  '+title,9,INK,True)
        pts=[(x-32,36),(x-32,92),(x+32,36),(x+32,92),(x,64),(x,119)]
        for side in (0,1):
            if k in (side,2):
                q=x-32+64*side
                shape(q-15,20,30,88,MIST,SEA,.7)
        for i,j in [(0,2),(1,5),(3,5),(4,1),(4,3)]:
            edge(pts[i],pts[j],(SEA if k==2 else RED) if i==0 else MUTED,8.8,1.2 if i==0 else .86)
        for v,pt in enumerate(pts):
            selected=(v<4 and (v//2==k or k==2))
            node(pt,str(v),SEA if selected else INK,W,8.8)
        txt(x-59,139,118,sub,8.05)
        txt(x-58,156,116,count,9.6,SEA if k==2 else RED,True)
    save('fig05_repair')

def decision():
    start(235)
    def box(x,y,w,t,col=INK,fill=LIGHT):
        shape(x,y,w,22,fill,col,.67)
        txt(x,y+11,w,t,8.15,col,True)
    txt(2,8,190,'(a)  One shared deadline',9,INK,True,'l')
    box(4,22,165,'Screen original order (1.5 s)')
    link([(169,33),(218,33)],RED)
    txt(170,25,48,'excess',8,RED)
    box(219,22,146,'NO by area',RED,ROSE)
    link([(86,44),(86,61)])
    box(4,62,165,'Select whole and partial blocks')
    link([(86,84),(86,101)])
    box(4,102,165,'Probe if q ≥ 10 (up to 2 s)',SEA,MIST)
    link([(34,124),(34,134)],MUTED,.8,False)
    link([(34,148),(34,159)],MUTED,.8,True)
    link([(86,124),(86,159)])
    txt(90,140,84,'NO or undecided',8.0,INK,False,'l')
    txt(6,140,67,'Skipped',8.0,MUTED)
    link([(169,113),(196,113),(196,65),(218,65)],SEA)
    txt(170,103,23,'YES',8,SEA)
    box(219,54,146,'YES after replay',SEA,MIST)
    box(4,160,165,'Solve without commitments')
    link([(86,182),(86,198)])
    txt(1,207,180,'Replayed YES, proven NO',8.4,INK,True)
    txt(1,222,180,'or UNKNOWN at the deadline',8.4,INK,True)
    line(208,91,208,232,RULE,.65)
    txt(218,100,150,'(b)  Handoff, 40 owners',9,INK,True,'l')
    txt(218,117,150,'Seed 2, CP-SAT, q = 28',8.25,MUTED,False,'l')
    for j,(name,result,c) in enumerate([('Probe','NO',RED),('Original model','YES',SEA),('Replay','Passed',SEA)]):
        y=142+j*21
        txt(218,y,89,name,8.3,INK,False,'l')
        txt(304,y,60,result,8.5,c,True,'r')
        line(218,y+10,364,y+10,RULE,.45)
    txt(218,208,146,'All three runs followed',8.4,INK,False,'l')
    txt(218,221,146,'the same path.',8.4,INK,False,'l')
    save('fig06_decision')

if __name__=='__main__':
    residence();support();repair();decision()
