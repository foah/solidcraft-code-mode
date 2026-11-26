part('Pin', () => cylinder(30, {d: 10, name: 'Pin'}));
for (let i = 1; i <= 5; i++) part(`W${i}`, () => { cylinder(2, {d: 20, at: [0, 0, 2 * (i - 1)], name: `W${i}`}); cylinder(2, {d: 10, at: [0, 0, 2 * (i - 1)], op: 'cut'}); });
