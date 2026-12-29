"""Original visual composition curriculum: rendered pairs, editable source and timeline.
No human rating; negative variants encode known measurable flaws, not subjective scores.
"""
from PIL import Image, ImageDraw, ImageFont
import numpy as np, math, json, hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
W,H=720,1280
fontroot=Path('/usr/share/fonts/truetype/dejavu')
def font(n,b=False):
    return ImageFont.truetype(str(fontroot/('DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf')),n)
def gradient(a,b):
    t=np.linspace(0,1,H)[:,None,None]; a=np.array(a);b=np.array(b)
    return Image.fromarray(np.broadcast_to((a+(b-a)*t).astype('uint8'),(H,W,3)).copy())
def text(d,xy,s,n=25,c='#ffffff',b=False):d.text(xy,s,fill=c,font=font(n,b))
def poly(d,pts,c):d.polygon(pts,fill=c)
def line(d,pts,c,w=3):d.line(pts,fill=c,width=w,joint='curve')
def ellipse(d,box,c,o=None,w=1):d.ellipse(box,fill=c,outline=o,width=w)
def rect(d,box,c,r=0):d.rounded_rectangle(box,radius=r,fill=c)
def gear(d,cx,cy,r,teeth,phi,base,bright):
    pts=[]
    for k in range(teeth*4):
        a=2*math.pi*k/(teeth*4)+phi;rr=r if k%4<2 else r*.82
        pts.append((cx+rr*math.cos(a),cy+rr*math.sin(a)))
    poly(d,pts,base);ellipse(d,(cx-r*.68,cy-r*.68,cx+r*.68,cy+r*.68),None,bright,3)
    for k in range(4):
        a=phi+k*math.pi/2; x=cx+r*.48*math.cos(a);y=cy+r*.48*math.sin(a)
        ellipse(d,(x-r*.12,y-r*.12,x+r*.12,y+r*.12),'#071926')
    ellipse(d,(cx-r*.20,cy-r*.20,cx+r*.20,cy+r*.20),'#071926',bright,4)
    line(d,[(cx,cy),(cx+r*.36*math.cos(phi),cy+r*.36*math.sin(phi))],bright,5)
def mechanical(d,q):
    for x in range(50,680,42):line(d,[(x,365),(x,935)],'#163449',1)
    for y in range(365,936,42):line(d,[(50,y),(680,y)],'#163449',1)
    gear(d,240,575,147,12,q*math.pi*1.3,'#dca355','#ffdf9e');gear(d,458,741,200,16,-q*math.pi*.975+.25,'#388ea5','#adeef3')
    if q>.45:
        line(d,[(174,515),(119,455),(85,455)],'#ffdf9e',2);text(d,(70,415),'INPUT',18,'#ffdf9e',True)
        line(d,[(537,800),(600,885),(660,885)],'#adeef3',2);text(d,(535,900),'OUTPUT',18,'#adeef3',True)
def skyline(d,q):
    # cinematic sun and silhouette with perspective foreground
    ellipse(d,(238,380,514,656),'#ec875b')
    for i,(x,y,w) in enumerate([(50,665,55),(120,598,76),(215,720,85),(320,565,66),(415,678,108),(555,610,80)]):
        rect(d,(x,y,x+w,840),'#132331')
        for k in range(3):
            for j in range(4):
                if x+8+19*k<x+w-5:rect(d,(x+8+19*k,y+15+24*j,x+13+19*k,y+21+24*j),'#ba825b')
    poly(d,[(0,955),(275,750),(447,750),(720,950),(720,1280),(0,1280)],'#10252c')
    for i in range(5):
        y=775+i*i*11+q*25;line(d,[(360,y),(360,y+10+i*4)],'#f6c879',3+i)
    # silhouettes form the actual subject
    x=330+int(q*32);ellipse(d,(x-20,676,x+21,717),'#0a1720')
    line(d,[(x,713),(x-12,787),(x-32,838)],'#0a1720',29);line(d,[(x-12,787),(x+31,830)],'#0a1720',22);line(d,[(x,734),(x+32,765)],'#0a1720',14)
def product(d,q):
    for i in range(7):
        r=105+i*35;ellipse(d,(360-r,650-r*.85,360+r,650+r*.85),None,'#274a4c',2)
    ellipse(d,(110,848,610,945),'#101a22');ellipse(d,(165,840,555,907),'#657779')
    x=360+int(18*math.sin(q*math.pi));rect(d,(x-98,438,x+98,828),'#bcdfda',48)
    rect(d,(x-83,462,x+83,818),'#4d8b86',36);rect(d,(x-57,468,x+57,516),'#162c35',13)
    rect(d,(x-57,560,x+57,694),'#eff8dd',18)
    rect(d,(x-50,565,x+50,689),'#96d7b5',14)
    ellipse(d,(x-30,727,x+30,787),'#203948','#eaf8dc',3)
    line(d,[(x-35,455),(x-35,805)],'#e1ffee',3)
    if q>.4:line(d,[(x+95,577),(609,528),(668,528)],'#eff8dd',2);text(d,(527,486),'LATCH',18,'#eff8dd',True)
def nature(d,q):
    # original botanical cutaway; soil cross section + root growth
    rect(d,(50,630,670,945),'#694931',15);rect(d,(50,630,670,647),'#ad8b57',5)
    rng=np.random.default_rng(7)
    for i in range(68):
        x,y=rng.integers(65,655),rng.integers(657,928)
        ellipse(d,(x,y,x+5,y+2),'#aa8358')
    ellipse(d,(329,688,377,738),'#ddad58','#f4d68b',2)
    r=int(105*q);line(d,[(353,729),(350,759),(366,789),(353,789+r)],'#e4cba0',7)
    for j in range(3):
        yy=770+j*35
        if yy<789+r:line(d,[(359,yy),(322 if j%2 else 398,yy+23)],'#c6bb94',3)
    top=650-int(230*q);line(d,[(354,699),(361,650),(348,top)],'#86c65b',10)
    if q>.25:
        poly(d,[(349,top+35),(290,top+1),(244,top+9),(267,top+43),(330,top+48)],'#7ebd67')
        poly(d,[(355,top+60),(408,top+10),(459,top+20),(445,top+58),(390,top+70)],'#b1d87f')
def race(d,q):
    # overhead track, focal car in contrasting orange
    for w,c in [(220,'#334653'),(198,'#172835'),(180,'#5f7780'),(166,'#1b303d')]:
        d.arc((70,375,650,1010),157,360,fill=c,width=w)
    for k in range(180,351,22):d.arc((67,372,653,1013),k,k+7,fill='#a5b6b3',width=4)
    a=math.radians(192+q*130);x=360+260*math.cos(a);y=693+290*math.sin(a)
    car=Image.new('RGBA',(64,108));cd=ImageDraw.Draw(car)
    rect(cd,(8,0,56,106),'#f4b43e',11);rect(cd,(15,17,49,48),'#182e3d',9);rect(cd,(17,65,47,84),'#223f4b',7)
    for xx in (2,53):
        for yy in (13,76):rect(cd,(xx,yy,xx+9,yy+21),'#0b1822',3)
    car=car.rotate(-math.degrees(a),expand=True,resample=Image.Resampling.BICUBIC);d._image.paste(car,(int(x-car.width/2),int(y-car.height/2)),car)
    if q>.45:line(d,[(x,y),(540,890),(635,890)],'#f8ce79',2);text(d,(490,905),'APEX',18,'#f8ce79',True)
def map_scene(d,q):
    # bespoke schematic city map and path
    rng=np.random.default_rng(11)
    for i in range(8):
        for j in range(9):
            x=65+i*74+int(rng.integers(-7,8));y=392+j*57+int(rng.integers(-7,8))
            rect(d,(x,y,x+49,y+37),'#294b54',4)
    line(d,[(80,421),(240,421),(240,585),(452,585),(452,817),(625,817)],'#152a35',25)
    route=[(80,421),(240,421),(240,585),(452,585),(452,817),(625,817)]
    n=1+int(q*5);line(d,route[:max(2,n)],'#e7b855',9)
    for i,(x,y) in enumerate(route):
        ellipse(d,(x-10,y-10,x+10,y+10),'#f2d27d' if i<n else '#315965','#e9eddb',2)
    text(d,(65,380),'START',17,'#e9eddb',True);text(d,(554,845),'ARRIVAL',17,'#e9eddb',True)
def bridge(d,q):
    # bridge cross-section sag rendered by curve, no numerical claim
    for x in [112,586]:
        rect(d,(x,675,x+30,879),'#6d8f99',5)
        poly(d,[(x-27,879),(x+57,879),(x+70,905),(x-41,905)],'#46646b')
    pts=[(x,620+70*q*(1-((x-348)/244)**2)) for x in range(104,593,5)]
    line(d,[(104,619),(592,619)],'#a3bcc3',2)
    line(d,pts,'#e1ba72',24)
    for i in range(6):
        x=145+i*78;y=620+70*q*(1-((x-348)/244)**2)
        line(d,[(x,y),(x,y-66)],'#ffc978',3);poly(d,[(x,y),(x-8,y-14),(x+8,y-14)],'#ffc978')
    rect(d,(303,480,399,536),'#9ac0c5',6)
    line(d,[(351,536),(351,610+70*q)],'#9ac0c5',5)
    text(d,(275,445),'ILLUSTRATIVE LOAD',19,'#d4e6e2',True)
def orbital(d,q):
    # stylized physical visualization with layered depth
    ellipse(d,(203,480,517,793),'#41698f','#86aac9',3)
    ellipse(d,(248,506,485,733),'#517eab')
    for i in range(5):d.arc((214+i*8,490+i*5,507-i*8,782-i*5),201,337,fill='#6a99ba',width=2)
    for i in range(2):
        d.arc((65,465+i*18,655,822-i*18),0,360,fill='#dbc08f',width=2)
    a=q*math.pi*1.8+.2;x=360+295*math.cos(a);y=643+173*math.sin(a)
    ellipse(d,(x-14,y-14,x+14,y+14),'#f0ce8f','#fff0c7',3)
    line(d,[(x,y),(600,890)],'#e0c998',2);text(d,(490,905),'PATH',18,'#e0c998',True)
specs=[
('gear','MECHANICAL','Motion changes speed.','Meshed gears reveal the trade-off.','schematic gears, rotating markers and ratio-free explanation','#f4d29e',(7,25,37),(18,54,70),mechanical,[2,6,4],'match on teeth','caption obscures gear mesh'),
('city','STORY','Before the city wakes.','A single step changes the morning.','silhouette walks into warm dawn, story payoff without title-first cards','#ffcda9',(15,27,43),(83,54,54),skyline,[3,7,4],'cut on walking step','headline blocks sun and walker'),
('lantern','PRODUCT','Built around the detail.','Original concept / latch reveal.','original device silhouette, soft rim light, hardware detail','#d5f0d9',(16,41,45),(42,69,66),product,[3,6,4],'object match','oversized caption hides device'),
('seed','NATURE','Life starts below.','A schematic journey from seed to sprout.','soil cutaway and gradual root/leaf growth','#d6e9aa',(25,63,50),(51,80,56),nature,[2,7,5],'cut on emerging stem','caption obscures root emergence'),
('corner','SPORT','Find the line.','Illustrated racing path / no telemetry.','overhead racing track and moving orange car','#f4cd83',(13,29,43),(32,53,65),race,[4,5,5],'path-following cut','text blocks apex and car'),
('route','INFORMATION','Follow the route.','A fictional map, shown in sequence.','route draws along city blocks, waypoints appear in order','#f9d68d',(10,37,49),(27,66,77),map_scene,[3,7,4],'cut along route','caption overlays route waypoints'),
('deck','ENGINEERING','Watch the deck bend.','Qualitative illustration, not test data.','bridge model with load arrows and deflection motion','#f2cf95',(18,36,47),(41,65,75),bridge,[3,8,4],'motivated side reveal','headline hides deflection curve'),
('orbit','SCIENCE','A point traces a path.','Simplified geometry / illustrative only.','planet-like shape, moving marker and geometric orbit','#e7cea2',(13,22,49),(38,46,85),orbital,[3,7,4],'motion-matched reveal','caption hides the moving marker')]
records=[]
for i,(name,kicker,headline,desc,brief,accent,a,b,fn,times,transition,defect) in enumerate(specs):
    folder=D/'assets'/name;folder.mkdir(parents=True,exist_ok=True)
    frames=[];total=sum(times)
    for j,q in enumerate([.06,.48,.96]):
        im=gradient(a,b);d=ImageDraw.Draw(im)
        # Distinct editorial systems, not a single repeated title-card layout.
        fn(d,q)
        if name in ("gear","deck"):
            rect(d,(52,66,100,73),accent,3);text(d,(52,92),kicker,18,accent,True)
            text(d,(52,126),headline,41,'#f6f8f5',True)
            line(d,[(52,197),(668,197)],'#789395',2);text(d,(52,220),desc,21,'#e2eae8')
            text(d,(52,1104),["ESTABLISH","DEVELOP","REVEAL"][j],22,accent,True)
            text(d,(52,1144),'QUALITATIVE VISUAL STUDY',17,'#d9e0db')
        elif name=="city":
            text(d,(57,95),'AN ORIGINAL SHORT',18,accent,True)
            text(d,(57,142),'Before the city',49,'#fff0dc',True)
            text(d,(57,200),'wakes.',61,'#fff0dc',True)
            text(d,(58,1042),['The first light.','The first step.','A new morning.'][j],33,'#fff0dc',True)
        elif name=="lantern":
            text(d,(55,83),'DESIGN STUDY   /   03',18,accent,True)
            text(d,(55,125),'The detail',57,'#f6f8f5',True);text(d,(55,185),'makes it.',57,'#f6f8f5',True)
            text(d,(56,1055),['01  /  FORM','02  /  LATCH','03  /  ASSEMBLY'][j],22,accent,True)
            line(d,[(55,1102),(665,1102)],accent,2);text(d,(55,1132),'Original concept. No performance claims.',20,'#d9e0db')
        elif name=="seed":
            text(d,(52,82),'FIELD NOTES',21,accent,True)
            text(d,(52,130),'Life starts',60,'#f6f8f5',True);text(d,(52,198),'below.',60,'#f6f8f5',True)
            text(d,(52,1030),['01  /  SEED','02  /  ROOT','03  /  LEAF'][j],29,accent,True)
            text(d,(52,1090),'A simplified botanical illustration.',22,'#d9e0db')
        elif name=="corner":
            rect(d,(52,76,224,116),'#dca848',5);text(d,(64,83),'TRACK STUDY',18,'#142c38',True)
            text(d,(52,139),'FIND',72,'#ffffff',True);text(d,(52,214),'THE LINE.',64,'#f4cd83',True)
            text(d,(52,1060),'CIRCUIT / ILLUSTRATED',20,accent,True)
            text(d,(52,1105),['Approach.','Choose a line.','Reveal the curve.'][j],32,'#e2eae8',True)
        elif name=="route":
            text(d,(52,74),'A FICTIONAL CITY',19,accent,True)
            text(d,(52,127),'Follow the route.',44,'#f6f8f5',True)
            rect(d,(52,226,668,285),'#1b343f',7)
            text(d,(70,242),['START   /   1','CONNECT   /   3','ARRIVE   /   6'][j],23,accent,True)
            text(d,(52,1080),'ROUTE STUDY / NOT LIVE TRANSIT',21,'#e2eae8')
        else:
            text(d,(52,78),'GEOMETRY',18,accent,True);text(d,(52,125),'A point traces',52,'#f6f8f5',True)
            text(d,(52,183),'a path.',65,accent,True)
            text(d,(52,1064),['A point.','A moving marker.','A complete path.'][j],30,'#f6f8f5',True)
            text(d,(52,1122),'Simplified geometry, illustrative only.',21,'#d9e0db')
        start=sum(times[:j]);end=sum(times[:j+1]);p=folder/f'beat-{j+1}.png';im.save(p)
        frames.append(dict(start_seconds=start,end_seconds=end,preview=str(p.relative_to(D)),visual=brief,action=['establish subject','develop meaningful action','reveal payoff'][j],transition='direct opening' if j==0 else transition if j==1 else 'motivated reveal',progress=q))
        if j==1:
            # exact paired negative: occlusion is an intentional measurable defect.
            bad=im.copy();bd=ImageDraw.Draw(bad)
            rect(bd,(48,485,672,787),'#09141c',21)
            text(bd,(71,528),'LOOK AT THIS!',53,'#ffffff',True)
            text(bd,(71,626),'The most important part',29,'#ffffff',True)
            text(bd,(71,669),'is now hidden.',29,'#ffffff',True)
            neg=folder/'negative-occlusion.png';bad.save(neg)
            records.append(dict(project=name,role='reviewer',origin='author-constructed defect pair, not human-approved',production_eligible=False,positive=str(p.relative_to(D)),negative=str(neg.relative_to(D)),defect=defect,overlay_bounds=[48,485,672,787],fix='remove central card and retain brief copy in upper negative space',actual_generated_assets=True))
    (folder/'timeline.json').write_text(json.dumps(dict(project=name,duration_seconds=total,render_spec=dict(width=W,height=H,fps=60,source='render_curriculum.py',palette=[a,b],accent=accent),layers=['background','original art geometry','small editorial hierarchy','section marker'],beats=frames,continuous_motion='Interpolate the progress parameter across each beat; use a motivated cut only at beat boundaries.',audio='none',human_approval=False),indent=2))
    records.append(dict(project=name,role='cutter_animator',origin='original authored timeline with actual keyframe assets; not human-approved',production_eligible=False,timeline=str((folder/'timeline.json').relative_to(D)),assets=[x['preview'] for x in frames],decision='show visible action, preserve subject, avoid repetitive statistic cards'))
(D/'training_pairs.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in records))
