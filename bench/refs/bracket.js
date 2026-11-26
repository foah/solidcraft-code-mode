box(80, 40, 6, {name: 'Bracket'});
box(80, 6, 50, {at: [0, 34, 0], op: 'join'});
fillet(edges('Bracket').filter(e => Math.abs(e.mid[1] - 34) < 0.01 && Math.abs(e.mid[2] - 6) < 0.01), 5);
for (const x of [20, 60]) sketch('XY').slot([x, 17], 20, 6, 0).extrude(6, {op: 'cut'});
