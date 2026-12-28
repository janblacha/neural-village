"""Panda3D window, orthographic camera, input and interpolated actors."""
from math import atan2, cos, degrees, hypot, radians, sin, tau
from time import monotonic, sleep

from panda3d.core import (AntialiasAttrib, ButtonEvent, Camera, EventQueue, FrameBufferProperties,
                          GraphicsEngine, GraphicsPipe, GraphicsPipeSelection, NodePath,
                          OrthographicLens, WindowProperties, load_prc_file_data)

from . import scenery
from .hud import Hud
from .mesh import Mesh

ELEVATION = radians(43)
RISE, RUN = sin(ELEVATION), cos(ELEVATION)


class Actor:
    def __init__(self, root, person, target):
        self.body, self.legs = scenery.villager(root,person.pid)
        self.x, self.y = self.target = target
        self.place = person.place
        self.route = []
        self.began = 0
        self.heading = person.pid*37 % 80 - 40
        self.duration = .7

    def move(self, target, place, time, speed):
        if self.target == target:
            return
        points = [(self.x,self.y)]
        if self.place != place:
            points.extend(scenery.ROUTES[self.place])
            if self.place and place:
                points.append(scenery.PLACES[0])
            points.extend(reversed(scenery.ROUTES[place]))
        points.append(target)
        self.route = []
        self.length = 0
        for (x,y),(u,v) in zip(points,points[1:]):
            length = hypot(u-x,v-y)
            if length:
                self.route.append((self.length,x,y,(u-x)/length,(v-y)/length))
                self.length += length
        self.place, self.target = place, target
        self.began = time
        self.duration = min(.86, .18+self.length*.085)/speed if speed else 0

    def pose(self, now):
        f = (now-self.began)/self.duration if self.duration else 1
        stride = 0
        if f < 1 and self.route:
            distance = self.length*f*f*(3-2*f)
            for start,x,y,dx,dy in reversed(self.route):
                if distance >= start:
                    self.x,self.y = x+dx*(distance-start),y+dy*(distance-start)
                    self.body.set_h(degrees(atan2(dx,-dy)))
                    break
            stride = sin(f*tau*4)
        else:
            self.x,self.y = self.target
            self.body.set_h(self.heading)
        z = .26 if 4.7 < self.x < 11.1 and abs(self.y) < 1 else .045
        self.body.set_pos(self.x,self.y,z+abs(stride)*.075)
        for side,leg in zip((-1,1),self.legs):
            leg.set_y(side*stride*.14)


def camera(scene, output, sort):
    lens = OrthographicLens()
    lens.set_near_far(.1,300)
    cam = scene.attach_new_node(Camera("camera", lens))
    region = output.make_display_region()
    region.set_sort(sort)
    region.set_camera(cam)
    return cam, lens


class Window:
    def __init__(self, cfg, seed, view, offscreen=False):
        self.cfg, self.seed, self.view = cfg, seed, view
        load_prc_file_data("village", "sync-video true\nframebuffer-multisample 1")
        self.engine = GraphicsEngine.get_global_ptr()
        pipe = GraphicsPipeSelection.get_global_ptr().make_default_pipe()
        props = WindowProperties()
        props.set_title("Neural Village  |  Live simulation")
        scale = 1 if offscreen else min(1,pipe.get_display_width()/1440,pipe.get_display_height()/920)
        props.set_size(int(1360*scale),int(800*scale))
        flags = GraphicsPipe.BF_refuse_window if offscreen else GraphicsPipe.BF_require_window
        fb = FrameBufferProperties()
        fb.set_rgb_color(True)
        fb.set_depth_bits(24)
        if not offscreen:
            fb.set_back_buffers(1)
        for samples in ((0,) if offscreen else (4,0)):
            fb.set_multisamples(samples)
            self.win = self.engine.make_output(pipe,"village",0,fb,props,flags)
            if self.win:
                break
        if not self.win:
            raise RuntimeError("Panda3D could not create the graphics window.")
        if not offscreen:
            self.win.set_close_request_event("finish-year")
        self.scene = NodePath("world")
        self.scene.set_antialias(AntialiasAttrib.M_multisample)
        self.cam,self.lens = camera(self.scene,self.win,0)
        self.overlay = NodePath("overlay")
        self.overlay.set_depth_test(False)
        self.overlay.set_depth_write(False)
        self.ui,self.ui_lens = camera(self.overlay,self.win,1)
        self.hud = Hud(self.overlay.attach_new_node("interface"))
        self.fruit = scenery.valley(self.scene,cfg)
        self.houses = self.garden = None
        self.actors = {}
        self.last = self.selected = self.drag = None
        self.in_menu = self.can_continue = self.return_to_menu = False
        self.sliding = False
        self.cx = self.cy = 0
        self.zoom = 1
        self.layout()
        m = Mesh()
        for i in range(32):
            m.face([(r*cos(a*tau/32),r*sin(a*tau/32),.11)
                    for a,r in ((i,.59),(i,.72),(i+1,.72),(i+1,.59))],0xFFE991)
        self.ring = m.attach(self.scene,"selection")

    def layout(self):
        w,h = self.win.get_x_size(),self.win.get_y_size()
        scale = max(.01,min(w/1160,h/670, max(1,min(w/1440,h/880))))
        self.width,self.height = w/scale,h/scale
        self.ui_lens.set_film_size(self.width,self.height)
        self.ui.set_pos(self.width/2,-50,-self.height/2)
        self.ppu = min(self.width/42,self.height/25)*self.zoom
        self.lens.set_film_size(self.width/self.ppu,self.height/self.ppu)
        self.cam.set_pos(self.cx,self.cy-100*RUN,100*RISE)
        self.cam.set_p(-43)

    def project(self,x,y,z=0):
        return (self.width/2+(x-self.cx)*self.ppu,
                self.height/2-((y-self.cy)*RISE+z*RUN)*self.ppu)

    def label_positions(self):
        return [self.project(x,y) for x,y in scenery.LABELS]

    def sync(self, frame, now):
        people = {p.pid:p for p in frame.people}
        for pid in self.actors.keys()-people.keys():
            self.actors.pop(pid).body.remove_node()
        if self.selected not in people:
            self.selected = None
        for place,(x,y) in enumerate(scenery.PLACES):
            group = [p for p in frame.people if p.place==place]
            for i,p in enumerate(group):
                # Distribute people around a clearing without using the world's random stream.
                angle = i*2.4
                r = min(3.1,1.08*(i**.5)) if i < 10 else 3.2+.65*sin(i*1.7)
                target = x+r*cos(angle), y+.74*r*sin(angle)
                if p.pid not in self.actors:
                    self.actors[p.pid] = Actor(self.scene,p,target)
                actor = self.actors[p.pid]
                actor.body.set_scale(.58+.48*min(1,p.age/self.cfg.ADULT_AGE))
                actor.move(target,place,now,self.view.speed)
        count = sum(p.house > 0 for p in frame.people)
        if self.houses != count:
            if self.houses is not None:
                self.cottages.remove_node()
            self.houses = count
            self.cottages = self.scene.attach_new_node("cottages")
            for i in range(min(count,8)):
                x,y = ((3.4,2.8),(-4.9,5.6),(1.1,6.4),(-2.1,7.6),(2.65,-6.3),
                       (-.3,-8.3),(-3.55,-9.6),(-6.3,-11.9))[i]
                scenery.building(self.cottages,x,y,.74,(-24,17,28)[i%3],(0xC65334,0x597789,0xCD8834)[i%3])
        ripe = min(20,int(frame.crop+.99))
        if ripe != self.garden:
            if self.garden is not None:
                self.plants.remove_node()
            self.garden = ripe
            m = Mesh()
            for i in range(ripe):
                m.stone(-5.96+i%4*.67,.76+i//4*.54,.15,.24,0x76AB36)
            self.plants = m.attach(self.scene,"crop") if ripe else self.scene.attach_new_node("empty")
        if frame.berries < 1:
            self.fruit.hide()
        else:
            self.fruit.show()
        self.last = frame

    def pick(self,x,y):
        candidates = []
        for pid,a in self.actors.items():
            px,py = self.project(a.x,a.y,.74*a.body.get_sx())
            distance = hypot(px-x,py-y)
            if distance < max(14,self.ppu*.7):
                candidates.append((distance,pid))
        return min(candidates)[1] if candidates else None

    def command(self,c):
        if self.in_menu:
            if c == "start":
                self.in_menu = False
            elif isinstance(c, (int, float)):
                self.view.control(c)
        elif c == "menu" and self.can_continue:
            self.return_to_menu = True
        elif c in ("plus","minus"):
            self.zoom = max(.79,min(2.7,self.zoom*(1.15 if c=="plus" else 1/1.15)))
        elif c=="reset":
            self.cx = self.cy = 0
            self.zoom = 1
        elif c=="clear":
            self.selected = None
        elif c=="next" or isinstance(c,tuple):
            ids = sorted(pid for pid,a in self.actors.items() if c=="next" or a.place==c[1])
            if ids:
                self.selected = ids[(ids.index(self.selected)+1)%len(ids)] if self.selected in ids else ids[0]
        elif c in ("pause","step","finish") or isinstance(c, (int, float)):
            self.view.control(c)

    def input(self):
        pointer = self.win.get_pointer(0)
        x = pointer.x*self.width/max(1,self.win.get_x_size())
        y = pointer.y*self.height/max(1,self.win.get_y_size())
        events = self.win.get_input_device(0).get_button_events()
        return self.handle_input(x, y, events)

    def handle_input(self, x, y, events):
        hover = self.hud.hit(x,y)
        shortcuts = {"enter":"start","space":"pause","arrow_right":"step","tab":"next","escape":"clear",
                     "wheel_up":"plus","wheel_down":"minus","home":"reset","1":1,"2":4,"3":16,"4":0}
        for event in events.events:
            key = event.button.name
            if event.type==ButtonEvent.T_down:
                if key=="mouse1":
                    if hover == "speed":
                        self.sliding = True
                        self.command(self.hud.speed_at(x))
                    elif hover is not None:
                        self.command(hover)
                    elif not self.in_menu:
                        self.drag = x,y,self.cx,self.cy,self.pick(x,y)
                elif key in shortcuts:
                    self.command(shortcuts[key])
            elif event.type==ButtonEvent.T_up and key=="mouse1":
                self.sliding = False
                if self.drag and hypot(x-self.drag[0],y-self.drag[1]) < 5:
                    self.selected = self.drag[4]
                self.drag = None
        if self.sliding:
            rate = self.hud.speed_at(x)
            if rate != self.view.speed:
                self.command(rate)
            return "speed"
        elif self.drag:
            a,b,u,v,_ = self.drag
            self.cx = max(-17,min(17,u-(x-a)/self.ppu))
            self.cy = max(-14,min(14,v+(y-b)/self.ppu/RISE))
        elif hover is None and not self.in_menu:
            pid = self.pick(x,y)
            if pid is not None:
                return ("person",pid)
        return hover

    def render(self, status="", hover=None):
        self.layout()
        frame,now = self.view.frame,monotonic()
        if frame is not self.last:
            self.sync(frame,now)
        for a in self.actors.values():
            a.pose(now)
        selected = next((p for p in frame.people if p.pid==self.selected),None)
        self.ring.hide()
        if selected:
            a = self.actors[selected.pid]
            self.ring.set_pos(a.x,a.y,a.body.get_z())
            self.ring.show()
        self.hud.draw(self,frame,selected,status,hover)
        self.engine.render_frame()

    def close_requested(self):
        queue = EventQueue.get_global_event_queue()
        closing = False
        while not queue.is_queue_empty():
            if queue.dequeue_event().name == "finish-year":
                closing = True
        return closing

    def start_menu(self):
        """Do not open output files or advance the clock until Start is pressed."""
        self.in_menu = True
        self.return_to_menu = self.can_continue = self.sliding = False
        self.drag = None
        self.render()
        while self.win.is_valid() and not self.close_requested():
            start = monotonic()
            hover = self.input()
            if not self.in_menu:
                return True
            self.render(hover=hover)
            sleep(max(0, 1/30-(monotonic()-start)))
        return False

    def run(self, worker, *, allow_continue=False):
        closing = False
        while self.win.is_valid():
            start = monotonic()
            if self.close_requested():
                closing = True
                self.view.control("finish")
            if worker.done():
                worker.result()
                if closing:
                    return
                if self.return_to_menu:
                    return True
                self.can_continue = allow_continue and bool(self.view.frame.people)
                status = "World saved" if self.view.frame.people else "Village died out  /  World saved"
            elif self.view.saving:
                status = "Saving world..."
            elif self.view.stopping:
                status = "Finishing year at full speed..."
            else:
                status = ""
            if status:
                self.sliding = False
            self.render(status,self.input())
            sleep(max(0,1/60-(monotonic()-start)))

    def close(self):
        self.engine.remove_window(self.win)
