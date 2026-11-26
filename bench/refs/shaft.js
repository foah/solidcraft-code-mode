cylinder(30, {d: 20, axis: 'X', name: 'Shaft'});
cylinder(40, {d: 30, axis: 'X', at: [30, 0, 0], op: 'join'});
cylinder(25, {d: 16, axis: 'X', at: [70, 0, 0], op: 'join'});
chamfer(edges('Shaft').filter(e => Math.abs(e.mid[0]) < 0.01 || Math.abs(e.mid[0] - 95) < 0.01).filter(e => e.length > 1), 1);
