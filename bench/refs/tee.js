cylinder(100, {d: 30, axis: 'X', at: [-50, 0, 0], name: 'Tee'});
cylinder(50, {d: 30, axis: 'Y', op: 'join'});
cylinder(100, {d: 24, axis: 'X', at: [-50, 0, 0], op: 'cut'});
cylinder(50, {d: 24, axis: 'Y', op: 'cut'});
