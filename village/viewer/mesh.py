"""Small flat-shaded meshes. Bake static scenery into a handful of draw calls."""
from math import cos, sin, tau

from panda3d.core import (Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          GeomVertexWriter, NodePath, TransparencyAttrib, Vec3)


def color(rgb, light=1, alpha=1):
    return tuple(min(1, ((rgb >> shift) & 255) * light / 255) for shift in (16, 8, 0)) + (alpha,)


class Mesh:
    def __init__(self):
        self.data = GeomVertexData("mesh", GeomVertexFormat.get_v3c4(), Geom.UH_static)
        self.pos = GeomVertexWriter(self.data, "vertex")
        self.col = GeomVertexWriter(self.data, "color")
        self.tri = GeomTriangles(Geom.UH_static)
        self.tri.set_index_type(Geom.NT_uint32)

    def face(self, points, rgb, light=1, alpha=1):
        start = self.pos.get_write_row()
        rgba = color(rgb, light, alpha)
        for i, p in enumerate(points):
            self.pos.add_data3(*p)
            self.col.add_data4(*rgba)
            if i >= 2:
                self.tri.add_vertices(start, start + i - 1, start + i)

    def box(self, x, y, z, w, d, h, rgb, angle=0):
        """Rotated about its bottom centre."""
        a, b = cos(angle), sin(angle)
        ring = [(x + a*u - b*v, y + b*u + a*v, z)
                for u, v in ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2))]
        top = [(u, v, z+h) for u, v, _ in ring]
        self.face(top, rgb, 1.13)
        self.face(ring, rgb, .64)
        for i, light in enumerate((.96, .72, .8, 1.04)):
            j = (i+1) % 4
            self.face([ring[i], ring[j], top[j], top[i]], rgb, light)

    def ring(self, x, y, z, rx, ry, n=10, angle=0):
        return [(x+rx*cos(angle+tau*i/n), y+ry*sin(angle+tau*i/n), z) for i in range(n)]

    def oval(self, x, y, z, rx, ry, rgb, alpha=1, n=12):
        self.face(self.ring(x, y, z, rx, ry, n), rgb, alpha=alpha)

    def taper(self, x, y, z, r, top, height, rgb, n=9, aspect=1, angle=0):
        bottom = self.ring(x, y, z, r, r*aspect, n, angle)
        cap = self.ring(x, y, z+height, top, top*aspect, n, angle)
        if top:
            self.face(cap, rgb, 1.15)
        for i in range(n):
            light = .88 - .21*cos(angle+tau*(i-.5)/n-0.45)
            self.face([bottom[i-1], bottom[i], cap[i], cap[i-1]], rgb, light)

    def stone(self, x, y, z, r, rgb, aspect=.8):
        self.taper(x, y, z, r*.88, r, r*.46, rgb, 7, aspect, x)
        self.taper(x, y, z+r*.46, r, r*.55, r*.58, rgb, 7, aspect, x)

    def attach(self, parent, name, transparent=False):
        geom = Geom(self.data)
        geom.add_primitive(self.tri)
        node = GeomNode(name)
        node.add_geom(geom)
        path = parent.attach_new_node(node) if parent else NodePath(node)
        path.set_two_sided(True)
        if transparent:
            path.set_transparency(TransparencyAttrib.M_alpha)
            path.set_depth_write(False)
        return path
