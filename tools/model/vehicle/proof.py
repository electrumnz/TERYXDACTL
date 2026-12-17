"""Proof sheet 2: scan against model, part by part. The model is drawn left/right symmetric from the mean of the scan's
two sides, so it is compared with that mean; the scan's own left/right disagreement is shown beside every number.
   usage: proof.py out.jpg"""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
sys.path.insert(0, HERE)
from mesalib import *
from quick import Scene
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi
OUT=sys.argv[1] if len(sys.argv)>1 else WORK+'/p/scan-against-model.jpg'
FB='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'; FR='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
F=lambda s,b=False: ImageFont.truetype(FB if b else FR,s)
parts=load_parts(None); sc=Scene(parts)
FLIP={"right":None,"top":0,"rear":1,"front":1}
def sym(v):
    S=np.load(f'{WORK}/ref/{v}_d.npy')
    if v=="right":
        L=np.load(f'{WORK}/ref/left_d.npy'); M=-L[:,::-1]
    else: M=np.flip(S,FLIP[v])
    both=np.isfinite(S)&np.isfinite(M)&(np.abs(S-M)<0.06)
    A=np.where(both,(S+M)/2,np.nan); half=np.where(both,np.abs(S-M)/2,np.nan)      # each side's distance from the mean
    return S,A,half
GROUPS=[("RED PANELS",[("Bonnet, guards and nose (FrontClip)","top",["FrontClip"]),("Bed sides","right",["BedSideR"]),("Tailgate","rear",["Tailgate"]),("Bed rail","top",["BedRail"])]),
        ("BLACK PANELS",[("Bed floor","top",["BedFloor"]),("Bed wheel humps","top",["BedWheelBoxes"]),("Kick panels","right",["KickPanelR"]),("Seat base side covers","right",["SeatSideCoverR"]),("Sills","right",["SillR"]),
                         ("Dash","rear",["Dash"]),("Front bumper","front",["FrontBumper"]),("Headlight pockets","top",["HeadlightPockets"]),("Windscreen glass","front",["WindscreenGlass"]),("Roof","top",["Roof"])]),
        ("WHEELS",[("Front tyres, side wall","right",["WheelFTyre#0"]),("Rear tyres, side wall","right",["WheelRTyre#0"]),("Steel wheels","right",["WheelFRim#0","WheelRRim#0"])]),
        ("THIN TUBES",[("Cage side hoops","right",["CageSideR"]),("Cage X brace","rear",["CageXBrace"])])]
views={}; rows=[]
for v in ("right","top","rear","front"):
    rgb,dm,pid=sc.view(v); S,A,half=sym(v); views[v]=(rgb,dm,pid,S,A,half)
table=[]; allred=[]
for gname,items in GROUPS:
    table.append((gname,None))
    for label,v,names in items:
        rgb,dm,pid,S,A,half=views[v]; ks=[sc.names.index(n) for n in names if n in sc.names]
        m=np.isin(pid,ks)&np.isfinite(A)&np.isfinite(dm); e=np.abs(dm-A)[m]*1000; near=e<60; b=e[near]; h=half[m][near]*1000
        if len(b)<50: table.append((label,("-",)*7)); continue
        r=(len(b)*0.04/1e4,np.median(b),100*(b<5).mean(),100*(b<10).mean(),100*(b<20).mean(),np.median(h),100*near.mean())
        table.append((label,r))
        if gname=="RED PANELS": allred.append(b)
ar=np.concatenate(allred); redline=(len(ar)*0.04/1e4,np.median(ar),100*(ar<5).mean(),100*(ar<10).mean(),100*(ar<20).mean())
print("ALL RED: %.2f m2, median %.1f mm, %.0f%% / %.0f%% / %.0f%% within 5 / 10 / 20 mm"%redline)
for l,r in table: print(l, "" if r is None else " ".join(("%.1f"%x if not isinstance(x,str) else x) for x in r))
# pictures
SC=0.62; ims=[]
for v in ("right","top","rear","front"):
    rgb,dm,pid,S,A,half=views[v]; ref=np.asarray(Image.open(f'{WORK}/ref/{v}.png').convert('RGB'))
    e=(dm-A)*1000; both=np.isfinite(A)&np.isfinite(dm)&(np.abs(e)<60); c=np.clip((np.abs(e)-5)/15,0,1)
    g=np.zeros_like(ref); g[...,0]=np.where(both,40+215*c,0); g[...,1]=np.where(both,40+215*(1-c),0); g[...,2]=np.where(both,40,0)
    far=np.isfinite(dm)&~both; g[far]=(38,38,44)
    edge=(ndi.maximum_filter(pid,3)!=ndi.minimum_filter(pid,3)); g[edge&np.isfinite(dm)]=(0,0,0)
    row=Image.fromarray(np.hstack([ref,rgb,g])); row=row.resize((int(row.width*SC),int(row.height*SC)),Image.LANCZOS); d=ImageDraw.Draw(row); w3=row.width//3
    for k,t in enumerate((f"Scan, {v} view","Model, same view","Gap between them")): d.text((k*w3+10,8),t,fill=(255,235,90),font=F(20,True))
    ims.append(row)
Wd=max(i.width for i in ims)
# two rows of pictures: right + top are wide, rear + front share a row
r3=Image.new('RGB',(Wd,max(ims[2].height,ims[3].height)),(12,12,14)); r3.paste(ims[2],(0,0)); r3.paste(ims[3],(ims[2].width+20,0)) if ims[2].width+ims[3].width+20<=Wd else None
stack=[ims[0],ims[1]]+([r3] if ims[2].width+ims[3].width+20<=Wd else [ims[2],ims[3]])
# table
TH=60+34*len(table)+150; T=Image.new('RGB',(Wd,TH),(12,12,14)); d=ImageDraw.Draw(T)
cols=[20,520,650,790,930,1070,1210,1470]; heads=["Part (each in its best straight-on view)","area m²","middle gap","within 5 mm","within 10 mm","within 20 mm","scan's own left/right","share scan shows"]
for x,hh in zip(cols,heads): d.text((x,14),hh,fill=(255,235,90),font=F(19,True))
y=54
for label,r in table:
    if r is None: d.text((20,y+4),label,fill=(140,200,255),font=F(19,True)); y+=34; continue
    d.text((40,y),label,fill=(235,235,235),font=F(19))
    if r[0]!="-":
        vals=["%.2f"%r[0],"%.1f mm"%r[1],"%.0f%%"%r[2],"%.0f%%"%r[3],"%.0f%%"%r[4],"±%.1f mm"%r[5],"%.0f%%"%r[6]]
        for x,t,k in zip(cols[1:],vals,range(7)):
            col=(235,235,235)
            if k==1: col=(120,230,120) if r[1]<5 else (240,200,90) if r[1]<10 else (240,120,110)
            d.text((x,y),t,fill=col,font=F(19))
    y+=34
y+=10
notes=["All red panels together: %.2f m², middle gap %.1f mm, %.0f%% within 5 mm, %.0f%% within 10 mm, %.0f%% within 20 mm."%redline,
       "Gap = distance between the drawn surface and the scan, measured straight into the view, against the mean of the scan's left and right sides (the model is drawn symmetric).",
       "\"Scan's own left/right\" = how far each side of the scan sits from that mean in the same spot. It is the scan's own noise floor: no symmetric model can beat it.",
       "Colours in the gap pictures: green = within 5 mm, shading to red at 20 mm or more. Dark grey = the model has a part where the scan shows nothing near (seats and engine cover were out, glass, thin tubes)."]
for n in notes: d.text((20,y),n,fill=(200,200,200),font=F(17)); y+=26
H=sum(i.height for i in stack)+T.height+70; sheet=Image.new('RGB',(Wd,H),(12,12,14)); d=ImageDraw.Draw(sheet)
d.text((20,16),"2. Scan against model, part by part",fill=(255,255,255),font=F(30,True)); y=64
for i in stack: sheet.paste(i,(0,y)); y+=i.height
sheet.paste(T,(0,y)); sheet.save(OUT,quality=88); print(sheet.size)
