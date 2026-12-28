"""Screen-space interface drawn in Panda's second display region."""
from math import cos, sin, pi, log2
from pathlib import Path

from panda3d.core import DynamicTextFont, Filename, TextNode

from .mesh import Mesh, color
from .scenery import NAMES

INK, PANEL, SLATE = 0x152B2B, 0x193535, 0x325250
CREAM, MIST, MINT, GOLD = 0xFFFAE9, 0xBCD0C7, 0x8DE4AD, 0xFFCF74


def font(bold):
    for path in (Path("C:/Windows/Fonts") / ("segoeuib.ttf" if bold else "segoeui.ttf"),
                 Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")):
        if path.is_file():
            face = DynamicTextFont(Filename.from_os_specific(str(path)))
            if face.is_valid():
                face.set_pixels_per_unit(48)
                return face
    return TextNode.get_default_font()


class Hud:
    def __init__(self, parent):
        self.parent = parent
        self.fonts = (font(False), font(True))
        self.buttons = []
        self.key = None

    def text(self, x, y, string, size=16, rgb=CREAM, bold=False, align="left"):
        label = TextNode("label")
        label.set_font(self.fonts[bold])
        label.set_text_color(*color(rgb))
        label.set_text(str(string))
        label.set_align({"left":TextNode.A_left, "right":TextNode.A_right, "center":TextNode.A_center}[align])
        node = self.layer.attach_new_node(label)
        node.set_scale(size)
        node.set_pos(x, 0, -y-size*.34)
        node.set_bin("fixed", 12)

    def shape(self, points, rgb, alpha=1):
        self.m.face([(x,0,-y) for x,y in points], rgb, alpha=alpha)

    def rect(self, x, y, w, h, rgb, r=0, opacity=1):
        points = []
        for i,(u,v) in enumerate(((w-r,h-r),(r,h-r),(r,r),(w-r,r))):
            for j in range(6 if r else 1):
                a = (i+j/5)*pi/2
                points.append((x+u+r*cos(a), y+v+r*sin(a)))
        self.shape(points,rgb,opacity)

    def panel(self, x, y, w, h, r=14):
        self.rect(x, y+4, w, h, 0x102625, r, .24)
        self.rect(x, y, w, h, INK, r, .96)

    def icon(self, name, x, y, c=GOLD, s=1):
        def poly(*points):
            self.shape([(x+u*s, y+v*s) for u,v in points], c)
        def box(u,v,w,h,r=0,col=None):
            self.rect(x+u*s,y+v*s,w*s,h*s,col or c,r*s)
        if name == "people":
            box(0,-8,7,7,3.5)
            box(0,0,10,7,3)
            box(-8,-9,10,10,5,INK)
            box(-12,-1,18,10,5,INK)
            box(-7,-8,8,8,4)
            box(-10,1,14,7,3.5)
        elif name == "house":
            poly((-11,-1),(0,-11),(11,-1),(8,0),(0,-7),(-8,0))
            poly((-7,0),(0,-5),(7,0),(7,8),(-7,8))
            box(-2,2,4,6,0,INK)
        elif name == "wheat":
            box(-1,-5,2,17)
            for i in (-1,1):
                for v in (-3,3):
                    poly((i,v+3),(i,v),(8*i,v-5),(7*i,v),(i*3,v+3))
            poly((0,-13),(3,-9),(0,-5),(-3,-9))
        elif name == "hunger":
            box(-10,-2,20,3,1)
            poly((-9,2),(9,2),(5,8),(-5,8))
            for u in (-5,0,5):
                poly((u,-4),(u-1,-7),(u+1,-11),(u+1,-7),(u+2,-4))
        elif name == "sun":
            box(-6,-6,12,12,6)
            for i in range(8):
                box(10*cos(i*pi/4)-1.4,10*sin(i*pi/4)-1.4,2.8,2.8,1.4)
        elif name in ("play","step"):
            poly((-5,-8),(7,0),(-5,8))
            if name == "step":
                box(7,-8,3,16,1)
        elif name == "pause":
            for u in (-6,2):
                box(u,-8,4.5,16,1)
        elif name == "reset":
            for a in range(4):
                u,v = (1 if a%2 else -1), (1 if a//2 else -1)
                box(7*u-1,5*v-3,2,6)
                box(5*u-3,7*v-1,6,2)
            box(-2,-2,4,4,2)

    def button(self, x, y, w, h, command, active=False, icon=None, label=None):
        self.buttons.append((x,y,w,h,command))
        bg = MINT if active else (0x486465 if self.hover == command else SLATE)
        if command == "finish":
            bg = 0xBC4D40 if self.hover == command else 0x953D34
        elif active and self.hover == command:
            bg = 0xADF4C2
        self.rect(x,y,w,h,bg,8)
        if icon:
            self.icon(icon, x+w/2, y+h/2, INK if active else CREAM)
        else:
            self.text(x+w/2,y+h/2-1,label,16,INK if active else CREAM,True,"center")

    def hit(self, x, y):
        return next((c for a,b,w,h,c in self.buttons if a <= x <= a+w and b <= y <= b+h), None)

    def speed_at(self, x):
        # A logarithmic scale leaves enough room to choose slow speeds precisely.
        left, width = self.track
        value = 2 ** (10 * max(0, min(1, (x-left)/width)) - 2)
        return round(value*4)/4 if value < 4 else round(value)

    def slider(self, x, y, width, speed):
        self.track = x, width
        self.buttons.append((x-8, y-11, width+16, 22, "speed"))
        fill = width * ((log2(speed)+2)/10 if speed else 1)
        self.rect(x,y-2,width,4,SLATE,2)
        if fill:
            self.rect(x,y-2,fill,4,MINT,2)
        self.rect(x+fill-7,y-7,14,14,CREAM if self.hover=="speed" else MINT,7)

    def presets(self, x, y, width, speed):
        for i,rate in enumerate((1,4,16,0)):
            self.button(x+i*(width+6),y,width,40,rate,speed==rate,label=f"{rate}x" if rate else "Max")

    def menu(self, app, frame):
        w,h = app.width,app.height
        x,y = round(w*.075),round(h/2)-220
        self.rect(0,0,w,h,0x0C221F,opacity=.19)
        self.panel(x,y,420,440,20)
        self.rect(x+30,y+30,52,52,SLATE,13)
        self.icon("house",x+56,y+57,GOLD,1.55)
        self.text(x+98,y+43,"Neural Village",27,CREAM,True)
        self.text(x+99,y+72,f"Seed {app.seed}    /    Phase {app.cfg.BRAIN_PHASE}",15,MIST)
        self.rect(x+30,y+106,360,1,SLATE)
        self.text(x+30,y+139,"Run until stopped",22,CREAM,True)
        self.text(x+30,y+170,"No time or year limit. Stop finishes the current",16,MIST)
        self.text(x+30,y+192,"year at full speed and saves your village.",16,MIST)
        speed = app.view.speed
        self.text(x+30,y+239,"Playback speed",16,CREAM,True)
        rate = "Full speed" if speed==0 else f"{speed:g} turn{'s' if speed!=1 else ''} / second"
        self.text(x+390,y+239,rate,16,MINT,True,"right")
        self.slider(x+37,y+272,346,speed)
        self.presets(x+30,y+298,85.5,speed)
        label = f"Continue from year {frame.tick//app.cfg.TICKS_PER_YEAR}" if frame.tick else "Start simulation"
        self.button(x+30,y+362,360,50,"start",True,label=label)
        self.icon("play",x+56,y+387,INK,.83)

    def playback(self, app, status):
        x,y = app.width/2-238,app.height-110
        speed = app.view.speed
        self.panel(x,y,476,90)
        if status:
            if app.can_continue:
                self.text(x+24,y+44,status,18,MINT,True)
                self.button(x+312,y+23,144,44,"menu",True,label="Back to menu")
            else:
                self.text(x+238,y+44,status,17,MINT,True,"center")
            return
        self.button(x+12,y+11,48,40,"pause",True,"play" if app.view.paused else "pause")
        self.button(x+67,y+11,42,40,"step",icon="step")
        self.rect(x+121,y+14,1,34,SLATE)
        self.presets(x+134,y+11,51,speed)
        self.button(x+372,y+11,92,40,"finish",label="Stop")
        self.slider(x+22,y+70,318,speed)
        rate = "Max speed" if speed==0 else f"{speed:g} turns/s" if speed!=1 else "1 turn/s"
        self.text(x+455,y+69,rate,14,MINT,True,"right")

    def draw(self, app, frame, selected, status, hover):
        view = app.view
        w,h = app.width,app.height
        key = (frame.tick, w,h, app.cx,app.cy,app.zoom,selected,status,view.speed,view.paused,hover,app.in_menu)
        if key == self.key:
            return
        self.key = key
        self.parent.get_children().detach()
        self.layer = self.parent.attach_new_node("hud")
        self.m = Mesh()
        self.buttons.clear()
        self.hover = hover
        if app.in_menu:
            self.menu(app,frame)
        else:
            self.dashboard(app,frame,selected,status,hover)
        bg = self.m.attach(self.layer,"interface",True)
        bg.set_bin("fixed",11)

    def dashboard(self, app, frame, selected, status, hover):
        w,h = app.width,app.height
        people = frame.people
        for place,(x,y) in enumerate(app.label_positions()):
            if (place == 3 and not app.cfg.GOLD_MINE) or y < 112 or y > h-134:
                continue
            if selected and x > w-400 and y > h-375:
                continue
            width = (122,162,112,140)[place]
            left = x-width/2
            n = sum(p.place == place for p in people)
            self.buttons.append((left,y-16,width,32,("place",place)))
            self.panel(left,y-16,width,32,16)
            self.shape([(x-5,y+15),(x+5,y+15),(x,y+21)], INK)
            self.text(left+14,y-1,NAMES[place],15,CREAM,True)
            self.icon("people",left+width-36,y,MINT,.72)
            self.text(left+width-18,y-1,n,14,MINT,True,"center")

        # Identity, resources and calendar
        self.panel(20,18,238,68)
        self.rect(34,31,42,42,SLATE,10)
        self.icon("house",55,52,GOLD,1.35)
        self.text(89,40,"Neural Village",21,CREAM,True)
        self.text(90,65,f"Seed {app.seed}    /    Phase {app.cfg.BRAIN_PHASE}",14,MIST)
        self.panel(w/2-249,18,498,68)
        hunger = sum(p.hunger for p in people)/len(people) if people else 0
        stats = [("people","Population",len(people),MINT), ("house","Houses",sum(p.house>0 for p in people),GOLD),
                 ("wheat","Granary",f"{frame.granary:,.1f}",GOLD), ("hunger","Hunger",f"{hunger:.0%}",0xF9A78A)]
        for i,(icon,title,value,c) in enumerate(stats):
            x = w/2-249+124*i
            if i:
                self.rect(x,34,1,36,SLATE)
            self.icon(icon,x+24,52,c)
            self.text(x+43,39,title,13,MIST)
            self.text(x+43,63,value,20,CREAM,True)
        self.panel(w-242,18,222,68)
        tick = max(0,frame.tick-1)
        year,daytick = divmod(tick,app.cfg.TICKS_PER_YEAR)
        day,turn = divmod(daytick,app.cfg.TICKS_PER_DAY)
        self.icon("sun",w-211,51,GOLD,1.1)
        self.text(w-184,40,f"Year {year+1}   Day {day+1}",18,CREAM,True)
        self.text(w-184,65,f"Turn {turn+1 if frame.tick else 0} / {app.cfg.TICKS_PER_DAY}",14,MIST)

        self.playback(app,status)
        self.panel(w-188,h-80,168,60)
        for i,cmd in enumerate(("minus","reset","plus")):
            self.button(w-178+52*i,h-70,44,40,cmd,icon="reset" if i==1 else None,label=("-","","+")[i])
        self.panel(20,h-86,278,66)
        title = "Tab to cycle villagers" if selected else "Click a villager to inspect"
        detail = "Drag to pan    /    Scroll to zoom"
        if isinstance(hover,tuple):
            kind,index = hover
            if kind=="place":
                title = NAMES[index]
                detail = (f"Ripe crops   {frame.crop:.1f} meals", f"Berries   {frame.berries:.1f} meals",
                          f"Game remaining   {frame.game:.0%}", f"Gold held   {sum(p.gold for p in people):.1f}")[index]
            else:
                person = next((p for p in people if p.pid==index),None)
                if person:
                    title,detail = person.name,person.action
        elif hover=="finish":
            title,detail = "Stop and save", "Finish the current year at full speed"
        elif hover=="speed":
            title,detail = "Drag to change speed", "0.25 to 256 turns per second"
        elif hover in ("pause","step",1,4,16,0):
            title = {"pause":"Resume" if app.view.paused else "Pause", "step":"Advance one turn",
                     0:"Run at full speed"}.get(hover,f"{hover} turns per second" if hover!=1 else "One turn per second")
            detail = "Space to pause    /    Right to step"
        self.text(38,h-64,title,16,CREAM,True)
        self.text(38,h-41,detail,14,MIST)
        self.buttons.append((20,h-86,278,66,"next"))
        if selected:
            self.details(selected,w,h)

    def details(self,p,w,h):
        x,y = w-336,h-337
        self.panel(x,y,316,245)
        self.text(x+19,y+27,p.name,22,CREAM,True)
        self.button(x+233,y+12,31,31,"next",label=">")
        self.button(x+270,y+12,31,31,"clear",label="x")
        self.text(x+19,y+55,f"Age {int(p.age)}    /    {NAMES[p.place]}",15,MIST)
        self.text(x+19,y+85,p.action,16,GOLD,True)
        self.text(x+296,y+85,p.mode,14,MIST,False,"right")
        for i,(label,v,col) in enumerate((("Hunger",p.hunger,0xF3A079),("Cold",p.cold,0x81CBF0))):
            line = y+118+i*27
            self.text(x+19,line,label,15)
            self.rect(x+90,line-4,143,8,SLATE,4)
            if v > .01:
                self.rect(x+90,line-4,143*v,8,col,min(4,70*v))
            self.text(x+296,line,f"{v:.0%}",15,col,True,"right")
        self.rect(x+19,y+166,277,1,SLATE)
        self.text(x+19,y+187,f"Bag  {p.food:.1f} meals",15)
        self.text(x+169,y+187,f"Gold  {p.gold:.1f}",15)
        self.text(x+19,y+216,f"House  {p.house:.0%}",15)
        self.text(x+169,y+216,f"Wood {p.wood}   Stone {p.stone}",14)
