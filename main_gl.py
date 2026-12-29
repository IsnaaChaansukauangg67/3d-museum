"""Enhanced 3D Museum: ModernGL renderer with lit mesh, camera, HUD and minimap."""
import math
import sys
import pygame
import moderngl
import numpy as np
import assets
from museum_core import build_scene, Camera, view_matrix, perspective, camera_basis

WIDTH,HEIGHT=1200,760
VERTEX_SHADER="""#version 330
in vec3 in_position;
in vec3 in_normal;
in vec3 in_color;
uniform mat4 mvp;
uniform mat4 model;
out vec3 v_normal;
out vec3 v_color;
out vec3 v_world;
void main(){
    vec4 world=model*vec4(in_position,1.0);
    v_world=world.xyz;
    v_normal=mat3(transpose(inverse(model)))*in_normal;
    v_color=in_color;
    gl_Position=mvp*vec4(in_position,1.0);
}
"""
FRAGMENT_SHADER="""#version 330
in vec3 v_normal;
in vec3 v_color;
in vec3 v_world;
uniform vec3 camera_pos;
uniform vec3 light_pos;
out vec4 fragColor;
void main(){
    vec3 N=normalize(v_normal);
    vec3 L=normalize(light_pos-v_world);
    vec3 V=normalize(camera_pos-v_world);
    vec3 H=normalize(L+V);
    float diff=max(dot(N,L),0.0);
    float fill=max(dot(N,normalize(vec3(-0.4,0.6,-0.7))),0.0)*0.25;
    float spec=pow(max(dot(N,H),0.0),32.0)*0.24;
    float ambient=0.46;
    float attenuation=1.0/(1.0+0.004*dot(light_pos-v_world,light_pos-v_world));
    vec3 lit=v_color*(ambient+fill+0.95*diff*attenuation)+vec3(spec);
    // Warm museum tone mapping with gentle gamma so plaster and arches stay bright.
    lit=lit/(lit+vec3(0.75));
    lit=pow(lit,vec3(1.0/1.7));
    fragColor=vec4(lit,1.0);
}
"""

def triangulate(vertices,faces):
    out=[]
    for indices,color in faces:
        if len(indices)<3: continue
        for k in range(1,len(indices)-1):
            tri=(indices[0],indices[k],indices[k+1])
            p0,p1,p2=[np.asarray(vertices[i],dtype=np.float32) for i in tri]
            n=np.cross(p1-p0,p2-p0)
            ln=np.linalg.norm(n)
            if ln<1e-8: continue
            n=-n/ln  # normal dibalik agar pencahayaan benar
            for p in (p0,p1,p2):
                out.append((*p,*n,*color))
    return np.asarray(out,dtype="f4")

def matrix_bytes(matrix):
    # NumPy uses row-major arrays; GLSL mat4 uniforms are column-major.
    return np.asarray(matrix,dtype="f4").T.copy().tobytes()

# Judul dan keterangan untuk tiap karya (kunci = nama file aset).
EXHIBIT_INFO={
    "field.jpeg":("The Harvesters Pieter Bruegel the Elder 1565",
        "Harvest is underway in the hazy, drowsy heat of July or August. Workers scythe wheat, collect apples, and rest in the shade. The triangular shape of a stooping woman resembles the wheat she gathers, seemingly merging her with the landscape. This painting belonged to a six-part cycle of the seasons commissioned by an Antwerp merchant for his country home’s dining room. Bruegel’s panel shows the peasant laborers in a sympathetic yet idealized light. By foregrounding harmony with nature and the season’s bounty, and by downplaying the difficulty of agricultural labor, Bruegel responded to the desires of his wealthy urban patron.",3.2),
    "sea.jpeg":("Under the Wave off Kanagawa (Kanagawa oki nami ura), also known as The Great Wave, from the series Thirty-six Views of Mount Fuji (Fugaku sanjūrokkei) Katsushika Hokusai ca. 1830–32",
        "The breathtaking composition of this woodblock print, said to have inspired Debussy’s La Mer (The Sea) and Rilke’s Der Berg (The Mountain), ensures its reputation as an icon of world art. Hokusai cleverly played with perspective to make Japan’s grandest mountain appear as a small triangular mound within the hollow of the cresting wave. The artist became famous for his landscapes created using a palette of indigo and imported Prussian blue.",3.2),
    "man.jpeg":("Self-Portrait with a Straw Hat (obverse: The Potato Peeler) Vincent van Gogh 1887 ",
        "Van Gogh produced more than twenty self-portraits during his Parisian sojourn (1886–88). Short of funds but determined nevertheless to hone his skills as a figure painter, he became his own best sitter: I purposely bought a good enough mirror to work from myself, for want of a model. This picture, which shows the artist's awareness of Neo-Impressionist technique and color theory, is one of several that are painted on the reverse of an earlier peasant study.",3.2),
    "woman.jpeg":("Young Woman with a Water Pitcher Johannes Vermeer ca. 1662",
        "Standing at an open window, a woman begins her day with ablutions from a gilt silver pitcher and basin, with linen coverings protecting her dress and hair. The first work by Vermeer to enter an American collection, this painting embodies the artist’s interest in domestic themes, giving an almost voyeuristic glimpse into the private life of a woman before she presents her public face to the world.",3.2),
    "war.jpeg":("Washington Crossing the Delaware Emanuel Leutze 1851",
        "This epic painting honors a critical turning point in the American colonists’ war against Great Britain. It was a great success in Leutze’s native Germany—given the country’s own revolutionary fervor of the period—as well as in the United States, where it quickly became an iconic image, frequently recast by later artists. Evoking patriotic feelings in some viewers, conflict and struggle in others, this unavoidable highlight of the American Wing continues to spark debates about political ideas. It is exhibited here in a reproduction of its original trophy-style frame, based on a photograph by Mathew B. Brady.",3.2),
    "giant.glb":("Patung Raksasa",
        "Karya utama di tengah galeri yang menghadap pintu masuk dan menjadi pusat perhatian pameran.",4.2),
    "Angel.glb":("Patung Malaikat",
        "Arca malaikat dengan siluet sayap, dipamerkan di pedestal kiri bagian depan.",3.0),
    "Horse.glb":("Patung Kuda",
        "Model kuda klasik di pedestal kanan depan yang menampilkan bentuk dan gerak dinamis.",3.0),
    "mask.glb":("Topeng Tradisional",
        "Topeng budaya dengan ukiran dan warna khas di pedestal kiri bagian belakang.",2.9),
    "Stone.glb":("Artefak Batu",
        "Benda purbakala dari batu dengan tekstur kasar, peninggalan dari masa lalu.",2.9),
}

def wrap_text(text,font,max_width):
    lines=[]; cur=""
    for word in text.split():
        test=(cur+" "+word).strip()
        if font.size(test)[0]<=max_width: cur=test
        else:
            if cur: lines.append(cur)
            cur=word
    if cur: lines.append(cur)
    return lines

def nearest_exhibit(camera,exhibits):
    """Objek terdekat yang masih berada di depan dan dalam jangkauan pandang."""
    forward,_,_=camera_basis(camera.yaw,camera.pitch)
    p=np.asarray(camera.position,dtype=np.float32)
    best=None; best_d=1e9
    for item in exhibits:
        d=item["center"]-p
        flat=np.array([d[0],0,d[2]],dtype=np.float32)
        dist=float(np.linalg.norm(flat))
        if dist>item["near"] or dist>best_d: continue
        length=float(np.linalg.norm(d))
        if length>1e-5 and float(np.dot(d,forward))/length<0.2: continue
        best_d=dist; best=item
    return best

def pick_exhibit(camera,mouse_pos,size,exhibits):
    """Tembakkan sinar dari kursor untuk memilih objek yang diklik."""
    w,h=size
    nx=2.0*mouse_pos[0]/max(1,w)-1.0
    ny=1.0-2.0*mouse_pos[1]/max(1,h)
    th=math.tan(math.radians(camera.fov)/2)
    forward,right,up=camera_basis(camera.yaw,camera.pitch)
    direction=forward+right*(nx*th*w/max(1,h))+up*(ny*th)
    direction/=np.linalg.norm(direction)
    origin=np.asarray(camera.position,dtype=np.float32)
    best=None; best_t=1e9
    for item in exhibits:
        oc=origin-item["center"]
        b=float(np.dot(oc,direction))
        c=float(np.dot(oc,oc)-item["radius"]**2)
        disc=b*b-c
        if disc<0: continue
        t=-b-math.sqrt(disc)
        if t<0.1: t=-b+math.sqrt(disc)
        if 0.1<=t<best_t and t<25:
            best_t=t; best=item
    return best

def draw_info_card(screen,font,bigfont,descfont,item,pinned=False):
    w,h=screen.get_size()
    x,y,cw,ch=16,120,500,150
    card=pygame.Surface((cw,ch),pygame.SRCALPHA)
    card.fill((44,31,21,220))
    pygame.draw.rect(card,(186,154,98),(0,0,cw,ch),2,border_radius=9)
    screen.blit(card,(x,y))
    screen.blit(font.render("KETERANGAN OBJEK",True,(196,164,104)),(x+14,y+10))
    screen.blit(bigfont.render(item["title"],True,(245,205,120)),(x+14,y+28))
    for i,line in enumerate(wrap_text(item["desc"],descfont,cw-28)[:3]):
        screen.blit(descfont.render(line,True,(238,230,212)),(x+14,y+62+i*19))
    hint="Dipilih dengan klik (klik ruang kosong untuk melepas)" if pinned \
         else "Dekati objek atau klik untuk melihat keterangan"
    screen.blit(font.render(hint,True,(180,150,100)),(x+14,y+ch-23))

def draw_hud(screen,font,bigfont,camera,show_map=True):
    w,h=screen.get_size()
    panel=pygame.Surface((350,92),pygame.SRCALPHA)
    panel.fill((44,31,21,205))
    screen.blit(panel,(16,16))
    screen.blit(bigfont.render("3D MUSEUM",True,(244,224,184)),(29,23))
    screen.blit(font.render("OPENGL EDITION  |  ENHANCED",True,(196,164,104)),(30,53))
    screen.blit(font.render(f"Position  X {camera.position[0]:.1f}  Z {camera.position[2]:.1f}   FOV {camera.fov:.0f}",True,(238,230,212)),(30,76))
    if show_map:
        x,y,mw,mh=w-178,18,158,210
        pygame.draw.rect(screen,(44,31,21),(x,y,mw,mh),border_radius=9)
        pygame.draw.rect(screen,(186,154,98),(x+8,y+8,mw-16,mh-16),2)
        px=x+mw/2+(camera.position[0]/16)*(mw-24)
        py=y+mh-12-(camera.position[2]/20)*(mh-24)
        pygame.draw.circle(screen,(255,196,104),(int(px),int(py)),5)
        pygame.draw.line(screen,(255,196,104),(int(px),int(py)),
                         (int(px+math.sin(camera.yaw)*17),int(py-math.cos(camera.yaw)*17)),2)
        screen.blit(font.render("GALLERY MAP",True,(236,222,194)),(x+10,y+mh+5))
    help_panel=pygame.Surface((w-32,30),pygame.SRCALPHA)
    help_panel.fill((44,31,21,185))
    screen.blit(help_panel,(16,h-43))
    screen.blit(font.render("WASD Move  |  Arrows Look  |  Hold Left Mouse + Drag Look  |  +/- FOV  |  M Map  |  R Reset  |  ESC Exit",
                            True,(238,230,212)),(25,h-36))

def main():
    pygame.init()
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION,3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION,3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK,pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_DEPTH_SIZE,24)
    pygame.display.set_mode((WIDTH,HEIGHT),pygame.OPENGL|pygame.DOUBLEBUF|pygame.RESIZABLE)
    pygame.display.set_caption("3D Museum Enhanced | OpenGL")
    try:
        ctx=moderngl.create_context()
    except Exception as exc:
        pygame.quit()
        raise RuntimeError("OpenGL 3.3 context could not be created. Update/check your graphics driver.") from exc
    ctx.enable(moderngl.DEPTH_TEST|moderngl.CULL_FACE)
    ctx.front_face="ccw"
    ctx.cull_face="back"
    program=ctx.program(vertex_shader=VERTEX_SHADER,fragment_shader=FRAGMENT_SHADER)
    verts,faces=build_scene()
    data=triangulate(verts,faces)
    vbo=ctx.buffer(data.tobytes())
    vao=ctx.vertex_array(program,[(vbo,"3f 3f 3f","in_position","in_normal","in_color")])
    camera=Camera()
    clock=pygame.time.Clock()
    font=pygame.font.SysFont("consolas",15)
    bigfont=pygame.font.SysFont("arial",24,bold=True)
    descfont=pygame.font.SysFont("arial",16)
    tex_prog=ctx.program(vertex_shader=assets.VS,fragment_shader=assets.FS)
    # Ganti nama file, posisi, dan ukuran aset di sini.
    objects=[]
    exhibits=[]
    # Lukisan: (nama, sisi dinding, posisi z).
    for name,side,z in [("field.jpeg",1,4.5),("sea.jpeg",1,10),("man.jpeg",1,15.5),
                        ("woman.jpeg",-1,4.5),("war.jpeg",-1,10)]:
        objects+=assets.load_painting(ctx,tex_prog,name,side=side,z=z)
        title,desc,near=EXHIBIT_INFO[name]
        exhibits.append({"title":title,"desc":desc,"near":near,"radius":1.25,
                         "center":np.array([side*7.62,2.35,z],dtype=np.float32)})
    # Model: (nama, x, y, z, tinggi, rotasi Y radian). giant.glb menghadap titik awal (z=2).
    for name,x,y,z,height,rot_y in [("giant.glb",0,1.14,10,2.6,math.pi),
                                    ("Angel.glb",-4,1.06,6,1.4,0.0),("Horse.glb",4,1.06,6,1.0,0.0),
                                    ("mask.glb",-4,1.06,14,0.8,0.0),("Stone.glb",4,1.06,14,0.8,0.0)]:
        objects+=assets.load_glb(ctx,tex_prog,name,position=(x,y,z),height=height,rot_y=rot_y)
        title,desc,near=EXHIBIT_INFO[name]
        exhibits.append({"title":title,"desc":desc,"near":near,
                         "radius":max(height*.55,.7)+.15,
                         "center":np.array([x,y+height/2,z],dtype=np.float32)})
    screen_quad=assets.make_vao(ctx,tex_prog,
        assets.quad((-1,-1,0),(1,-1,0),(1,1,0),(-1,1,0)))
    show_map=True
    clicked=None
    mouse_down=None
    running=True
    try:
        while running:
            dt=min(clock.tick(60)/1000.0,.04)
            w,h=pygame.display.get_window_size()
            w=max(1,w); h=max(1,h)
            for event in pygame.event.get():
                if event.type==pygame.QUIT: running=False
                elif event.type==pygame.KEYDOWN:
                    if event.key==pygame.K_ESCAPE: running=False
                    elif event.key==pygame.K_r: camera.reset(); clicked=None
                    elif event.key==pygame.K_m: show_map=not show_map
                    elif event.key in (pygame.K_EQUALS,pygame.K_PLUS): camera.fov=max(35,camera.fov-3)
                    elif event.key==pygame.K_MINUS: camera.fov=min(105,camera.fov+3)
                elif event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                    mouse_down=event.pos
                elif event.type==pygame.MOUSEBUTTONUP and event.button==1:
                    if mouse_down and sum((a-b)**2 for a,b in zip(event.pos,mouse_down))<25:
                        clicked=pick_exhibit(camera,event.pos,(w,h),exhibits)
                    mouse_down=None
                elif event.type==pygame.MOUSEMOTION and pygame.mouse.get_pressed()[0]:
                    camera.yaw+=event.rel[0]*.004
                    camera.pitch=max(-1.15,min(1.15,camera.pitch-event.rel[1]*.004))
            keys=pygame.key.get_pressed()
            camera.update(keys,dt)
            if keys[pygame.K_LEFT]: camera.yaw-=1.5*dt
            if keys[pygame.K_RIGHT]: camera.yaw+=1.5*dt
            if keys[pygame.K_UP]: camera.pitch=min(1.15,camera.pitch+1.2*dt)
            if keys[pygame.K_DOWN]: camera.pitch=max(-1.15,camera.pitch-1.2*dt)
            info=clicked if clicked is not None else nearest_exhibit(camera,exhibits)
            ctx.viewport=(0,0,w,h)
            ctx.clear(.82,.76,.64,1.0,depth=1.0)
            view=view_matrix(camera.position,camera.yaw,camera.pitch)
            proj=perspective(camera.fov,w/h)
            model=np.eye(4,dtype=np.float32)
            program["mvp"].write(matrix_bytes(proj@view@model))
            program["model"].write(matrix_bytes(model))
            program["camera_pos"].value=tuple(float(x) for x in camera.position)
            program["light_pos"].value=(0.0,3.55,10.0)
            vao.render(moderngl.TRIANGLES)
            # Aset: culling dimatikan karena tampilan kamera ini tercermin.
            ctx.disable(moderngl.CULL_FACE)
            tex_prog["mvp"].write(matrix_bytes(proj@view))
            for obj_vao,tex in objects:
                tex.use(); obj_vao.render()
            # HUD digambar ke surface, lalu ditampilkan sebagai tekstur.
            hud=pygame.Surface((w,h),pygame.SRCALPHA)
            draw_hud(hud,font,bigfont,camera,show_map)
            if info is not None:
                draw_info_card(hud,font,bigfont,descfont,info,clicked is not None)
            hud_tex=assets.surface_texture(ctx,hud)
            ctx.disable(moderngl.DEPTH_TEST)
            ctx.enable(moderngl.BLEND)
            tex_prog["mvp"].write(matrix_bytes(np.eye(4)))
            hud_tex.use(); screen_quad.render()
            hud_tex.release()
            ctx.disable(moderngl.BLEND)
            ctx.enable(moderngl.DEPTH_TEST|moderngl.CULL_FACE)
            pygame.display.flip()
    finally:
        vao.release(); vbo.release(); program.release(); ctx.release()
        pygame.quit()

if __name__=="__main__":
    main()