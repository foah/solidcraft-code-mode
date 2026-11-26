const holes = [];
for (let i = 0; i < 8; i++) holes.push([47.5 * Math.cos(i * Math.PI / 4), 47.5 * Math.sin(i * Math.PI / 4)]);
const flange = (name, z) => part(name, () => {
  cylinder(12, {d: 120, at: [0, 0, z], name});
  cylinder(12, {d: 50, at: [0, 0, z], op: 'cut'});
  for (const [x, y] of holes) cylinder(12, {d: 10, at: [x, y, z], op: 'cut'});
});
flange('FlangeA', 0);
part('Gasket', () => { cylinder(2, {d: 80, at: [0, 0, 12], name: 'Gasket'}); cylinder(2, {d: 50, at: [0, 0, 12], op: 'cut'}); });
flange('FlangeB', 14);
holes.forEach(([x, y], i) => part(`B${i + 1}`, () => cylinder(36, {d: 10, at: [x, y, -5], name: `B${i + 1}`})));
