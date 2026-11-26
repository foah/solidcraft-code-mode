cylinder(10, {d: 80, name: 'Flange'});
cylinder(20, {d: 40, at: [0, 0, 10], op: 'join'});
cylinder(30, {d: 20, op: 'cut'});
for (let i = 0; i < 6; i++) {
  const a = i * Math.PI / 3;
  cylinder(10, {d: 8, at: [30 * Math.cos(a), 30 * Math.sin(a), 0], op: 'cut'});
}
