"""Geometry and camera utilities shared by the 3D Museum OpenGL renderer."""
import math
import numpy as np

def add_box(vertices, faces, center, size, color):
    cx,cy,cz=center
    sx,sy,sz=(v/2 for v in size)
    points=[(cx-sx,cy-sy,cz-sz),(cx+sx,cy-sy,cz-sz),
            (cx+sx,cy+sy,cz-sz),(cx-sx,cy+sy,cz-sz),
            (cx-sx,cy-sy,cz+sz),(cx+sx,cy-sy,cz+sz),
            (cx+sx,cy+sy,cz+sz),(cx-sx,cy+sy,cz+sz)]
    start=len(vertices); vertices.extend(points)
    for q in [(0,1,2,3),(4,7,6,5),(0,4,5,1),(3,2,6,7),(0,3,7,4),(1,5,6,2)]:
        faces.append((tuple(start+i for i in q),color))

def add_cylinder(vertices,faces,center,radius,height,color,segments=20):
    cx,cy,cz=center; start=len(vertices)
    for y in (cy-height/2,cy+height/2):
        for i in range(segments):
            a=2*math.pi*i/segments
            vertices.append((cx+radius*math.cos(a),y,cz+radius*math.sin(a)))
    faces.append((tuple(start+i for i in range(segments-1,-1,-1)),color))
    faces.append((tuple(start+segments+i for i in range(segments)),color))
    for i in range(segments):
        j=(i+1)%segments
        faces.append(((start+i,start+j,start+segments+j,start+segments+i),color))

def add_sphere(vertices,faces,center,radius,color,rings=10,segments=16):
    cx,cy,cz=center; start=len(vertices)
    for r in range(rings+1):
        phi=math.pi*r/rings
        for s in range(segments):
            theta=2*math.pi*s/segments
            vertices.append((cx+radius*math.sin(phi)*math.cos(theta),
                             cy+radius*math.cos(phi),
                             cz+radius*math.sin(phi)*math.sin(theta)))
    for r in range(rings):
        for s in range(segments):
            sn=(s+1)%segments
            a=start+r*segments+s; b=start+r*segments+sn
            c=start+(r+1)*segments+sn; d=start+(r+1)*segments+s
            faces.append(((a,d,c,b),color))

def _basis(origin,u_axis,v_axis,w_axis):
    o=np.asarray(origin,dtype=np.float64)
    ua=np.asarray(u_axis,dtype=np.float64)
    va=np.asarray(v_axis,dtype=np.float64)
    wa=np.asarray(w_axis,dtype=np.float64)
    def pt(u,v,w):
        return tuple(o+u*ua+v*va+w*wa)
    return pt

def add_prism(vertices,faces,poly,w0,w1,pt,color):
    """Extrude a convex CCW (u,v) polygon from w0 to w1 in a right-handed basis."""
    n=len(poly); start=len(vertices)
    for w in (w0,w1):
        for u,v in poly: vertices.append(pt(u,v,w))
    faces.append((tuple(start+i for i in range(n)),color))
    faces.append((tuple(start+n+i for i in range(n-1,-1,-1)),color))
    for i in range(n):
        j=(i+1)%n
        faces.append(((start+j,start+i,start+n+i,start+n+j),color))

def rect(u0,u1,v0,v1):
    return [(u0,v0),(u1,v0),(u1,v1),(u0,v1)]

def add_arched_spandrel(vertices,faces,c,R,spring_h,wall_h,w0,w1,pt,color,segments=20):
    """Wall area above a semicircular arch (quad strip, no concave fan artifacts)."""
    start=len(vertices)
    for w in (w0,w1):
        for i in range(segments+1):
            a=math.pi-math.pi*i/segments
            u=c+R*math.cos(a)
            vertices.append(pt(u,spring_h+R*math.sin(a),w))
            vertices.append(pt(u,wall_h,w))
    stride=2*(segments+1); o=start+stride
    for i in range(segments):
        b=2*i
        faces.append(((start+b,start+b+2,start+b+3,start+b+1),color))
        faces.append(((o+b+1,o+b+3,o+b+2,o+b),color))
        faces.append(((start+b+2,start+b,o+b,o+b+2),color))
        faces.append(((start+b+1,start+b+3,o+b+3,o+b+1),color))

def add_arch_frame(vertices,faces,pt,c,r,spring_h,w0,w1,frame_color,trim_color,segments=20):
    """Stone jambs, curved archivolt and keystone around an arched doorway."""
    R=r+0.22
    add_prism(vertices,faces,rect(c-R,c-r,0,spring_h),w0,w1,pt,frame_color)
    add_prism(vertices,faces,rect(c+r,c+R,0,spring_h),w0,w1,pt,frame_color)
    for i in range(segments):
        a0=math.pi*i/segments; a1=math.pi*(i+1)/segments
        poly=[(c+R*math.cos(a0),spring_h+R*math.sin(a0)),
              (c+R*math.cos(a1),spring_h+R*math.sin(a1)),
              (c+r*math.cos(a1),spring_h+r*math.sin(a1)),
              (c+r*math.cos(a0),spring_h+r*math.sin(a0))]
        add_prism(vertices,faces,poly,w0,w1,pt,frame_color)
    add_prism(vertices,faces,rect(c-.13,c+.13,spring_h+r+.02,spring_h+R+.08),
              w0-.015,w1+.015,pt,trim_color)

def add_door_leaf(vertices,faces,pt,c,r,spring_h,w0,w1,door_color,trim_color,segments=20):
    """Arched wooden double door with gilded rails, handles and fanlight molding."""
    rr=r+.015
    poly=[(c+rr*math.cos(math.pi*i/segments),spring_h+rr*math.sin(math.pi*i/segments))
          for i in range(segments+1)]
    poly+=[(c-rr,0),(c+rr,0)]
    add_prism(vertices,faces,poly,w0,w1,pt,door_color)
    add_prism(vertices,faces,rect(c-.02,c+.02,.03,spring_h+rr*.35),
              w1-.005,w1+.012,pt,trim_color)
    for v0,v1 in ((.24,.31),(spring_h-.14,spring_h-.08)):
        add_prism(vertices,faces,rect(c-rr+.07,c+rr-.07,v0,v1),
                  w1-.005,w1+.012,pt,trim_color)
    for u0,u1 in ((c-.17,c-.10),(c+.10,c+.17)):
        add_prism(vertices,faces,rect(u0,u1,.98,1.16),w1,w1+.035,pt,trim_color)
    for i in range(segments):
        a0=math.pi*i/segments; a1=math.pi*(i+1)/segments
        ro,ri=rr*.78,rr*.72
        poly=[(c+ro*math.cos(a0),spring_h+ro*math.sin(a0)),
              (c+ro*math.cos(a1),spring_h+ro*math.sin(a1)),
              (c+ri*math.cos(a1),spring_h+ri*math.sin(a1)),
              (c+ri*math.cos(a0),spring_h+ri*math.sin(a0))]
        add_prism(vertices,faces,poly,w1-.004,w1+.012,pt,trim_color)

def add_arch_wall(vertices,faces,origin,u_axis,v_axis,w_axis,half_w,wall_h,thickness,
                  c,r,spring_h,wall_color,frame_color,door_color=None,trim_color=None,segments=20):
    """Wall segment with a real arched opening (+w points into the gallery)."""
    pt=_basis(origin,u_axis,v_axis,w_axis)
    R=r+.22; w0=-thickness/2; w1=thickness/2
    trim_color=trim_color or frame_color
    add_prism(vertices,faces,rect(-half_w,c-R,0,wall_h),w0,w1,pt,wall_color)
    add_prism(vertices,faces,rect(c+R,half_w,0,wall_h),w0,w1,pt,wall_color)
    add_arched_spandrel(vertices,faces,c,R,spring_h,wall_h,w0,w1,pt,wall_color,segments)
    add_arch_frame(vertices,faces,pt,c,r,spring_h,w0-.04,w1+.06,frame_color,trim_color,segments)
    if door_color:
        add_door_leaf(vertices,faces,pt,c,r,spring_h,w0+.02,w1-.02,door_color,trim_color,segments)
    else:
        add_prism(vertices,faces,rect(c-r,c+r,0,.06),w0-.06,w1+.12,pt,frame_color)

def build_scene():
    v,f=[],[]
    WALL=(.72,.67,.56); FRAME=(.86,.79,.64); GOLD=(.76,.58,.25); WOOD=(.34,.19,.11)
    # Gallery shell.
    add_box(v,f,(0,-.12,10),(16,.24,20),(.42,.40,.36))
    add_box(v,f,(0,4.12,10),(16,.24,20),(.68,.64,.56))
    add_box(v,f,(-8,2,10),(.25,4,20),(.68,.64,.56))
    add_box(v,f,(8,2,10),(.25,4,20),(.68,.64,.56))
    # Dua pintu melengkung saja: di belakang titik awal (z=0) dan di seberang (z=20).
    # Dinding belakang: satu pintu lengkung kayu. (+w = -Z ke dalam ruangan)
    add_arch_wall(v,f,(0,0,20),(-1,0,0),(0,1,0),(0,0,-1),
                  8,4,.25,0,1.42,2.12,WALL,FRAME,WOOD,GOLD)
    # Dinding depan: satu pintu masuk lengkung terbuka. (+w = +Z ke dalam ruangan)
    add_arch_wall(v,f,(0,0,0),(1,0,0),(0,1,0),(0,0,1),
                  8,4,.25,0,1.42,2.12,WALL,FRAME,None,GOLD)
    # Decorative wall trim.
    for z in (2,6,10,14,18):
        add_box(v,f,(0,.20,z),(15.5,.10,.08),(.52,.34,.17))
    # Columns and capitals.
    for x in (-6.8,6.8):
        for z in (3,9,15):
            add_box(v,f,(x,.18,z),(1.15,.36,1.15),(.35,.27,.18))
            add_cylinder(v,f,(x,2,z),.30,3.25,(.78,.72,.60),20)
            add_box(v,f,(x,3.75,z),(1,.28,1),(.82,.72,.50))
    # Central display (alas tempat giant.glb, tanpa kotak penghalang).
    add_box(v,f,(0,.45,10),(2.2,.9,2.2),(.30,.24,.16))
    add_box(v,f,(0,1.05,10),(1.75,.18,1.75),(.78,.65,.40))
    # Four artifact pedestals.
    for x,z in [(-4,6),(4,6),(-4,14),(4,14)]:
        add_box(v,f,(x,.45,z),(1.35,.9,1.35),(.36,.29,.23))
        add_box(v,f,(x,.98,z),(1.1,.16,1.1),(.78,.66,.43))
    # Framed artworks on side walls.
    for side in (-1,1):
        x=side*7.78
        for z in (4.5,10,15.5):
            add_box(v,f,(x,2.35,z),(.10,1.75,2.25),(.40,.23,.10))
            add_box(v,f,(x-side*.07,2.35,z),(.05,1.48,1.98),(.12,.23,.31))
            add_box(v,f,(x-side*.105,2.35,z),(.025,1.25,1.72),(.72,.54,.31))
    # Benches.
    for z in (7.8,12.2):
        add_box(v,f,(0,.55,z),(2.5,.18,.65),(.30,.18,.10))
        for x in (-1,1):
            add_box(v,f,(x,.27,z),(.16,.55,.5),(.22,.16,.09))
    # Ceiling light panels.
    for x in (-4,0,4):
        for z in (4,10,16):
            add_box(v,f,(x,3.88,z),(1,.08,1),(.95,.78,.38))
    return v,f

def camera_basis(yaw,pitch):
    forward=np.array([math.sin(yaw)*math.cos(pitch),math.sin(pitch),
                      math.cos(yaw)*math.cos(pitch)],dtype=np.float32)
    right=np.array([math.cos(yaw),0,-math.sin(yaw)],dtype=np.float32)
    up=np.cross(forward,right)
    return forward,right,up

def view_matrix(position,yaw,pitch):
    forward,right,up=camera_basis(yaw,pitch)
    p=np.asarray(position,dtype=np.float32)
    return np.array([[right[0],right[1],right[2],-np.dot(right,p)],
                     [up[0],up[1],up[2],-np.dot(up,p)],
                     [-forward[0],-forward[1],-forward[2],np.dot(forward,p)],
                     [0,0,0,1]],dtype=np.float32)

def perspective(fov,aspect,near=.1,far=80.0):
    q=1/math.tan(math.radians(fov)/2)
    return np.array([[q/aspect,0,0,0],[0,q,0,0],
                     [0,0,(far+near)/(near-far),(2*far*near)/(near-far)],
                     [0,0,-1,0]],dtype=np.float32)

class Camera:
    def __init__(self):
        self.position=np.array([0.,1.7,2.],dtype=np.float32)
        self.yaw=0.; self.pitch=0.; self.fov=72.; self.speed=4.2
    def reset(self): self.__init__()
    def update(self,keys,dt):
        forward,right,_=camera_basis(self.yaw,0)
        move=np.zeros(3,dtype=np.float32)
        if keys[pygame_key("w")]: move+=forward
        if keys[pygame_key("s")]: move-=forward
        if keys[pygame_key("d")]: move+=right
        if keys[pygame_key("a")]: move-=right
        length=np.linalg.norm(move)
        if length>0: self.position+=move/length*self.speed*dt
        self.position[0]=np.clip(self.position[0],-7.25,7.25)
        self.position[2]=np.clip(self.position[2],.75,19.25)
        self.position[1]=1.7

def pygame_key(key):
    # Pygame's ASCII key constants match lowercase ASCII for these keys.
    return ord(key)