part('Base', () => {
  box(60, 40, 20, {name: 'Base'});
  for (const x of [10, 50]) hole([x, 20, 20], 5, {depth: 15});
});
part('Lid', () => {
  box(60, 40, 5, {at: [0, 0, 20], name: 'Lid'});
  for (const x of [10, 50]) hole([x, 20, 25], 5);
});
part('Pin1', () => cylinder(20, {d: 5, at: [10, 20, 5], name: 'Pin1'}));
part('Pin2', () => cylinder(20, {d: 5, at: [50, 20, 5], name: 'Pin2'}));
