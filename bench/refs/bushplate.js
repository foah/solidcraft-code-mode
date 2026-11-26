box(90, 90, 10, {center: [0, 0, 5], name: 'Bushplate'});
cylinder(10, {d: 30, op: 'cut'});
for (let i = 0; i < 8; i++) cylinder(10, {d: 6, at: [33 * Math.cos(i * Math.PI / 4), 33 * Math.sin(i * Math.PI / 4), 0], op: 'cut'});
