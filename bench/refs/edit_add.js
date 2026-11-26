const corners = [[0, 0], [280, 0], [0, 180], [280, 180]];
corners.forEach(([x, y], i) => box(20, 20, 50, {at: [x, y, 400], op: 'join', into: `P${i + 1}`}));
part('Shelf5', () => { box(300, 200, 10, {at: [0, 0, 430], name: 'Shelf5'}); for (const [x, y] of corners) box(20, 20, 10, {at: [x, y, 430], op: 'cut'}); });
