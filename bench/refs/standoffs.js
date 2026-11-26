part('Board', () => {
  box(100, 80, 1.6, {at: [0, 0, 10], name: 'Board'});
  for (const y of [10, 40, 70]) for (const x of [10, 30, 50, 70, 90]) hole([x, y, 11.6], 3.2);
});
const pts = [];
for (const y of [10, 40, 70]) for (const x of [10, 30, 50, 70, 90]) pts.push([x, y]);
pts.forEach(([x, y], i) => part(`S${i + 1}`, () => { cylinder(10, {d: 6, at: [x, y, 0], name: `S${i + 1}`}); cylinder(10, {d: 3, at: [x, y, 0], op: 'cut'}); }));
