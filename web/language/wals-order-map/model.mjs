export const FEATURES = ['81A', '85A'];
export const colors = {
  '81A': ['#f3c75b', '#72c8f2', '#e88c76', '#bf99ee', '#a9d672', '#f787bd', '#c5c9cb'],
  '85A': ['#f3c75b', '#72c8f2', '#ec9075', '#c5c9cb', '#b695ee']
};
export function scopeRows(rows, { area = '', family = '', sample = 'all' } = {}) {
  return rows.filter(
    (r) =>
      (!area || r.area === area) &&
      (!family || r.family === family) &&
      (sample === 'all' || r[sample] === true)
  );
}
export function crossTable(rows) {
  const cells = Array.from({ length: 7 }, () => Array(5).fill(0)),
    counts = { '81A': Array(7).fill(0), '85A': Array(5).fill(0) };
  let paired = 0;
  for (const row of rows) {
    const a = row.values['81A']?.code,
      b = row.values['85A']?.code;
    if (a) counts['81A'][a - 1]++;
    if (b) counts['85A'][b - 1]++;
    if (a && b) {
      cells[a - 1][b - 1]++;
      paired++;
    }
  }
  return { cells, counts, paired };
}
export function mapRows(rows, feature, code, pair) {
  return rows.filter(
    (r) =>
      r.values[feature] &&
      (!code || r.values[feature].code === code) &&
      (!pair || (r.values['81A']?.code === pair[0] && r.values['85A']?.code === pair[1]))
  );
}
export const radians = Math.PI / 180;
export function wrap(longitude) {
  return ((((longitude + 180) % 360) + 360) % 360) - 180;
}
export function project(lon, lat, view, width, height) {
  const x = width / 2,
    y = height / 2;
  if (view.projection === 'flat') {
    const s = Math.min(width / 360, height / 180) * view.zoom;
    return [x + wrap(lon - view.lon) * s, y - (lat - view.lat) * s, true];
  }
  const r = Math.min(width, height) * 0.46 * view.zoom,
    phi = lat * radians,
    phi0 = view.lat * radians,
    d = wrap(lon - view.lon) * radians;
  const depth = Math.sin(phi0) * Math.sin(phi) + Math.cos(phi0) * Math.cos(phi) * Math.cos(d);
  return [
    x + r * Math.cos(phi) * Math.sin(d),
    y - r * (Math.cos(phi0) * Math.sin(phi) - Math.sin(phi0) * Math.cos(phi) * Math.cos(d)),
    depth >= -1e-12
  ];
}
export function globeLocation(east, north, lon, lat) {
  const d = east * east + north * north;
  if (d > 1) return null;
  const front = Math.sqrt(Math.max(0, 1 - d)),
    p = lat * radians;
  return [
    wrap(lon + Math.atan2(east, front * Math.cos(p) - north * Math.sin(p)) / radians),
    Math.asin(Math.max(-1, Math.min(1, north * Math.cos(p) + front * Math.sin(p)))) / radians
  ];
}
export const roleNames = { S: 'subject', O: 'object', V: 'verb' };
export function orderClues(order) {
  if (!/^(?:SOV|SVO|VSO|VOS|OVS|OSV)$/.test(order)) throw Error('A dominant order is required.');
  const [a, b, c] = order;
  return [
    'The ' + roleNames[a] + ' precedes the ' + roleNames[b] + '.',
    'The ' + roleNames[b] + ' precedes the ' + roleNames[c] + '.'
  ];
}
