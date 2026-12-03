import { nativeReader, FetchPool, fingerprint, planes } from '../../anatomy/segthy-001/native-volume.mjs';
import { gridBounds, patientPosition, sectionData } from '../liver-segment-assembly/geometry.mjs';
import { surfaceScene } from '../liver-segment-assembly/scene.mjs';

export function openNativeStudy(study) {
  const $ = (id) => document.getElementById(id);
  const fmt = (v, n = 1) => v.toLocaleString('en-US', { maximumFractionDigits: n });
  const { signature, codes, prefix, shape, modality } = study;
  const files = new Map();
  for (const code of codes) {
    const name = 'mesh-' + code + '.gz';
    files.set(name, prefix + name);
  }
  for (let i = 0; i < shape[0]; i += 64)
    for (let j = 0; j < shape[1]; j += 64)
      for (let k = 0; k < shape[2]; k += 64) {
        const name = 'brick-' + i + '-' + j + '-' + k + '.gz';
        files.set(name, prefix + name);
      }
  for (const name of study.initialFiles || []) files.set(name, prefix + name);
  async function read(row, signal) {
    const url = files.get(row.file);
    if (!url) throw Error('Unknown source member');
    const response = await fetch(url, { signal, credentials: 'same-origin', redirect: 'error' });
    if (!response.ok) throw Error('Source unavailable');
    const buf = await response.arrayBuffer();
    if (buf.byteLength !== row.bytes || (await fingerprint(buf)) !== row.sha256)
      throw Error('Source differs');
    const decoded = await new Response(
      new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))
    ).arrayBuffer();
    if ((await fingerprint(decoded)) !== row.decodedSHA256) throw Error('Native samples differ');
    return decoded;
  }
  const referrers = new Set(study.referrers);
  const query = new URLSearchParams(location.search);
  const from = query.get('from');
  if (referrers.has(from) && query.getAll('from').length === 1) {
    $('return').href = '/app/#/radiology/' + from;
    $('return').textContent = study.returnLabel;
  }
  const axesNames = { jk: ['Sagittal', 'A', 'S'], ik: ['Coronal', 'R', 'S'], ij: ['Axial', 'R', 'A'] };
  const panels = new Map(),
    orbit = { yaw: $('yaw'), pitch: $('pitch'), zoom: $('zoom') };
  let record,
    reader,
    byCode,
    selected,
    point,
    bounds,
    regionBounds,
    all,
    scene,
    loading = false,
    meshState = 'idle';
  function element(tag, text) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function makePanel(key) {
    const [name, left, top] = axesNames[key],
      axes = planes[key],
      section = element('section'),
      title = element('h2', name);
    const box = element('div');
    box.className = 'scan-frame';
    const canvas = element('canvas');
    canvas.tabIndex = 0;
    canvas.setAttribute('role', 'img');
    canvas.setAttribute(
      'aria-label',
      name + ' ' + modality + '. Click a voxel to locate it. Arrow keys change the section.'
    );
    const overlay = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    overlay.setAttribute('aria-hidden', 'true');
    const edge = (pos, t) => {
      const n = element('span', t);
      n.className = 'edge ' + pos;
      return n;
    };
    box.append(canvas, overlay, edge('left', left), edge('top', top));
    const label = element('label', 'Display section ' + axes.fixedName + ' ');
    label.htmlFor = 'slice-' + key;
    const idx = element('output'),
      range = element('input');
    range.type = 'range';
    range.id = label.htmlFor;
    range.step = '1';
    range.min = '0';
    range.max = record.shape[axes.normal] - 1;
    label.append(idx, range);
    const status = element('p');
    status.setAttribute('role', 'status');
    const retry = element('button', 'Retry ' + name.toLowerCase() + ' section');
    retry.hidden = true;
    section.dataset.plane = key;
    section.append(title, box, label, status, retry);
    $('planes').append(section);
    const panel = {
      key,
      axes,
      box,
      canvas,
      overlay,
      idx,
      range,
      status,
      retry,
      frame: null,
      drawn: null,
      controller: null,
      requested: null
    };
    range.oninput = () => {
      point[axes.normal] = range.valueAsNumber;
      refresh();
    };
    canvas.onkeydown = (e) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
      e.preventDefault();
      point[axes.normal] = Math.max(
        0,
        Math.min(record.shape[axes.normal] - 1, point[axes.normal] + (e.key === 'ArrowRight' ? 1 : -1))
      );
      refresh();
    };
    canvas.onclick = (e) => {
      if (!panel.drawn) return;
      const rect = canvas.getBoundingClientRect(),
        { width, height } = panel.drawn;
      const x = Math.max(0, Math.min(width - 1, Math.floor(((e.clientX - rect.left) * width) / rect.width)));
      const y = Math.max(
        0,
        Math.min(height - 1, Math.floor(((e.clientY - rect.top) * height) / rect.height))
      );
      point[axes.horizontal] = bounds[1][axes.horizontal] - x;
      point[axes.vertical] = bounds[1][axes.vertical] - y;
      refresh();
    };
    retry.onclick = () => {
      panel.requested = null;
      refresh();
    };
    return panel;
  }
  function displayWindow() {
    const lo = $('black').valueAsNumber,
      hi = $('white').valueAsNumber;
    return Number.isFinite(lo) && hi > lo ? [lo, hi] : null;
  }
  function selection() {
    const filter = $('visible').value;
    return new Set(
      record.labels
        .filter((r) => filter === 'all' || (filter === 'selected' ? r === selected : r.tissue === filter))
        .map((r) => r.code)
    );
  }
  let obliqueCut = null;
  function updateScene() {
    if (!scene) return;
    const p = panels.get($('section').value),
      shown = selection(),
      cut = Number($('cut').value);
    if ($('section').value === 'oblique') {
      const cap = obliqueCut?.(shown);
      scene.setPlane(cap?.data, cap?.pose, shown, cut);
      return;
    }
    let data = p?.drawn;
    if (data && cut && shown.size !== all.size) {
      data = sectionData(
        p.frame,
        bounds,
        record.labels,
        record.spacingMm,
        shown,
        $('display').value,
        displayWindow() || [0, 1]
      );
    }
    // The section geometry and the uploaded texture must describe the same crop.
    scene.update(data, p?.axes, p?.frame?.fixed, shown, cut, bounds);
  }
  function render(p) {
    const win = displayWindow(),
      mode = $('display').value;
    if (!p.frame || (!win && mode !== 'map')) {
      p.drawn = null;
      p.box.hidden = true;
      if (p.frame) p.status.textContent = 'Set white above black.';
      return;
    }
    const d = sectionData(p.frame, bounds, record.labels, record.spacingMm, all, mode, win || [0, 1]);
    p.drawn = d;
    p.canvas.width = d.width;
    p.canvas.height = d.height;
    p.canvas.style.aspectRatio = d.width * p.frame.spacing[0] + ' / ' + d.height * p.frame.spacing[1];
    p.canvas.getContext('2d').putImageData(new ImageData(d.raster, d.width, d.height), 0, 0);
    p.box.hidden = false;
    p.status.textContent = selected
      ? fmt(d.counts[selected.code] * d.pixelArea, 2) +
        ' mm² of ' +
        selected.name.toLowerCase() +
        ' on this section.'
      : 'Native section verified.';
    cursor(p);
  }
  function cursor(p) {
    const d = p.drawn;
    if (!d) return;
    const { horizontal: h, vertical: v } = p.axes;
    const x = bounds[1][h] - point[h] + 0.5,
      y = bounds[1][v] - point[v] + 0.5;
    p.overlay.setAttribute('viewBox', `0 0 ${d.width} ${d.height}`);
    p.overlay.setAttribute('preserveAspectRatio', 'none');
    p.overlay.replaceChildren();
    const path = document.createElementNS(p.overlay.namespaceURI, 'path');
    path.setAttribute('d', `M${x - 7} ${y}h5 m4 0h5 M${x} ${y - 7}v5 m0 4v5`);
    path.setAttribute('stroke', '#ffdb67');
    path.setAttribute('stroke-width', '1.1');
    path.setAttribute('fill', 'none');
    p.overlay.append(path);
  }
  function showProbe() {
    const p = [...panels.values()].find((p) => p.frame && p.frame.fixed === point[p.axes.normal]);
    if (!p) {
      $('voxel').textContent = '';
      return;
    }
    const index = (p.frame.height - 1 - point[p.axes.vertical]) * p.frame.width + point[p.axes.horizontal];
    const code = p.frame.labels[index];
    $('voxel').textContent =
      study.describeSample(record, point, p.frame.image[index]) +
      ' · label ' +
      code +
      ' (' +
      (byCode.get(code)?.name || 'background') +
      ') · RAS ' +
      patientPosition(record.affine, point)
        .map((v) => fmt(v, 2))
        .join(', ') +
      ' mm.';
  }
  // Initial views may also be published as verified native planes to avoid
  // downloading three intersecting slabs on a cold mobile connection.
  async function sourceSection(key, position, signal) {
    const axes = planes[key],
      fixed = position[axes.normal];
    const fast = record.initialSections?.['plane-' + key + '-' + fixed + '.gz'];
    if (!fast) return reader.section(key, position, signal);
    const bytes = new Uint8Array(await read(fast, signal));
    const width = record.shape[axes.horizontal],
      height = record.shape[axes.vertical];
    if (bytes.length !== width * height * 4) throw Error('Incomplete native plane');
    const image = new Int16Array(width * height),
      labels = new Uint8Array(image.length);
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    for (let n = 0; n < image.length; n++) {
      image[n] = view.getInt16(n * 4, true);
      labels[n] = bytes[n * 4 + 2];
    }
    return {
      image,
      labels,
      width,
      height,
      axes,
      fixed,
      position,
      spacing: [record.spacingMm[axes.horizontal], record.spacingMm[axes.vertical]]
    };
  }
  async function refreshPanel(p) {
    const fixed = point[p.axes.normal];
    p.idx.textContent = fixed;
    p.range.value = fixed;
    if (p.frame?.fixed === fixed) {
      cursor(p);
      return;
    }
    if (p.requested === fixed) return;
    p.controller?.abort();
    const controller = new AbortController();
    p.controller = controller;
    p.requested = fixed;
    p.frame = null;
    p.drawn = null;
    p.box.hidden = true;
    p.status.textContent = 'Loading verified ' + modality + ' section…';
    p.retry.hidden = true;
    try {
      const frame = await sourceSection(p.key, [...point], controller.signal);
      if (controller.signal.aborted) return;
      p.frame = frame;
      render(p);
    } catch {
      if (controller.signal.aborted) return;
      p.status.textContent = 'Source section could not be verified.';
      p.retry.hidden = false;
    }
    showProbe();
    if (p.key === $('section').value) updateScene();
  }
  function refresh() {
    study.onPosition?.(record, point, selected);
    for (const p of panels.values()) refreshPanel(p);
    showProbe();
    updateScene();
  }
  function choose(row) {
    selected = row;
    $('object').value = row ? row.code : '';
    $('focus').disabled = !row;
    $('selected-meta').textContent = row
      ? row.name +
        ' · original label ' +
        row.code +
        ' · ' +
        fmt(row.voxelCount, 0) +
        ' mask cells · ' +
        fmt((row.voxelCount * record.spacingMm.reduce((a, b) => a * b)) / 1000, 2) +
        ' mL in the released segmentation.'
      : '';
    point = row ? [...row.focus] : regionBounds[0].map((v, i) => Math.round((v + regionBounds[1][i]) / 2));
    for (const p of panels.values()) if (p.frame?.fixed === point[p.axes.normal]) render(p);
    refresh();
  }
  async function loadModel() {
    if (meshState === 'loading' || meshState === 'ready') return;
    if (!scene) {
      try {
        scene = surfaceScene($('model'), $('model-status'), orbit, regionBounds, record.spacingMm, modality);
      } catch {}
    }
    if (!scene) {
      $('model-status').textContent =
        'WebGL 2 is unavailable. The native ' + modality + ' sections remain available.';
      return;
    }
    meshState = 'loading';
    $('load-model').disabled = true;
    $('model-status').textContent = 'Verifying ' + record.labels.length + ' source surfaces…';
    let next = 0;
    const controller = new AbortController(),
      items = Array(record.labels.length);
    async function worker() {
      while (next < items.length && !controller.signal.aborted) {
        const i = next++,
          row = record.labels[i];
        const bytes = await read(row.mesh, controller.signal);
        const offset = row.mesh.vertices * 12;
        if (bytes.byteLength !== offset + row.mesh.triangles * 12) throw Error('Mesh layout differs');
        items[i] = {
          row,
          positions: new Float32Array(bytes, 0, row.mesh.vertices * 3),
          indices: new Uint32Array(bytes, offset)
        };
      }
    }
    try {
      await Promise.all([worker(), worker(), worker()]);
      scene.setMeshes(items);
      meshState = 'ready';
      $('load-model').hidden = true;
      updateScene();
    } catch {
      controller.abort();
      meshState = 'failed';
      $('load-model').disabled = false;
      $('load-model').textContent = 'Retry 3D surfaces';
      $('model-status').textContent = 'The source surfaces could not be verified.';
    }
  }
  function rebuildFrame() {
    bounds = $('field').value === 'full' ? [[0, 0, 0], record.shape.map((n) => n - 1)] : regionBounds;
    for (const p of panels.values()) render(p);
    updateScene();
  }
  async function start() {
    if (loading) return;
    loading = true;
    $('retry').hidden = true;
    $('load-model').disabled = true;
    try {
      const res = await fetch('manifest.json', { redirect: 'error' });
      if (!res.ok) throw Error();
      const raw = await res.arrayBuffer();
      if ((await fingerprint(raw)) !== signature) throw Error();
      record = JSON.parse(new TextDecoder().decode(raw));
      reader = nativeReader(record, new FetchPool(3), read, 96 * 1024 * 1024);
      byCode = new Map(record.labels.map((r) => [r.code, r]));
      all = new Set(byCode.keys());
      regionBounds = gridBounds(record.labels, record.shape, 8);
      bounds = regionBounds;
      for (const key of Object.keys(axesNames)) panels.set(key, makePanel(key));
      $('object').replaceChildren(
        new Option('Choose a source structure', ''),
        ...record.labels.map((row) => new Option(row.name + ' · code ' + row.code, row.code))
      );
      study.onReady?.(record, {
        read,
        setObliqueCut(build) {
          obliqueCut = build;
          if ($('section').value === 'oblique') updateScene();
        },
        showObliqueCut() {
          $('section').value = 'oblique';
          $('cut').value = '1';
          $('section').dispatchEvent(new Event('change'));
          loadModel();
          $('model').scrollIntoView({block: 'center'});
        },
        select: (code) => choose(byCode.get(code) || null),
        go: (ijk) => {
          if (!ijk.every((v, k) => Number.isInteger(v) && v >= 0 && v < record.shape[k])) return;
          point = [...ijk];
          if (point.some((v, axis) => v < bounds[0][axis] || v > bounds[1][axis])) {
            $('field').value = 'full';
            rebuildFrame();
          }
          refresh();
        }
      });
      const structures = query.getAll('structure'),
        groups = query.getAll('group');
      const requested = structures.length === 1 && byCode.get(Number(structures[0]));
      const valid =
        [...query.keys()].every((k) => ['structure', 'from', 'group', 'view'].includes(k)) &&
        query.getAll('from').length <= 1 &&
        (!from || referrers.has(from)) &&
        query.getAll('view').length <= 1 &&
        (!query.has('view') ||
          query.get('view') === 'model' ||
          study.displayViews?.includes(query.get('view'))) &&
        groups.length <= 1 &&
        (!groups.length || study.groups.includes(groups[0])) &&
        structures.length <= 1 &&
        (!structures.length || (requested && String(requested.code) === structures[0])) &&
        !(structures.length && groups.length);
      const initial = valid
        ? requested || record.labels.find((r) => r.tissue === groups[0]) || byCode.get(study.defaultCode)
        : null;
      if (valid && groups.length) $('visible').value = groups[0];
      if (valid && study.displayViews?.includes(query.get('view'))) $('display').value = query.get('view');
      if (valid && study.focusModel && requested && query.get('view') === 'model')
        $('visible').value = 'selected';
      $('status').textContent = valid
        ? ''
        : 'This link has an unknown or repeated selector. Choose a source structure to inspect.';
      $('source-meta').textContent = study.describeSource(record);
      $('controls').disabled = false;
      $('load-model').disabled = false;
      choose(initial);
      if (valid && query.get('view') === 'model') loadModel();
    } catch {
      $('status').textContent = 'The ' + modality + ' inventory could not be verified.';
      $('retry').hidden = false;
    } finally {
      loading = false;
    }
  }
  $('retry').onclick = start;
  $('object').onchange = () => choose(byCode.get(Number($('object').value)) || null);
  $('focus').onclick = () => choose(selected);
  $('field').onchange = rebuildFrame;
  for (const id of ['display', 'black', 'white'])
    $(id).oninput = () => {
      for (const p of panels.values()) render(p);
      updateScene();
    };
  $('visible').onchange = $('section').onchange = $('cut').onchange = updateScene;
  $('load-model').onclick = loadModel;
  for (const knob of Object.values(orbit)) knob.oninput = () => scene?.draw();
  $('reset').onclick = () => {
    for (const knob of Object.values(orbit)) knob.value = knob.defaultValue;
    scene?.draw();
  };
  const model = $('model');
  let drag = null;
  model.onpointerdown = (e) => {
    drag = { x: e.clientX, y: e.clientY, yaw: orbit.yaw.valueAsNumber, pitch: orbit.pitch.valueAsNumber };
    model.setPointerCapture(e.pointerId);
  };
  model.onpointermove = (e) => {
    if (drag) {
      orbit.yaw.value = ((drag.yaw + e.clientX - drag.x + 540) % 360) - 180;
      orbit.pitch.value = drag.pitch + (e.clientY - drag.y) * 0.4;
      scene?.draw();
    }
  };
  model.onpointerup = model.onpointercancel = () => {
    drag = null;
  };
  model.onkeydown = (e) => {
    const d = {
      ArrowLeft: ['yaw', -5],
      ArrowRight: ['yaw', 5],
      ArrowUp: ['pitch', 5],
      ArrowDown: ['pitch', -5],
      '+': ['zoom', 0.1],
      '-': ['zoom', -0.1]
    }[e.key];
    if (e.key === 'Home') {
      $('reset').click();
      e.preventDefault();
    } else if (d) {
      e.preventDefault();
      orbit[d[0]].value = orbit[d[0]].valueAsNumber + d[1];
      scene?.draw();
    }
  };
  start();
}
