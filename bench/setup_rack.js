// The design the three edit tasks start from: the JavaScript form of the "setup" field of
// tasks/edit.json (scx Python). Run by the proxy before the model's first call, in both arms.
const corners = [[0, 0], [280, 0], [0, 180], [280, 180]];
corners.forEach(([x, y], i) => part(`P${i + 1}`, () => box(20, 20, 400, {at: [x, y, 0], name: `P${i + 1}`})));
[50, 150, 250, 350].forEach((z, i) => part(`Shelf${i + 1}`, () => {
  box(300, 200, 10, {at: [0, 0, z], name: `Shelf${i + 1}`});
  for (const [x, y] of corners) box(20, 20, 10, {at: [x, y, z], op: 'cut'});
}));
part('Board', () => {
  box(100, 80, 1.6, {at: [100, 60, 70], name: 'Board'});
  for (const y of [70, 100, 130]) for (const x of [110, 130, 150, 170, 190]) hole([x, y, 71.6], 3.2);
});
let i = 0;
for (const y of [70, 100, 130]) for (const x of [110, 130, 150, 170, 190]) {
  i += 1;
  part(`S${i}`, () => {
    cylinder(10, {d: 6, at: [x, y, 60], name: `S${i}`});
    hole([x, y, 70], 3);
  });
}
