sketch('XY').polygon([0, 0], 6, 24 / Math.sqrt(3)).extrude(10, {name: 'Spacer'});
cylinder(10, {d: 12, op: 'cut'});
