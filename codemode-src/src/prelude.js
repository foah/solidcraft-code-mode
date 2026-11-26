// SolidCraft script vocabulary (a JavaScript port of scx v15.1, docs/scx-hybrid/scx.py).
// Runs inside the plugin's Boa context; __sc_call(id, json) is the only native function.
"use strict";
var __out = [];
var __notes = [];
var __last = null;          // the body the last feature made or changed: default target of join/cut/intersect
var __openSketch = null;

function __fmt(v) {
  if (typeof v === "string") return v;
  if (v instanceof Feature) return v.toString();
  try { return JSON.stringify(__num(v)); } catch (e) { return String(v); }
}
function print() { __out.push(Array.prototype.map.call(arguments, __fmt).join(" ")); }
var console = { log: print, warn: print, error: print, info: print };

function ScError(msg) { var e = new Error(msg); e.name = "ScError"; return e; }

function __num(v) {
  if (typeof v === "number") { var r = Math.round(v * 1e4) / 1e4; return r === 0 ? 0 : r; }
  if (Array.isArray(v)) return v.map(__num);
  if (v && typeof v === "object" && !(v instanceof Feature)) {
    var o = {}; for (var k in v) o[k] = __num(v[k]); return o;
  }
  return v;
}

function __raw(id, params) {
  var r = JSON.parse(__sc_call(id, JSON.stringify(params)));
  if (!r.ok) throw ScError(id + ": " + r.error);
  return r.value;
}

// Feature objects and sketches stand for their body / sketch id wherever a command takes one.
function __plain(v) {
  if (v instanceof Feature) return v.body;
  if (v instanceof Sketch) { v._finish(); return v.id; }
  if (Array.isArray(v)) return v.map(__plain);
  if (v && typeof v === "object") { var o = {}; for (var k in v) if (v[k] !== undefined && v[k] !== null) o[k] = __plain(v[k]); return o; }
  return v;
}

function __bodyNames() { return (__raw("inspect.measure", { names_only: true }).bodies || []).map(function (b) { return b.name; }); }

// Progress of a long job (the run entry): one host call per command, none in new and design.
// The total is unknown, so the bar only creeps towards the end; the message says what is running
// (the command id without "solid.": box, hole, fillet, sketch.rect...).
var __prog = false, __ncmd = 0;
function __progress(id) {
  __ncmd++;   // the native adds the script line: "box, line 3 (command 7)"
  __sc_progress(__ncmd / (__ncmd + 50), id.indexOf("solid.") === 0 ? id.slice(6) : id, __ncmd);
}

function __cmd(id, params) {
  if (__prog) __progress(id);
  params = __plain(params || {});
  var op = params.operation;
  if ((op === "join" || op === "cut" || op === "intersect") && !params.targets && __last) {
    if (__bodyNames().indexOf(__last) >= 0) params.targets = [__last];
  }
  var r = __raw(id, params);
  if (r && typeof r === "object") {
    var made = r.created_bodies || [], changed = r.changed_bodies || [];
    if (params.body_name && made.length && made[0] !== params.body_name)
      __notes.push("note: a body named '" + params.body_name + "' already exists, so the new one is '" + made[0] + "' (remove or rename the old one first)");
    if (made.length || changed.length) __last = (made.length ? made : changed)[0];
    if (r.warning) __notes.push("warning (" + (r.name || id) + "): " + r.warning);
  }
  return r;
}

var OPS = ["new", "join", "cut", "intersect"];
function __op(op) {
  if (op === undefined || op === null) return "new";
  if (OPS.indexOf(op) < 0) throw ScError("op must be one of new, join, cut, intersect; got " + JSON.stringify(op));
  return op;
}
function __xyz(p, n, what) {
  n = n || 3;
  if (p === undefined || p === null) return undefined;
  if (!Array.isArray(p) || p.length !== n) throw ScError((what || "point") + ": expected [" + (n === 3 ? "x, y, z" : "x, y") + "], got " + JSON.stringify(p));
  return p;
}
function __opts(o, allowed, fn) {
  o = o || {};
  if (typeof o !== "object" || Array.isArray(o)) throw ScError(fn + ": options go in an object, e.g. " + fn + "(..., {" + allowed[0] + ": ...})");
  for (var k in o) if (allowed.indexOf(k) < 0) throw ScError(fn + ": unknown option '" + k + "' (options: " + allowed.join(", ") + ")");
  return o;
}
function __placed(p, o, op) {
  // name= names the feature and, for a new body, the body; into= picks the target of join/cut/intersect.
  if (o.name) { p.name = o.name; if (op === "new") p.body_name = o.name; }
  if (o.into) p.targets = [o.into];
  if (o.color !== undefined && o.color !== null) __hex(o.color);
  return p;
}

function Feature(reply, label) {
  reply = reply && typeof reply === "object" ? reply : {};
  this.name = reply.name || label;
  this.created = reply.created_bodies || [];
  this.body = this.created.length ? this.created[0] : (reply.changed_bodies || [null])[0];
  this.reply = reply;
}
Feature.prototype.toString = function () { return "<" + this.name + " body=" + this.body + ">"; };
Feature.prototype.toJSON = function () { return this.body; };
function __tint(f, o) { if (o && o.color !== undefined && o.color !== null) __color(f, o.color); return f; }
function __feat(id, label, p, o) { return __tint(new Feature(__cmd(id, p), label), o); }

var FEAT_OPTS = ["at", "center", "op", "name", "into", "color"];

function box(x, y, z, o) {
  o = __opts(o, FEAT_OPTS, "box");
  var op = __op(o.op), p = { length: x, width: y, height: z, operation: op };
  if (o.center === true) p.center = __xyz(o.at || [0, 0, 0], 3, "box at");
  else if (o.center) p.center = __xyz(o.center, 3, "box center");
  else p.corner = __xyz(o.at || [0, 0, 0], 3, "box at");
  return __feat("solid.box", "Box", __placed(p, o, op), o);
}

function __round(o, fn) {
  if (typeof o === "number") return { d: o };
  return o;
}

function cylinder(h, o) {
  o = __opts(__round(o, "cylinder"), ["d", "r", "at", "axis", "op", "name", "into", "color"], "cylinder");
  if (o.d === undefined && o.r === undefined) throw ScError("cylinder(h, {d: ...} or {r: ...})");
  var op = __op(o.op), p = { height: h, diameter: o.d, radius: o.r, base: __xyz(o.at, 3, "cylinder at"), axis: o.axis || "Z", operation: op };
  return __feat("solid.cylinder", "Cylinder", __placed(p, o, op), o);
}

function cone(h, d1, d2, o) {
  if (d2 && typeof d2 === "object") { o = d2; d2 = 0; }
  o = __opts(o, ["at", "axis", "op", "name", "into", "color"], "cone");
  var op = __op(o.op), p = { height: h, diameter: d1, top_diameter: d2 || 0, base: __xyz(o.at, 3, "cone at"), axis: o.axis || "Z", operation: op };
  return __feat("solid.cone", "Cone", __placed(p, o, op), o);
}

function sphere(o) {
  o = __opts(__round(o, "sphere"), ["d", "r", "at", "op", "name", "into", "color"], "sphere");
  var op = __op(o.op), p = { diameter: o.d, radius: o.r, center: __xyz(o.at, 3, "sphere at"), operation: op };
  return __feat("solid.sphere", "Sphere", __placed(p, o, op), o);
}

function hole(at, d, o) {
  o = __opts(o, ["depth", "direction", "name", "into"], "hole");
  var p = { position: __xyz(at, 3, "hole at"), diameter: d, depth: o.depth, direction: __xyz(o.direction, 3, "hole direction"), name: o.name };
  if (o.into) p.targets = [o.into];
  return __feat("solid.hole", "Hole", p);
}

function __points(list, what) {
  if (!Array.isArray(list) || !list.length) throw ScError(what + ": give a list of [x, y, z] points");
  if (typeof list[0] === "number") list = [list];
  return list.map(function (e) { return __xyz(e && e.mid ? e.mid : e && e.point ? e.point : e, 3, what); });
}

function fillet(edges, r, o) {
  o = __opts(o, ["name", "body"], "fillet");
  return __feat("solid.fillet", "Fillet", { edges: __points(edges, "fillet edges"), radius: r, name: o.name, body: o.body });
}
function chamfer(edges, d, o) {
  o = __opts(o, ["name", "body"], "chamfer");
  return __feat("solid.chamfer", "Chamfer", { edges: __points(edges, "chamfer edges"), distance: d, name: o.name, body: o.body });
}
function shell(openFaces, t, o) {
  o = __opts(o, ["body", "name"], "shell");
  var faces = openFaces && openFaces.length ? __points(openFaces, "shell faces") : [];
  return __feat("solid.shell", "Shell", { faces: faces, thickness: t, body: o.body, name: o.name });
}

var SIDES = { top: [2, 1], bottom: [2, 0], front: [1, 0], back: [1, 1], left: [0, 0], right: [0, 1] };
function hollow(t, o) {
  o = __opts(o, ["open", "body", "name"], "hollow");
  var m = measure(), names = Object.keys(m), body = __plain(o.body);
  if (!body) {
    if (names.length !== 1) throw ScError("hollow: say which body ({body: ...}), there are " + names.length + ": " + names.join(", "));
    body = names[0];
  }
  if (!m[body]) throw ScError("hollow: no body '" + body + "' (bodies: " + names.join(", ") + ")");
  var open = o.open === undefined ? "top" : o.open, faces = [];
  if (open) {
    var s = SIDES[open];
    if (!s) throw ScError("hollow: open must be top, bottom, front (-Y), back (+Y), left (-X), right (+X) or null");
    var lo = m[body].bbox[0], hi = m[body].bbox[1];
    var pt = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
    pt[s[0]] = (s[1] ? hi : lo)[s[0]];
    faces = [pt];
  }
  return __feat("solid.shell", "Shell", { faces: faces, thickness: t, body: body, name: o.name });
}

function combine(target, tools, o) {
  o = __opts(o, ["op", "keep", "name"], "combine");
  if (!Array.isArray(tools)) tools = [tools];
  return __feat("solid.combine", "Combine", { target: target, tools: tools, operation: __op(o.op || "cut"), keep_tools: !!o.keep, name: o.name });
}

var AXES = { X: [1, 0, 0], Y: [0, 1, 0], Z: [0, 0, 1] };
function move(bodies, o) {
  o = __opts(o, ["by", "rotate", "copy"], "move");
  if (!Array.isArray(bodies)) bodies = [bodies];
  var p = { bodies: bodies, copy: !!o.copy };
  if (o.by) p.translate = __xyz(o.by, 3, "move by");
  if (o.rotate) {
    var ax = o.rotate[0];
    p.axis = typeof ax === "string" ? AXES[ax.toUpperCase()] : __xyz(ax, 3, "rotate axis");
    if (!p.axis) throw ScError("move: rotate is [axis, degrees], axis 'X' | 'Y' | 'Z' or [x, y, z]");
    p.angle = o.rotate[1] + " deg";
  }
  return __cmd("solid.move", p);
}

function loft(sections, o) {
  o = __opts(o, ["op", "name", "into", "color"], "loft");
  var op = __op(o.op), p = { sections: sections.map(function (s) { return { sketch: s }; }), operation: op };
  return __feat("solid.loft", "Loft", __placed(p, o, op), o);
}

function remove(bodies) {
  if (!Array.isArray(bodies)) bodies = [bodies];
  bodies = __plain(bodies);
  if (bodies.indexOf(__last) >= 0) __last = null;
  return __cmd("solid.remove", { bodies: bodies });
}
function rename(body, name) { return __cmd("body.rename", { body: body, name: name }); }

// Colour. appearance.assign takes "#rrggbb" or [r, g, b], not names: the names are mapped here.
var COLORS = {
  red: "#e02020", orange: "#ff8c00", yellow: "#ffcc00", green: "#2e9e3e", blue: "#2060d0", purple: "#7a3fb0",
  pink: "#ff7fb0", brown: "#7a4a21", black: "#1c1c1e", white: "#f4f4f4", gray: "#888888", grey: "#888888",
  silver: "#c0c4c8", gold: "#d4af37", brass: "#b9964a", copper: "#cc7a50", steel: "#9ea4ac", aluminum: "#ccd0d6",
  cyan: "#20c0d0", magenta: "#d020a0"
};
var __painted = {};          // body -> colour set by color() in this run, for the reply
function __hex(c) {
  var s = typeof c === "string" ? c.trim().toLowerCase() : c, m;
  if (typeof s === "string") {
    if (Object.prototype.hasOwnProperty.call(COLORS, s)) return COLORS[s];
    if ((m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/.exec(s))) {
      m = m[1];
      return "#" + (m.length === 3 ? m.replace(/./g, "$&$&") : m);
    }
  } else if (Array.isArray(s) && s.length === 3 && s.every(function (n) { return typeof n === "number" && n >= 0 && n <= 255; })) {
    return "#" + s.map(function (n) { return ("0" + Math.round(n).toString(16)).slice(-2); }).join("");
  }
  throw ScError("color: unknown colour " + JSON.stringify(c) + " (use '#rrggbb', [r, g, b] or a name: " + Object.keys(COLORS).join(", ") + ")");
}
function __color(bodies, c) {
  var hex = __hex(c);
  bodies = __plain(bodies);
  if (!Array.isArray(bodies)) bodies = [bodies];
  if (!bodies.length) throw ScError("color: give a body name or a list of names");
  var have = __bodyNames();
  bodies.forEach(function (b) {
    if (typeof b !== "string" || have.indexOf(b) < 0)
      throw ScError("color: no body " + JSON.stringify(b) + " (bodies: " + have.join(", ") + "); the first argument is a body name or a list of names");
  });
  __cmd("appearance.assign", { bodies: bodies, color: hex });
  bodies.forEach(function (b) { __painted[b] = hex; });
}
// Public name set as a property (not a function declaration) so that a script's own `const color = ...` still works.
globalThis.color = function color(bodies, c) { __color(bodies, c); };

// sketch plane -> (x_dir, y_dir, normal axis index, extrude sign: SolidCraft's XZ normal is -Y)
var PLANES = {
  XY: [[1, 0, 0], [0, 1, 0], 2, 1],
  XZ: [[1, 0, 0], [0, 0, 1], 1, -1],
  YZ: [[0, 1, 0], [0, 0, 1], 0, 1]
};

function Sketch(plane, o) {
  var d = PLANES[plane];
  if (!d) throw ScError("sketch plane must be 'XY' (u,v = x,y), 'XZ' (u,v = x,z) or 'YZ' (u,v = y,z)");
  var origin = [0, 0, 0];
  origin[d[2]] = o.offset || 0;
  if (__openSketch) __openSketch._finish();   // one sketch is edited at a time
  var r = __cmd("sketch.create", { name: o.name, plane: { origin: origin, x_dir: d[0], y_dir: d[1] } });
  this.id = r && r.sketch; this.name = o.name || (r && r.name); this.plane = plane; this.sign = d[3]; this._done = false;
  __openSketch = this;
}
Sketch.prototype._c = function (id, p) { if (this._done) throw ScError("this sketch is finished (extruded or used): draw on a new sketch"); __cmd(id, p); return this; };
Sketch.prototype.rect = function (p0, p1) { return this._c("sketch.rectangle.two_point", { p0: __xyz(p0, 2, "rect"), p1: __xyz(p1, 2, "rect") }); };
Sketch.prototype.rect_center = function (c, w, h) { c = __xyz(c, 2, "rect_center"); return this._c("sketch.rectangle.center", { center: c, corner: [c[0] + w / 2, c[1] + h / 2] }); };
Sketch.prototype.circle = function (c, o) {
  o = __opts(__round(o), ["d", "r"], "circle");
  return this._c("sketch.circle.center", { center: __xyz(c, 2, "circle"), diameter: o.d, radius: o.r });
};
Sketch.prototype.slot = function (c, length, width, angle) {
  c = __xyz(c, 2, "slot");
  if (length <= width) throw ScError("slot length " + length + " must be more than its width " + width + " (length is overall, tip to tip)");
  var h = (length - width) / 2, a = (angle || 0) * Math.PI / 180, dx = h * Math.cos(a), dy = h * Math.sin(a);
  return this._c("sketch.slot.center_to_center", { p0: [c[0] - dx, c[1] - dy], p1: [c[0] + dx, c[1] + dy], width: width });
};
Sketch.prototype.polygon = function (c, sides, rVertex, angle) {
  return this._c("sketch.polygon.inscribed", { center: __xyz(c, 2, "polygon"), radius: rVertex, sides: sides, angle: angle || 0 });
};
Sketch.prototype.poly = function (points) { return this._c("sketch.line", { points: points.map(function (p) { return __xyz(p, 2, "poly"); }), closed: true }); };
Sketch.prototype._finish = function () {
  if (this._done) return;
  this._done = true;
  if (__openSketch === this) { __openSketch = null; __cmd("sketch.finish", {}); }
};
Sketch.prototype.extrude = function (dist, o) {
  o = __opts(o, ["op", "symmetric", "name", "into", "color"], "extrude");
  this._finish();
  var op = __op(o.op), p = { sketch: this.id, distance: dist * this.sign, operation: op };
  if (o.symmetric) p.direction = "symmetric";
  return __feat("solid.extrude", "Extrude", __placed(p, o, op), o);
};
Sketch.prototype.revolve = function (axis, o) {
  o = __opts(o, ["angle", "op", "name", "into", "color"], "revolve");
  this._finish();
  var op = __op(o.op), p = { sketch: this.id, axis: axis, angle: (o.angle === undefined ? 360 : o.angle) + " deg", operation: op };
  return __feat("solid.revolve", "Revolve", __placed(p, o, op), o);
};
Sketch.prototype.toJSON = function () { return this.id; };
function sketch(plane, o) {
  if (typeof o === "number") o = { offset: o };
  return new Sketch(plane || "XY", __opts(o, ["offset", "name"], "sketch"));
}

function part(name, fn) {
  var r = __cmd("component.create", { name: name });
  if (typeof fn === "function") {
    try { fn(); } finally { if (__openSketch) __openSketch._finish(); root(); }
  }
}
function root() { __cmd("component.activate", { component: "root" }); }

function __measureAll() {
  var out = {};
  (__raw("inspect.measure", {}).bodies || []).forEach(function (b) {
    out[b.name] = { volume: __num(b.volume_mm3 === undefined ? null : b.volume_mm3),
                    bbox: b.bbox ? [__num(b.bbox.min), __num(b.bbox.max)] : [null, null], faces: b.faces };
  });
  return out;
}
function measure(body) {
  var m = __measureAll();
  if (body === undefined) return m;
  body = __plain(body);
  if (!m[body]) throw ScError("measure: no body '" + body + "' (bodies: " + Object.keys(m).join(", ") + ")");
  return m[body];
}
function bodies() { return __bodyNames(); }
function edges(body) {
  return (__raw("model.edges", { body: __plain(body) }).edges || []).map(function (e) { return { name: e.name, mid: __num(e.mid), length: __num(e.length) }; });
}
function faces(body) {
  return (__raw("model.faces", { body: __plain(body) }).faces || []).map(function (f) {
    var d = { name: f.name, point: __num(f.point), area: __num(f.area) };
    if (f.plane_normal) d.normal = __num(f.plane_normal);
    if (f.cylinder) d.cylinder = { origin: __num(f.cylinder.origin), axis: __num(f.cylinder.axis), r: __num(f.cylinder.radius) };
    return d;
  });
}
function cmd(id, params) { return __cmd(id, params); }
// help(id) prints a command's parameter docs into the reply; help() prints the ids a script can run
// (__COMMANDS, the manifest's list, set by lib.rs from tools/commands.txt).
function __byPrefix(ids) {
  var g = {};
  ids.forEach(function (c) { var p = c.split(".")[0]; (g[p] = g[p] || []).push(c.slice(p.length + 1)); });
  return Object.keys(g).map(function (p) { return p + ": " + g[p].join(" "); }).join("\n");
}
function help(id) {
  if (id === undefined) {
    __out.push("Command ids for cmd(id, params) and help(id), by prefix:\n" + __byPrefix(__COMMANDS));
    return;
  }
  if (typeof id !== "string" || id.indexOf(".") < 0)
    throw ScError("help takes a command id, e.g. help('solid.hole'), or nothing to list the ids; box, hole, sketch... are described in the tool description");
  if (__COMMANDS.indexOf(id) < 0) {
    var prefix = id.split(".")[0], last = id.split(".").pop();
    var near = __COMMANDS.filter(function (c) { return c.split(".")[0] === prefix && c.indexOf(last) >= 0; });
    if (!near.length) near = __COMMANDS.filter(function (c) { return c.split(".")[0] === prefix; });
    throw ScError("'" + id + "' is not a command a script can run" + (near.length ? "; close ones: " + near.join(", ") : "") + "; help() lists them all");
  }
  var r = __raw("engine.describe", { command: id });
  __out.push(r.id + " (" + r.label + "): " + (r.params || (r.input ? JSON.stringify(r.input) : "no parameters documented")));
}

// ------------------------------------------------------------------ the reply

function __size(a) { return a.bbox[0] === null ? [] : [0, 1, 2].map(function (i) { return __num(a.bbox[1][i] - a.bbox[0][i]); }); }
function __partMap() {
  var comps;
  try { comps = __raw("component.list", { compact: true, bodies: true }).components || []; } catch (e) { return [{}, 0]; }
  var pm = {}, n = 0;
  comps.forEach(function (c) { if (c.parent !== null && c.parent !== undefined) { n++; (c.bodies || []).forEach(function (b) { pm[b] = c.name; }); } });
  return [pm, n, comps];
}
function __in(pm, names) {
  var ps = names.filter(function (n) { return pm[n]; }).map(function (n) { return pm[n]; });
  if (!ps.length) return "";
  if (ps.length === 1) return "  part " + ps[0];
  var uniq = ps.filter(function (p, i) { return ps.indexOf(p) === i; });
  return uniq.length === ps.length ? "  parts " + ps[0] + " .. " + ps[ps.length - 1] : "  parts " + uniq.sort().join(", ");
}
function __bb(a) { return JSON.stringify(a.bbox[0]) + ".." + JSON.stringify(a.bbox[1]); }
function __same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

function __summary(before, after, pm, np0, np1) {
  var lines = [], groups = {}, order = [];
  Object.keys(after).forEach(function (n) {
    if (before[n]) return;
    var a = after[n], key = JSON.stringify([a.volume, a.faces, __size(a)]);
    if (!groups[key]) { groups[key] = []; order.push(key); }
    groups[key].push(n);
  });
  order.forEach(function (key) {
    var names = groups[key], a0 = after[names[0]];
    if (names.length >= 3 && a0.bbox[0] !== null) {
      lines.push("+ " + names.length + " alike (" + names[0] + " .. " + names[names.length - 1] + "): vol " + a0.volume + " each, faces " + a0.faces +
        ", size " + JSON.stringify(__size(a0)) + ", min corners " + names.map(function (n) { return JSON.stringify(after[n].bbox[0]); }).join(" ") + __in(pm, names));
    } else names.forEach(function (n) {
      lines.push("+ " + n + ": vol " + after[n].volume + "  bbox " + __bb(after[n]) + "  faces " + after[n].faces + __in(pm, [n]));
    });
  });
  Object.keys(after).forEach(function (n) {
    var b = before[n], a = after[n];
    if (b && !__same(a, b)) lines.push("~ " + n + ": vol " + b.volume + " -> " + a.volume + "  bbox " + __bb(a) + "  faces " + a.faces + __in(pm, [n]));
  });
  var gone = Object.keys(before).filter(function (n) { return !after[n]; });
  if (gone.length > 4) lines.push("- " + gone.length + " bodies gone: " + gone.join(", "));
  else gone.forEach(function (n) { lines.push("- " + n + " (gone)"); });
  var total = 0, names = Object.keys(after);
  names.forEach(function (n) { total += after[n].volume || 0; });
  total = Math.round(total * 1000) / 1000;
  if (np0 !== np1) lines.push("parts: " + np0 + " -> " + np1);
  lines.push((lines.length ? "bodies now: " : "no geometry changed; bodies: ") + names.length + ", total volume " + total);
  return lines;
}

function __paintLines(after) {
  var groups = {}, order = [];
  Object.keys(__painted).forEach(function (n) {
    if (!after[n]) return;
    var h = __painted[n];
    if (!groups[h]) { groups[h] = []; order.push(h); }
    groups[h].push(n);
  });
  return order.map(function (h) { return "colour " + h + ": " + groups[h].join(", "); });
}

function __begin(progress) {
  __prog = !!progress;
  globalThis.__before = __measureAll();
  globalThis.__parts0 = __partMap()[1];
}
function __end(value) {
  if (__openSketch) __openSketch._finish();
  var reply = value && typeof value === "object" && ("created_bodies" in value || "changed_bodies" in value || "removed_bodies" in value);
  if (value !== undefined && value !== null && !reply && !(value instanceof Feature) && !(value instanceof Sketch)) {
    var s = __fmt(value);
    __out.push(s.length > 4000 ? s.slice(0, 4000) + " ..." : s);
  }
  var pm = __partMap(), lines = [], after = __measureAll();
  if (__out.length) lines = lines.concat(__out);
  lines = lines.concat(__notes);
  lines = lines.concat(__paintLines(after));
  lines = lines.concat(__summary(__before, after, pm[0], __parts0, pm[1]));
  return lines;
}

function __new(name) {
  var r = __raw("file.new", name ? { name: name } : {});
  return ["new empty design '" + r.name + "'; every run from now on builds in it"];
}

function __bline(n, a) { return n + " (vol " + a.volume + ", bbox " + __bb(a) + ", faces " + a.faces + ")"; }
function __design() {
  var m = __measureAll(), pm = __partMap(), comps = pm[2] || [], names = Object.keys(m), total = 0;
  names.forEach(function (n) { total += m[n].volume || 0; });
  var lines = [names.length + " bodies, " + Math.max(comps.length - 1, 0) + " parts, total volume " + Math.round(total * 1000) / 1000];
  var rootC = comps.filter(function (c) { return c.parent === null || c.parent === undefined; })[0];
  if (rootC && rootC.bodies && rootC.bodies.length)
    lines.push("top level: " + rootC.bodies.filter(function (b) { return m[b]; }).map(function (b) { return __bline(b, m[b]); }).join("; "));
  var groups = {}, order = [];
  comps.forEach(function (c) {
    if (c === rootC) return;
    var bs = (c.bodies || []).filter(function (b) { return m[b]; });
    var sig = JSON.stringify(bs.map(function (b) { return [m[b].volume, m[b].faces, __size(m[b])]; }));
    if (!groups[sig]) { groups[sig] = []; order.push(sig); }
    groups[sig].push([c.name, bs]);
  });
  order.forEach(function (sig) {
    var mem = groups[sig];
    if (mem.length >= 3) {
      var sizes = JSON.parse(sig).map(function (s) { return "vol " + s[0] + ", faces " + s[1] + ", size " + JSON.stringify(s[2]); }).join("; ") || "no bodies";
      lines.push(mem.length + " alike parts (" + mem[0][0] + " .. " + mem[mem.length - 1][0] + "), each: " + sizes + "; min corners " +
        mem.map(function (x) { return x[1].length ? x[0] + ":" + JSON.stringify(m[x[1][0]].bbox[0]) : x[0]; }).join(" "));
    } else mem.forEach(function (x) {
      lines.push("part " + x[0] + ": " + (x[1].map(function (b) { return __bline(b, m[b]); }).join("; ") || "no bodies"));
    });
  });
  if (!comps.length) names.forEach(function (n) { lines.push(__bline(n, m[n])); });
  return lines;
}
