for (let i = 1; i <= 4; i++) cylinder(10, {d: 6, at: [150, 170, [50, 150, 250, 350][i - 1]], op: 'cut', into: `Shelf${i}`});
remove(['S1', 'S15']);
