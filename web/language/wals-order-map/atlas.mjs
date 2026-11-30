import { colors, globeLocation, project, wrap } from './model.mjs';

const textureWidth = 1800,
  textureHeight = 900;
function textureCanvas() {
  const c = document.createElement('canvas');
  c.width = textureWidth;
  c.height = textureHeight;
  return c;
}
function coastTexture(polygons) {
  const c = textureCanvas(),
    g = c.getContext('2d');
  g.fillStyle = '#163743';
  g.fillRect(0, 0, c.width, c.height);
  g.fillStyle = '#71826d';
  for (const polygon of polygons) {
    g.beginPath();
    for (const ring of polygon)
      ring.forEach(([lon, lat], i) => {
        const x = ((lon + 180) * c.width) / 360,
          y = ((90 - lat) * c.height) / 180;
        if (!i) g.moveTo(x, y);
        else g.lineTo(x, y);
        if (i === ring.length - 1) g.closePath();
      });
    g.fill('evenodd');
  }
  return c;
}
export function atlasMap(canvas, data, onPick, onCamera) {
  const g = canvas.getContext('2d'),
    coast = coastTexture(data.land);
  let satellite,
    base = 'coast',
    rows = [],
    feature = '81A',
    selected = null,
    points = [],
    bg = null,
    bgKey = '',
    queued = false;
  let sampled;
  function readSurface(texture, radius) {
    const nativeWidth = texture.width;
    const required = Math.min(nativeWidth, Math.ceil(2 * Math.PI * radius));
    const level = Math.min(
      nativeWidth,
      [900, 1800, 3600, 5400].find((n) => n >= required) || nativeWidth
    );
    if (sampled?.texture === texture && sampled.width === level) return sampled;
    const buffer = document.createElement('canvas');
    buffer.width = level;
    buffer.height = Math.round((level * texture.height) / nativeWidth);
    const ctx = buffer.getContext('2d', { willReadFrequently: true });
    ctx.drawImage(texture, 0, 0, buffer.width, buffer.height);
    sampled = {
      texture,
      width: buffer.width,
      height: buffer.height,
      data: ctx.getImageData(0, 0, buffer.width, buffer.height).data
    };
    buffer.width = 0;
    buffer.height = 0;
    return sampled;
  }
  const state = { projection: 'flat', lon: 0, lat: 0, zoom: 1 };
  function background(w, h) {
    const texture = base === 'satellite' && satellite ? satellite : coast;
    const key = [
      w,
      h,
      base,
      texture === satellite,
      state.projection,
      state.lon,
      state.lat,
      state.zoom
    ].join('/');
    if (bgKey === key) return bg;
    bg = document.createElement('canvas');
    bg.width = w;
    bg.height = h;
    const ctx = bg.getContext('2d');
    ctx.fillStyle = '#0b1a20';
    ctx.fillRect(0, 0, w, h);
    if (state.projection === 'flat') {
      const s = Math.min(w / 360, h / 180) * state.zoom,
        bw = 360 * s,
        bh = 180 * s;
      const left = w / 2 - (180 + state.lon) * s,
        top = h / 2 - (90 - state.lat) * s;
      for (let rep = Math.floor(-left / bw); left + rep * bw < w; rep++)
        ctx.drawImage(texture, left + rep * bw, top, bw, bh);
    } else {
      const r = Math.min(w, h) * 0.46 * state.zoom;
      const { width: textureWidth, height: textureHeight, data: source } = readSurface(texture, r);
      const dest = ctx.getImageData(0, 0, w, h);
      for (let y = Math.max(0, Math.floor(h / 2 - r)); y < Math.min(h, Math.ceil(h / 2 + r)); y++) {
        const north = (h / 2 - y - 0.5) / r;
        for (let x = Math.max(0, Math.floor(w / 2 - r)); x < Math.min(w, Math.ceil(w / 2 + r)); x++) {
          const east = (x + 0.5 - w / 2) / r,
            point = globeLocation(east, north, state.lon, state.lat);
          if (!point) continue;
          const tx = Math.min(textureWidth - 1, Math.floor(((point[0] + 180) / 360) * textureWidth));
          const ty = Math.max(
            0,
            Math.min(textureHeight - 1, Math.floor(((90 - point[1]) / 180) * textureHeight))
          );
          const idx = 4 * (ty * textureWidth + tx),
            target = 4 * (y * w + x),
            shade = 0.8 + 0.2 * Math.sqrt(Math.max(0, 1 - east * east - north * north));
          for (let k = 0; k < 3; k++) dest.data[target + k] = source[idx + k] * shade;
        }
      }
      ctx.putImageData(dest, 0, 0);
    }
    // Graticules use the same forward projection as the language records.
    ctx.strokeStyle = 'rgba(208,229,229,.22)';
    ctx.lineWidth = 1;
    const line = (pts) => {
      let prev = null;
      ctx.beginPath();
      for (const [lon, lat] of pts) {
        const p = project(lon, lat, state, w, h);
        if (!p[2]) {
          prev = null;
          continue;
        }
        if (!prev || Math.abs(prev[0] - p[0]) > w / 2) ctx.moveTo(...p.slice(0, 2));
        else ctx.lineTo(...p.slice(0, 2));
        prev = p;
      }
      ctx.stroke();
    };
    for (let lat = -60; lat <= 60; lat += 30)
      line(Array.from({ length: 181 }, (_, i) => [-180 + 2 * i, lat]));
    for (let lon = -180; lon < 180; lon += 30)
      line(Array.from({ length: 91 }, (_, i) => [lon, -90 + 2 * i]));
    bgKey = key;
    return bg;
  }
  function render() {
    queued = false;
    const w = Math.max(1, Math.round(canvas.clientWidth)),
      h = Math.max(1, Math.round(canvas.clientHeight));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    g.drawImage(background(w, h), 0, 0);
    points = [];
    for (const row of rows) {
      const [x, y, front] = project(row.lon, row.lat, state, w, h);
      if (!front || x < 0 || x > w || y < 0 || y > h) continue;
      points.push({ row, x, y });
      g.beginPath();
      g.arc(x, y, state.zoom > 2 ? 3.8 : 2.7, 0, 2 * Math.PI);
      g.fillStyle = colors[feature][row.values[feature].code - 1];
      g.fill();
      g.strokeStyle = '#1b272a';
      g.lineWidth = 0.7;
      g.stroke();
    }
    const picked = points.find((p) => p.row.id === selected);
    if (picked) {
      g.beginPath();
      g.arc(picked.x, picked.y, 7.5, 0, 2 * Math.PI);
      g.lineWidth = 3;
      g.strokeStyle = '#172025';
      g.stroke();
      g.lineWidth = 1.6;
      g.strokeStyle = '#fff';
      g.stroke();
    }
    onCamera({
      lon: state.lon,
      lat: state.lat,
      zoom: state.zoom,
      projection: state.projection,
      displayed: points.length,
      total: rows.length
    });
  }
  const schedule = () => {
    if (!queued) {
      queued = true;
      requestAnimationFrame(render);
    }
  };
  function pan(dx, dy) {
    const factor =
      state.projection === 'flat'
        ? 1 / (Math.min(canvas.width / 360, canvas.height / 180) * state.zoom)
        : 115 / (Math.min(canvas.width, canvas.height) * 0.46 * state.zoom);
    state.lon = wrap(state.lon - dx * factor);
    state.lat = Math.max(-89.9, Math.min(89.9, state.lat + dy * factor));
    schedule();
  }
  let drag = null;
  canvas.addEventListener('pointerdown', (e) => {
    drag = { x: e.clientX, y: e.clientY, travel: 0 };
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x,
      dy = e.clientY - drag.y;
    drag.travel += Math.abs(dx) + Math.abs(dy);
    drag.x = e.clientX;
    drag.y = e.clientY;
    if (drag.travel > 3) pan(dx, dy);
  });
  canvas.addEventListener('pointercancel', () => {
    drag = null;
  });
  canvas.addEventListener('pointerup', (e) => {
    if (!drag) return;
    const click = drag.travel < 5;
    drag = null;
    if (!click) return;
    const rect = canvas.getBoundingClientRect(),
      x = e.clientX - rect.left,
      y = e.clientY - rect.top;
    const nearby = points
      .map((p) => ({ row: p.row, d: Math.hypot(x - p.x, y - p.y) }))
      .filter((p) => p.d <= 10)
      .sort((a, b) => a.d - b.d || a.row.id.localeCompare(b.row.id));
    onPick(nearby.map((p) => p.row));
  });
  canvas.addEventListener('keydown', (e) => {
    const delta = { ArrowLeft: [20, 0], ArrowRight: [-20, 0], ArrowUp: [0, 20], ArrowDown: [0, -20] }[
      e.key
    ];
    if (delta) {
      e.preventDefault();
      pan(...delta);
    }
  });
  new ResizeObserver(schedule).observe(canvas);
  return {
    draw(next, nextFeature, id) {
      rows = next;
      feature = nextFeature;
      selected = id;
      schedule();
    },
    setBase(v) {
      base = v;
      schedule();
    },
    setPhoto(bitmap) {
      satellite?.close();
      satellite = bitmap;
      bgKey = '';
      schedule();
    },
    view(value) {
      state.projection = value;
      schedule();
    },
    zoom(value) {
      state.zoom = value;
      schedule();
    },
    focus(row) {
      if (row) {
        state.lon = row.lon;
        state.lat = row.lat;
        schedule();
      }
    },
    reset() {
      state.lon = 0;
      state.lat = 0;
      state.zoom = 1;
      schedule();
    }
  };
}
