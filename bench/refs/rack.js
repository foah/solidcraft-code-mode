const corners = [[0, 0], [280, 0], [0, 180], [280, 180]];
corners.forEach(([x, y], i) => part(`P${i + 1}`, () => box(20, 20, 400, {at: [x, y, 0], name: `P${i + 1}`})));
[50, 150, 250, 350].forEach((z, i) => part(`Shelf${i + 1}`, () => { box(300, 200, 10, {at: [0, 0, z], name: `Shelf${i + 1}`}); for (const [x, y] of corners) box(20, 20, 10, {at: [x, y, z], op: 'cut'}); }));
