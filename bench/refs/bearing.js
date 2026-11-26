part('Housing', () => {
  box(80, 50, 40, {name: 'Housing'});
  cylinder(80, {d: 30, axis: 'X', at: [0, 25, 20], op: 'cut'});
  for (const [x, y] of [[10, 6], [70, 6], [10, 44], [70, 44]]) cylinder(40, {d: 6, at: [x, y, 0], op: 'cut'});
});
part('Shaft', () => cylinder(120, {d: 30, axis: 'X', at: [-20, 25, 20], name: 'Shaft'}));
part('CollarL', () => { cylinder(10, {d: 40, axis: 'X', at: [-12, 25, 20], name: 'CollarL'}); cylinder(10, {d: 30, axis: 'X', at: [-12, 25, 20], op: 'cut'}); });
part('CollarR', () => { cylinder(10, {d: 40, axis: 'X', at: [82, 25, 20], name: 'CollarR'}); cylinder(10, {d: 30, axis: 'X', at: [82, 25, 20], op: 'cut'}); });
