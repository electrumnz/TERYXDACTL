"""Roll cage: side hoops, cross bars, X brace, headrest pads. Tube centre lines measured off the squared scan
(plane cuts + side/rear pictures, left and right averaged)."""
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.environ.get("TERYX_VEHICLE_WORK", "/tmp/vb")   # work folder: squared scan, reference views, drawn parts
import sys; sys.path.insert(0, HERE)
from mesalib import *
D=0.050; R=D/2           # main tube (scan cuts read 57-75 mm, blown out by scan fuzz)
DX=0.040                 # X brace tube
# side hoop key points (x, y, |z|)
B_FOOT=(-0.500,0.70,0.677); C_REAR=(-0.577,1.845,0.690); C_FRONT=(0.073,1.845,0.615); A_FOOT=(0.640,0.975,0.606)
hoop=fillet([B_FOOT,C_REAR,C_FRONT,A_FOOT],[0.10,0.11],seg=10)
V,T=tube(hoop,R,n=16); save_part("CageSideR",V,T,BLACK,"cage"); save_part("CageSideL",*mirz(V,T),BLACK,"cage")
# cross bars
bar=lambda x,y,z: tube([(x,y,-z),(x,y,z)],R,n=16)
save_part("CageFrontBar",*bar(0.125,1.790,0.598),BLACK,"cage")
save_part("CageRearBar",*bar(-0.577,1.800,0.672),BLACK,"cage")
# X brace behind the seats: arms meet at a centre node
XC=(-0.635,1.230,0.0); UP=(-0.600,1.605,0.655); LO=(-0.620,1.040,0.380)
arms=[]
for sgn in (1,-1):
    arms.append(tube([XC,(UP[0],UP[1],sgn*UP[2])],DX/2,n=12)); arms.append(tube([XC,(LO[0],LO[1],sgn*LO[2])],DX/2,n=12))
arms.append(rbox(XC,(0.03,0.09,0.13),r=0.012))
save_part("CageXBrace",*join(*arms),BLACK,"cage")
# headrests on the upper arms (rear picture: |z| 0.29-0.51, y 1.41-1.60)
pads=[]
for sgn in (1,-1):
    pads.append(rbox((-0.575,1.505,sgn*0.40),(0.07,0.19,0.21),r=0.028)); pads.append(box((-0.612,1.505,sgn*0.40),(0.012,0.12,0.14)))
save_part("HeadrestPads",*join(*pads),DARK,"cage")
