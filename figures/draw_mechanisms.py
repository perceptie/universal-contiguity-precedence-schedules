"""Generate nine one-slide, native PowerPoint figures at their printed sizes.

Use --data-root to point to the artifact root (spatial/ and verify_short_witnesses.py). The two
raster images on the first slide are the local outputs of render_yard.py.
"""
import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path

from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.dml.color import RGBColor

HERE = Path(__file__).resolve().parent
WIDTH = 372 * 72 / 72.27
INK, GRAY, RULE, PALE = '19283E','485C70','B9C6D4','E7EDF4'
BLUE, LIGHT, SEA, AQUA = '165FC0','E0EDFF','007D6C','DEF4EB'
OCHRE, PEACH, VIOLET, W = 'B54B12','FCE3CF','6845A6','FFFFFF'
rgb = RGBColor.from_string


def make(height, title):
    p = Presentation()
    p.slide_width = Pt(WIDTH)
    p.slide_height = Pt(height)
    p.core_properties.author = "Zixi Wang and Weimin Wu"
    p.core_properties.title = title
    p.core_properties.last_modified_by = p.core_properties.author
    p.core_properties.comments = ''
    root = p.slides.add_slide(p.slide_layouts[6]).shapes
    return p, root


def save(p, target):
    # Neutralize automatic theme effects, including on grouped native paths.
    for obj in p.slides[0].shapes:
        for ref in obj._element.xpath('.//a:effectRef'):
            ref.set('idx','0')
        if not (-20 <= obj.left and obj.left+obj.width <= p.slide_width+20
                and -20 <= obj.top and obj.top+obj.height <= p.slide_height+20):
            raise ValueError(f'{target.name} object outside slide: {obj.name} {obj.left.pt}, {obj.top.pt}, {obj.width.pt}, {obj.height.pt}')
    p.save(target)


def group(root, name):
    g = root.add_group_shape()
    g.name = name
    return g.shapes


def fill(ob, color):
    if color:
        ob.fill.solid()
        ob.fill.fore_color.rgb = rgb(color)
    else:
        ob.fill.background()
    ob.shadow.inherit = False
    return ob


def border(ob, color=None, w=.7, dash=False):
    if color:
        ob.line.width = Pt(w)
        ob.line.color.rgb = rgb(color)
        if dash:
            ob.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    else:
        ob.line.fill.background()
    return ob


def box(g, x,y,w,h, color, edge=None, lw=.65, r=False, dash=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if r else MSO_SHAPE.RECTANGLE
    ob = g.add_shape(kind, Pt(x),Pt(y),Pt(w),Pt(h))
    if r:
        ob.adjustments[0]=.4 if r is True else r
    return border(fill(ob,color),edge,lw,dash)


def disk(g,x,y,r,color,edge=None,lw=.8):
    ob = g.add_shape(MSO_SHAPE.OVAL,Pt(x-r),Pt(y-r),Pt(2*r),Pt(2*r))
    return border(fill(ob,color),edge,lw)


def path(g, points, color, edge=None, lw=.6):
    a,b = points[0]
    scale = 127.0
    p = g.build_freeform(round(100*a),round(100*b),scale=scale)
    p.add_line_segments([(round(x*100),round(y*100)) for x,y in points[1:]],close=True)
    return border(fill(p.convert_to_shape(),color),edge,lw)


def line(g,x,y,u,v,c=GRAY,lw=.75,dash=False):
    ob = g.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x),Pt(y),Pt(u),Pt(v))
    ob.shadow.inherit = False
    return border(ob,c,lw,dash)


def label(g,x,y,txt,w=42,sz=8.8,c=INK,b=False,align='c',ital=False):
    """x is the alignment anchor, y is the vertical middle, | denotes a subscript."""
    h = sz*1.38
    left = x - {'c':w/2,'l':0,'r':w}[align]
    ob = g.add_textbox(Pt(left), Pt(y-h/2), Pt(w),Pt(h))
    ob.name = txt.replace('|','_')
    frame = ob.text_frame
    frame.word_wrap = False
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    p=frame.paragraphs[0]
    p.alignment={'l':PP_ALIGN.LEFT,'c':PP_ALIGN.CENTER,'r':PP_ALIGN.RIGHT}[align]
    p.space_before=p.space_after=Pt(0)
    for i,t in enumerate(txt.split('|')):
        run = p.add_run()
        run.text = t
        run.font.name='Arial'
        run.font.size=Pt(sz)
        run.font.italic=ital
        run.font.bold=b
        run.font.color.rgb=rgb(c)
        if i%2:
            run._r.get_or_add_rPr().set('baseline','-18000')
    return ob


def arrow(g,a,b,c=INK,lw=.92,start=0,end=0,head=4.1):
    u,v=a
    x,y=b
    d=math.hypot(x-u,y-v)
    dx,dy=(x-u)/d,(y-v)/d
    x,y=x-dx*end,y-dy*end
    p,q=x-dx*head,y-dy*head
    line(g,u+dx*start,v+dy*start,p+dx*.6,q+dy*.6,c,lw)
    t=.53*head
    path(g,[(p-t*dy,q+t*dx),(x,y),(p+t*dy,q-t*dx)],c)


def vertex(g,xy,txt,r=9,col=INK,bg=W,square=False,sz=9.2):
    x,y=xy
    if square:
        box(g,x-r,y-r,r*2,r*2,bg,col,.9)
    else:
        disk(g,x,y,r,bg,col,.92)
    label(g,x,y-.2,txt,2*r,sz,W if col==bg else INK if square else col,False,'c',len(txt)>1)


def panel(g,x,y,letter,name,w):
    label(g,x,y,'('+letter+')',14,9,INK,True,'l')
    label(g,x+16,y,name,w-16,9,INK,True,'l')


def timeline():
    p,g=make(227, "Contraction of a workpiece in a fixed assembly bay")
    for j, (stem, title) in enumerate([('before','Original'),('after','After contraction')]):
        f = group(g, title)
        x=1.5+188.3*j
        panel(f,x+2,6.5,'ab'[j],title,112)
        label(f,x+174,6.5,'t = 4',32,8.7,GRAY,False,'r',True)
        label(f,x+177,5.5,'+',7,7.7,GRAY)
        f.add_picture(str(HERE/'bay'/(stem+'.png')),Pt(x),Pt(13),width=Pt(179.5))
        if not j:
            label(f,x+57,72.7,'I',11,10.4,W,True,'c',True)
        label(f,x+116.2,76.4,'T',11,9.7,W,True,'c',True)
    panel(g,3.5,114,'c','Retiming',96)
    for x, style, name, w in [(100,'fixed','Fixed',28),(151,'old','Selected',48),
                              (215,'new','Block',33),(273,'bad','No feasible gap',80)]:
        if style=='fixed':
            disk(g,x,114,2.4,INK)
        elif style=='old':
            disk(g,x,114,2.6,None,BLUE,1.0)
        elif style=='new':
            box(g,x-6,111.4,12,5.2,BLUE)
        else:
            for d in (-1,1):
                line(g,x-3,114-3*d,x+3,114+3*d,OCHRE,1.38)
        label(g,x+9,114,name,w,8.4,GRAY,False,'l')
    X=lambda t: 83 + (t-1)*53.5
    for k in range(1,7):
        label(g,X(k),219,str(k),14,8.3,GRAY)
    specs=[('I','sP sI cP sT cI cT',[(3.20,3.80,BLUE,'I')]),
           ('I','sP sI sT cP cI cT',[]),
           ('P, I','sP sI sT cP cI cT',[(2.12,2.43,VIOLET,'P'),(2.57,2.88,BLUE,'I')]),
           ('I, T','sP sI sT cP cI cT',[(4.12,4.43,BLUE,'I'),(4.57,4.88,VIOLET,'T')])]
    for row,(chosen,seq,res) in enumerate(specs):
        y=139+23*row
        f=group(g, 'Order '+str(row+1))
        label(f,4,y-2,('Initial','Swap','Swap','Swap')[row],30,8.45,INK,False,'l')
        label(f,48,y-2,chosen,26,8.9,BLUE,True,'c',True)
        line(f,X(1)-6,y,X(6)+6,y,RULE,.82)
        for t,ev in enumerate(seq.split(),1):
            x=X(t)
            fixed=ev[1] not in chosen
            c=INK if fixed else BLUE if ev[1]=='I' else VIOLET
            disk(f,x,y,2.42,c if fixed else W,c, .82)
            label(f,x,y-9.6,ev[0]+'|'+ev[1],19,9.0,c,False,'c',True)
        if not res:
            for d in (-1,1):
                line(f,X(3.5)-2.8,y-2.8*d,X(3.5)+2.8,y+2.8*d,OCHRE,1.38)
            line(f,X(3)+4,y,X(3.5)-6,y,OCHRE,1.0,True)
            line(f,X(3.5)+6,y,X(4)-4,y,OCHRE,1.0,True)
        for a,b,c,job in res:
            box(f,X(a),y-5.1,X(b)-X(a),10.2,c)
            label(f,X((a+b)/2),y-.1,job,11,8.05,W,True,'c',True)
    save(p,HERE/'fig01_yard.pptx')


def obstruction():
    p,g=make(113,"Last reachable release and fixed conflict")
    panel(g,3.5,7,'a','Last reachable release',192)
    panel(g,221,7,'b','Pair conflict',145)
    for j,(x0,step,owners) in enumerate([(28,72,'PIT'),(254,78,'ij')]):
        f=group(g,'Coverage' if not j else 'Crossed entries')
        pos={k+i:(x0+step*h,31 if k=='c' else 73)
             for h,i in enumerate(owners) for k in 'sc'}
        for o in owners:
            arrow(f,pos['s'+o],pos['c'+o],BLUE if o=='P' else GRAY,1.18,10.2,13.4 if o=='I' else 10.8,4.6)
        if j==0:
            arrow(f,pos['cP'],pos['cI'],BLUE,1.3,10,13.4,5)
            arrow(f,pos['sI'],pos['sT'],GRAY,1.05,10,11,4.5)
            disk(f,*pos['cI'],12.7,W,BLUE,.9)
        else:
            arrow(f,pos['si'],pos['cj'],OCHRE,1.22,10.2,10.8,4.5)
            arrow(f,pos['sj'],pos['ci'],OCHRE,1.22,10.2,10.8,4.5)
        for k,xy in pos.items():
            c=BLUE if k in ('sP','cP','cI') else INK
            vertex(f,xy,k[0]+'|'+k[1],10,c,BLUE if k in ('cP','cI') else W,sz=9.7)
    label(g,99,101,'P  →  I  →  T      x|I| = 0',177,9.7,INK)
    label(g,293,101,'x|i| + x|j| ≤ 1',113,9.7,INK)
    save(p,HERE/'fig02_obstructions.pptx')

def ports():
    p,g=make(137,"A missing same-stage comparison with two or three events")
    panel(g,3,7,'a','Equal stage',79)
    for i,x in enumerate([42,67]):
        label(g,x,37,['c|b','s|z'][i],19,9.6,INK,False,'c',True)
        label(g,14,55+i*24,['c|a','s|b'][i],19,9.6,INK,False,'c',True)
        for j in range(2):
            y=55+j*24
            gap=i>j
            box(g,x-11.8,y-11.4,23.6,22.8,PEACH if gap else LIGHT)
            label(g,x,y,str(int(not gap)),20,10,INK if gap else BLUE,True)
            if gap:
                disk(g,x,y,8.6,None,OCHRE,.84)
    for j,x0 in enumerate([106,236]):
        panel(g,x0-11,7,'bc'[j],['Two events','Private releases'][j],130)
        f=group(g,'Sink extension' if j else 'Two-event order')
        pos={k+o:(x0+48*i,43 if k=='c' else 90)
             for i,o in enumerate('abz') for k in 'sc'}
        for k in ['s','c']:
            y=pos[k+'a'][1]
            sign=1 if k=='s' else -1
            top=y+sign*22
            line(f,x0,y+sign*9,x0,top,GRAY,.8)
            line(f,x0,top,x0+96,top,GRAY,.8)
            arrow(f,(x0+96,top),pos[k+'z'],GRAY,.8,0,9.5,3.7)
        for x,y in [('sa','ca'),('sz','cz'),('ca','cb'),('sb','cb'),('sb','sz')]:
            same=x in ('ca','sb')
            arrow(f,pos[x],pos[y],BLUE if same else GRAY,1.22 if same else .84,9,9.5,4.0)
        for k,pt in pos.items():
            hi=k in ('ca','cb','sb','sz')
            vertex(f,pt,k[0]+'|'+k[1],8.7,BLUE if hi else INK,LIGHT if hi else W)
        if j:
            for o in 'abz':
                x,y=pos['c'+o]
                tip=(x+20,y+23)
                arrow(f,(x,y),tip,SEA,.94,9,12.4,3.7)
                vertex(f,tip,'f|'+o,8.6,SEA,AQUA,True,9.2)
    label(g,WIDTH/2,126,'x|b| ≤ x|a| + x|z',92,10.3,INK)
    save(p,HERE/'fig03_ports.pptx')


def repair():
    p,g=make(115, "Mutual repair on six events")
    for j,x in enumerate((60,185.3,310.6)):
        f=group(g,['A alone','B alone','Joint'][j])
        panel(f,x-50,7,'abc'[j],['A alone','B alone','A and B'][j],101)
        pos={0:(x-38,34),2:(x+38,34),1:(x-38,69),3:(x+38,69),4:(x,47),5:(x,87)}
        for d,c,shade,chosen in ((-1,BLUE,LIGHT,j!=1),(1,SEA,AQUA,j!=0)):
            if chosen:
                box(f,x+38*d-13.5,19.5,27,64,shade,c,.74,True,d==1)
        for a,b in [(0,2),(1,5),(3,5),(4,1),(4,3)]:
            arrow(f,pos[a],pos[b],INK if not a else GRAY,1.22 if not a else .87,8.1,8.6,4.2)
        for k,pt in pos.items():
            c = BLUE if k in (0,1) and j!=1 else SEA if k in (2,3) and j!=0 else INK
            vertex(f,pt,str(k),8.1,c,INK if k in (4,5) else W,False,9.2)
        label(f,x,106,'28 / 30' if j<2 else '30 / 30',60,9.4,SEA if j==2 else INK,True)
    save(p,HERE/'fig06_repair.pptx')


def ribbon(g,x0,y0,x1,y1,h,shade,outline=None):
    def point(t):
        return (x0+(x1-x0)*t, y0+(y1-y0)*(3*t*t-2*t**3))
    top=[point(i/24) for i in range(25)]
    return path(g,top+[(x,y+h) for x,y in top[::-1]],shade,outline,.55)


def flow(spatial):
    # Native (unscaled) comparison set. Each call takes exactly one route.
    src = spatial/'rows/s3'
    counts = Counter()
    for f in sorted(src.glob('*__USN-PrimalDual__CP__1.json')):
        d=json.loads(f.read_bytes())
        if d['regime']=='R4' and not d['case_id'].endswith('_scale1'):
            continue
        assert d['cap_s']==30 and d['regime'] in ('R4','R5')
        route = tuple((step['kind'],step['status']) for step in d.get('stages',[]))
        assert d['status'] == (route[-1][1] if route else d['dual']['status'])
        if d['status']=='YES':
            assert d['audited']
        counts[route]+=1
    area=counts[()]
    probe=counts[(('primal','YES'),)]
    dy,dn=[counts[(('exact',a),)] for a in ('YES','NO')]
    fy,fn=[counts[(('primal','NO'),('exact',a))] for a in ('YES','NO')]
    direct=dn+dy
    back=fn+fy
    trials=probe+back
    total=area+direct+trials
    assert total == sum(counts.values()) == 96
    assert (area,direct,trials,back,fy)==(15,37,44,17,6)
    p,g=make(169,"Routes to a decision on the common CP-SAT layouts")
    scale=1.06
    x0,x1,x2,x3,x4 = 6,72,148,250,326
    def band(x,y,xn,yn,n,c,out=None):
        return ribbon(g,x+3,y,xn,yn,n*scale,c,out)
    def bar(x,y,n,c):
        box(g,x,y,3,n*scale,c)
    def legend(x,y,t,w=72,c=INK):
        label(g,x,y,t,w,8.7,c,True)
    sea='B0DFD3'
    copper='F6CAA7'
    ink='C2D0E1'
    col='CCDCF8'
    sky='8CACDD'
    top=29
    lo=top+area*scale
    dl=38
    pl=99
    cut=80
    fin=128
    q=dl+direct*scale
    band(x0,top,x1,18,area,copper)
    band(x0,lo,x1,42,direct+trials,ink)
    band(x1,18,x4,18,area,copper)
    band(x1,42,x2,dl,direct,ink)
    band(x1,42+direct*scale,x2,pl,trials,col)
    band(x2,dl,x3,dl,direct,ink)
    band(x2,pl,x3,cut+9,back,sky)
    band(x2,pl+back*scale,x4,fin,probe,sea)
    band(x3,dl,x4,39,dn,copper)
    band(x3,dl+dn*scale,x4,54,dy,sea)
    band(x3,cut+9,x4,88,fn,copper)
    band(x3,cut+9+fn*scale,x4,108,fy,'5CC1AA',SEA)
    for x,y,n,c in ((x0,top,total,INK),(x1,18,area,OCHRE),(x1,42,direct+trials,GRAY),
                    (x2,dl,direct,GRAY),(x2,pl,trials,BLUE),(x3,dl,direct,GRAY),
                    (x3,cut+9,back,BLUE),(x4,18,area,OCHRE),(x4,39,dn,OCHRE),
                    (x4,54,dy,SEA),(x4,88,fn,OCHRE),(x4,108,fy,SEA),(x4,fin,probe,SEA)):
        bar(x,y,n,c)
    legend(24,9,'Calls',44)
    legend(97,9,'Area test')
    legend(198,9,'Order choice',74)
    legend(279,9,'Exact model',82)
    legend(347,9,'Result',45)
    legend(37,81,str(total),31)
    legend(118,26,'Area excess',76)
    legend(98,65,str(trials+direct),27)
    legend(193,56,f'Direct   {direct}',76)
    legend(121,105,f'Probe   {trials}',63)
    legend(199,103,f'Fallback   {back}',80)
    legend(215,135,'Probe YES',66)
    for y,n,t,c in [(18,area,'NO',OCHRE),(39,dn,'NO',OCHRE),(54,dy,'YES',SEA),
                    (88,fn,'NO',OCHRE),(108,fy,'YES',SEA),(fin,probe,'YES',SEA)]:
        label(g,333,y+scale*n/2,t,21,8.2,c,True,'l')
        label(g,368,y+scale*n/2,str(n),14,8.7,INK,True,'r')
    save(p,HERE/'fig07_routes.pptx')


def floorplans(spatial):
    stem="e23_fragmented_locked_n6_r0_scale1"
    with gzip.open(spatial/'inputs.json.gz','rt') as f:
        m,=(r['model'] for r in json.load(f) if r['case_id']==stem)
    records=[json.loads(t.read_bytes()) for t in (spatial/'rows/s4a').glob(stem+'*.json')]
    locked={i:(x,y) for i,x,y in m['initial']['active']}
    assert locked == {0:(3,0),1:(8,0)}
    r,=(v for v in records if v['status']=='YES' and v['audited'] and
        v['case_id'].endswith('width+3'))
    live=locked.copy()
    for a in r['witness'][:9]:
        i=int(a['task'].split('.')[0][1:])
        if a['task'].endswith('carry'):
            del live[i]
        elif a['position'] is not None:
            live[i]=tuple(a['position'])
    assert a['task']=='O3.entry0' and live=={**locked,3:(9,0),4:(9,3),5:(9,6)}
    p,g=make(136,"Geometric exclusion and a feasible placement one unit wider")
    unit=11.0
    for j,(x0,width,snapshot) in enumerate(((14,14,locked),(195,15,live))):
        f=group(g,'Floor at width '+str(width))
        top=21
        panel(f,x0-3,7,'ab'[j],f'Width {width}',100)
        if j:
            label(f,x0+15*unit,7,'Step 9',37,8.6,GRAY,False,'r')
        # Coordinates in the witness are relative to the lower left corner.
        def X(i): return x0+i*unit
        def Y(i): return top+(8-i)*unit
        box(f,X(0),top,width*unit,8*unit,'F7F9FB')
        for i in range(1,width):
            line(f,X(i),top,X(i),Y(0),'DCE2EB',.4)
        for k in range(1,8):
            line(f,X(0),Y(k),X(width),Y(k),'DCE2EB',.4)
        for i,(x,y) in sorted(snapshot.items()):
            b=m['blocks'][i]
            w,h=b['width'],b['height']
            c=INK if i in locked else BLUE if i==3 else 'C8DCF4'
            box(f,X(x),Y(y+h),w*unit,h*unit,c,INK if i in locked else BLUE,.68)
            if i in locked:
                for k in range(8):
                    line(f,X(x),Y(k),X(x+1),Y(k+1),'73869F',.64)
                box(f,X(x),Y(4.8),unit,unit*1.6,c)
            label(f,X(x+w/2),Y(y+h/2),str(i),10,9,W if i in locked or i==3 else INK,True)
        box(f,X(0),top,width*unit,8*unit,None,INK,.96)
        if j:
            line(f,X(14),Y(3.2),X(14),Y(8),GRAY,.7,True)
        for a,b in [(0,3),(4,8),(9,width)]:
            c=INK if a!=9 else SEA if j else OCHRE
            yy=Y(0)+7
            for k in (a,b):
                line(f,X(k),yy-3,X(k),yy+3,c,.78)
            line(f,X(a),yy,X(b),yy,c,.78)
            label(f,X((a+b)/2),yy+10,str(b-a),18,9.6,c,True)
    save(p,HERE/'fig11_floor.pptx')


def packing(root):
    """Fig. S3. The displayed sets are the maxima of the actual 156 steps."""
    import csv
    import sys
    sys.path.insert(0, str(root.resolve()))
    import verify_short_witnesses as w
    _, model = w.load_cases(root)
    bays=model["regions"]
    assert bays==[[0,0,6,2],[9,0,3,3]]
    masks=w.reconstruct(model, w.S22)
    counts=w.verify_deletions(masks, [v[2:] for v in bays])
    p,g=make(130,"Six packings for the single-deletion certificates")
    u=9.05
    drawn=[]
    colors={'p':'FBD0B1','q':'B4E6D8','r':'ABCDF5','s':'6CC6B3','t':'578FD8'}
    for i,(long,square) in enumerate(w.LAYOUTS):
        x0=6+i%3*125
        ybase=38.5+46.5*(i//3)
        panel_id='abcdef'[i]
        pool=group(g,'Packing ('+panel_id+')')
        label(pool,x0,ybase-29.6,'('+panel_id+')',18,9.4,INK,True,'l')
        assert counts[w.shape_counts(long+square)] > 0
        for bid,(bx,by,bw,bh) in enumerate(bays):
            x=x0+bx*u
            bay=group(pool, ('Square' if bid else 'Long')+' bay')
            word=(long,square)[bid]
            points=w.WIDE[word] if not bid else [(0,sum(w.SIZE[c][1] for c in word[:j])) for j in range(len(word))]
            w.fits(word,points,(bw,bh))
            for j,(k,(a,b)) in enumerate(zip(word,points)):
                width,height=w.SIZE[k]
                ob=box(bay,x+a*u,ybase-u*(b+height),width*u,height*u,colors[k],INK,.63)
                ob.name=f'{panel_id}.{bid}.{j} {k}'
                drawn.append((panel_id,bid,k,bx+a,by+b,width,height))
            box(bay,x,ybase-bh*u,bw*u,bh*u,None,INK,.94)
            for t in range(1,bw):
                line(bay,x+t*u,ybase+.5,x+t*u,ybase+2.5,GRAY,.57)
            for t in range(1,bh):
                line(bay,x-2.5,ybase-t*u,x-.5,ybase-t*u,GRAY,.57)
    assert len(drawn)==37 and sum(v[-1]*v[-2] for v in drawn)==117
    guide=group(g,'Footprints at shared scale')
    line(guide,3,96.2,367,96.2,RULE,.6)
    for i,(k,(width,height)) in enumerate(w.SIZE.items()):
        x=4+72*i
        y=113
        box(guide,x+(3-width)*u/2,y-u*height/2,u*width,u*height,colors[k],INK,.7)
        label(guide,x+29,y,k,9,9.3,INK,False,'l',True)
        label(guide,x+39,y,f'{width} × {height}',29,8.9,GRAY,False,'l')
    with (HERE/'figS3_packings.csv').open('w',newline='',encoding='utf-8') as fp:
        out=csv.writer(fp,lineterminator='\n')
        out.writerow(('panel','bay','shape','x','y','width','height'))
        out.writerows(drawn)
    save(p,HERE/'figS3_packings.pptx')


def projections():
    """A private prerequisite pair per edge, and the inverse of one fold."""
    p, g = make(147, "From private pairs to a folded cycle")
    def point(cx, i):
        a = (i - 2)*2*math.pi/5
        return (cx+50*math.sin(a), 79-50*math.cos(a))
    def step(a,b,fraction):
        return tuple((1-fraction)*x+fraction*y for x,y in zip(a,b))
    for k,(cx,title) in enumerate(((62,'Private pairs'),(194,'Projection'),(315,'Fold at 2'))):
        f=group(g,title)
        panel(f,(5,135,268)[k],7,'abc'[k],title,104 if k!=2 else 96)
        xy={i:point(cx,i) for i in range(1,6)}
        if k==0:
            for i in xy:
                j=i%5+1
                a,z=step(xy[i],xy[j],.36),step(xy[j],xy[i],.36)
                arrow(f,xy[i],a,BLUE,1,8,5.7,3.5)
                arrow(f,xy[j],z,BLUE,1,8,5.7,3.5)
                line(f,*a,*z,OCHRE,1.6)
                for v,chosen in ((a,i in (1,3,4)),(z,i in (2,5))):
                    x,y=v
                    box(f,x-4,y-4,8,8,BLUE if chosen else W,INK,.9)
                if i==1:
                    for (x,y),s in ((a,'a|1'),(z,'z|1')):
                        label(f,x-7.4,y-10.3,s,15,8.9,INK,False,'c',True)
        elif k==1:
            for i in xy:
                line(f,*xy[i],*xy[i%5+1],OCHRE if i==1 else GRAY,1.85 if i==1 else 1.12)
        else:
            for i,j in [(4,5),(2,4),(2,5)]:
                line(f,*xy[i],*xy[j],GRAY,1.13)
            disk(f,*xy[2],10.75,W,BLUE,.85)
        for i in xy:
            if k==2 and i in (1,3):
                continue
            on = i in (1,3) if k!=2 else i==2
            name = 'p' if k==2 and i==2 else str(i)
            vertex(f,xy[i],name,7.7,BLUE if on else INK,BLUE if on else W,False,9.2)
        label(f,cx,139,['7','5 + 2','5 + 1 + 1'][k],94,9.6,INK,True)
    save(p,HERE/'figA1_projection.pptx')


def height():
    """An implication terminal at height three can be a premise at height four."""
    p,g=make(161,'The effect of a fourth event level')
    for k,start in enumerate((0,193)):
        f=group(g,'Height '+str(k+3))
        panel(f,start+4,7,'ab'[k],'Height '+str(k+3),145)
        xs=[start+i for i in (14,51,88,125,162)]
        chain=[(start+14,32),(start+63,32),(start+112,32),(start+161,32 if k else 55)]
        for i in (0,1):
            arrow(f,chain[i],chain[i+1],GRAY,1.0,9.6,10,3.9)
        if k:
            arrow(f,chain[2],chain[3],BLUE,1.38,9.6,10,3.9)
        else:
            line(f,start+63,41.6,start+63,55,BLUE,1.24)
            arrow(f,(start+63,55),chain[3],BLUE,1.24,0,10,3.9)
        for c,nm in zip(chain,('s|x','c|x','c|b','c|f')):
            hi=nm=='c|f' or nm==('c|b' if k else 'c|x')
            vertex(f,c,nm,9.4,BLUE if hi else GRAY,LIGHT if hi else W,False,9.2)
        line(f,start+4,69,start+173,69,RULE,.6)
        y=113
        for j in (1,3):
            x=xs[j]
            arrow(f,(x,85),(x,y),GRAY,.95,8.3,8.4,3.7)
            arrow(f,(x,y),(xs[j+1],y),GRAY,.95,8.4,8.8,3.7)
            vertex(f,(x,85),'z' if j==1 else 'w',7.8,INK,PALE,True)
        arrow(f,(xs[0],y),(xs[1],y),GRAY,.95,8.3,8.4,3.7)
        if k:
            arrow(f,(xs[2],y),(xs[3],y),BLUE,1.35,8.4,8.4,4.0)
        else:
            line(f,xs[0],y+8,xs[0],y+21,BLUE,1.25)
            line(f,xs[0],y+21,xs[3],y+21,BLUE,1.25)
            arrow(f,(xs[3],y+21),(xs[3],y),BLUE,1.25,0,8.4,3.9)
        for j in (1,3):
            x=xs[j]
            disk(f,x,y,7.6,PEACH,OCHRE,.8)
            line(f,x-3.3,y+3,x,y-3,INK,1.18)
            line(f,x+3.3,y+3,x,y-3,INK,1.18)
        vertex(f,(xs[0],y),'x',7.8,INK,PALE,True)
        for j,txt in ((2,'b'),(4,'f')):
            vertex(f,(xs[j],y),txt,8.4,BLUE,LIGHT)
        label(f,start+88,151,'{x, z, w}' if k else '{x, w}',104,9.8,INK,False,'c',True)
    save(p,HERE/'figB1_height.pptx')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--data-root',type=Path,default=HERE.parent)
    root=cli.parse_args().data_root
    timeline()
    obstruction()
    ports()
    repair()
    flow(root/'spatial')
    floorplans(root/'spatial')
    packing(root)
    projections()
    height()
