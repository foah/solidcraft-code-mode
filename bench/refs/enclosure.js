box(100, 60, 40, {name: 'Enclosure'});
fillet(edges('Enclosure').filter(e => Math.abs(e.mid[2] - 20) < 0.01), 5);
hollow(2.5, {open: 'top'});
for (const [x, y] of [[8, 8], [92, 8], [8, 52], [92, 52]]) cylinder(37.5, {d: 8, at: [x, y, 2.5], op: 'join'});
for (const [x, y] of [[8, 8], [92, 8], [8, 52], [92, 52]]) hole([x, y, 40], 3, {depth: 30});
hole([50, 0, 20], 10, {depth: 2.5});
