const radians = Math.PI / 180;
const metresPerFoot = 0.3048;
// GRS 80 reference ellipsoid used by NAD 83.
const semimajor = 6378137;
const flattening = 1 / 298.257222101;
const eccentricitySquared = flattening * (2 - flattening);
const angle = ([d, m, s]) => (d + m / 60 + s / 3600) * radians;

function ellipsoidPoint(lat, lon) {
  const normal = semimajor / Math.sqrt(1 - eccentricitySquared * Math.sin(lat) ** 2);
  return [
    normal * Math.cos(lat) * Math.cos(lon),
    normal * Math.cos(lat) * Math.sin(lon),
    normal * (1 - eccentricitySquared) * Math.sin(lat),
  ];
}

export function surveyStations(source) {
  const lat = angle(source.peak.latitudeN),
    lon = -angle(source.peak.longitudeW);
  const origin = ellipsoidPoint(lat, lon);
  return source.stations.map((station) => {
    const p = ellipsoidPoint(angle(station.latitudeN), -angle(station.longitudeW));
    const [x, y, z] = p.map((value, i) => value - origin[i]);
    const east = -Math.sin(lon) * x + Math.cos(lon) * y;
    const north = -Math.sin(lat) * (Math.cos(lon) * x + Math.sin(lon) * y) + Math.cos(lat) * z;
    const horizontal = Math.hypot(east, north);
    const axis = station.markM + station.instrumentM;
    const target = source.peak.heightM + source.peak.reflectorM;
    return {
      ...station,
      east,
      north,
      horizontal,
      axis,
      target,
      targetAngle: Math.atan2(target - axis, horizontal) / radians,
    };
  });
}

export function sight(station, angleDeg, reflectorM) {
  const theta = angleDeg * radians;
  const rise = station.horizontal * Math.tan(theta);
  const heightAtTower = station.axis + rise;
  return {
    rise,
    heightAtTower,
    peak: heightAtTower - reflectorM,
    slope: Math.hypot(station.horizontal, rise),
    miss: heightAtTower - station.target,
  };
}

// The eight shaft corners and apex use metre coordinates in the same axes as the survey.
export function monument(source) {
  const ring = (widthFt, height) => {
    const half = (metresPerFoot * widthFt) / 2;
    return [
      [-half, -half, height],
      [half, -half, height],
      [half, half, height],
      [-half, half, height],
    ];
  };
  return [
    ...ring(source.shape.baseWidthFt, 0),
    ...ring(source.shape.shaftTopWidthFt, source.shape.shaftHeightFt * metresPerFoot),
    [0, 0, source.peak.heightM],
  ];
}
