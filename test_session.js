const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync('edit_keypoints.html', 'utf8');
assert.ok(!html.includes('btnLoadCurrentVsl'));
assert.ok(!html.includes('loadCurrentVsl'));
assert.ok(!html.includes('btnLoadPaths'));
assert.ok(!html.includes('id="jsonPath"'));
assert.ok(!html.includes('id="imagePath"'));
const source = html.slice(html.indexOf('    const SESSION_KEY'), html.indexOf('    const PRODUCT_TOUR_STEPS'));
const storage = new Map();
const controls = {};
for (const id of ['useIndexRange', 'showSkeleton', 'showLabels', 'showReference', 'autoSaveEnabled']) controls[id] = {type: 'checkbox', checked: true};
for (const id of ['rangeStartIdx', 'rangeEndIdx', 'tickStart', 'tickEnd', 'dataFolder', 'outputDir']) controls[id] = {type: 'text', value: ''};
controls.rangeStartIdx.value = '30';
controls.rangeEndIdx.value = '60';
controls.outputDir.value = 'sample_labeled';
controls.dataFolder.value = 'sample';
let selectedFrame;
const context = {
  localStorage: {getItem: key => storage.get(key) || null, setItem: (key, value) => storage.set(key, value)},
  document: {addEventListener() {}}, window: {addEventListener() {}},
  setTimeout, clearTimeout, $id: id => controls[id],
  config: {custom_json_parent: 'sample', custom_image_parent: '', run: 'second'},
  currentImageId: 'second_42.png', selectedToSave: new Set(['second_42.png', 'deleted.png']),
  filterMode: 'left_hand', FILTER_RANGES: {all: [], left_hand: []},
  REFERENCE_PRESETS: [{file: 'left_hand.jpg'}], referenceIndex: 0,
  referenceExpanded: false, bubbleX: 20, bubbleY: 40, referencePanelWidth: 250, referencePanelHeight: 300,
  captureCurrentViewState: () => ({zoomLevel: 2, centerX: 10, centerY: 15}),
  updateFilterLabel() {}, selectReferenceByFile() {}, clampReferencePanelSize() {},
  applyReferencePanelSize() {}, setBubblePosition() {}, toggleReferencePanel() {},
  updateIndexRangeBounds() {}, refreshImgListCheckboxes() {}, refreshSavedStateMarkers: async () => {}, setStatus() {},
  selectImageByMode: async frame => { selectedFrame = frame; },
  loadRunsCustom: async run => {
    assert.equal(run, 'second');
    context.config.run = run;
    context.runs = ['first', 'second'];
    context.images = ['second_42.png'];
    controls.rangeStartIdx.value = '0';
    controls.rangeEndIdx.value = '0';
  }
};
vm.createContext(context);
vm.runInContext(source, context);
(async () => {
  vm.runInContext('restoringSession = false; saveSession()', context);
  const saved = context.readSession();
  assert.equal(saved.run, 'second');
  assert.equal(saved.frame, 'second_42.png');
  assert.equal(saved.outputDir, 'sample_labeled');
  assert.equal(saved.filterMode, 'left_hand');
  context.config = {};
  context.selectedToSave = new Set();
  context.filterMode = 'all';
  await context.restoreSession(saved);
  assert.equal(selectedFrame, 'second_42.png');
  assert.equal(controls.rangeStartIdx.value, '30');
  assert.equal(controls.rangeEndIdx.value, '60');
  assert.equal(context.filterMode, 'left_hand');
  assert.equal(context.config.custom_json_parent, 'sample');
  assert.equal(controls.dataFolder.value, 'sample');
  assert.deepEqual(Array.from(context.selectedToSave), ['second_42.png']);
  storage.set('kp_editor_session_v1', '{broken');
  assert.equal(context.readSession(), null);
  storage.set('kp_editor_session_v1', JSON.stringify({version: 2}));
  assert.equal(context.readSession(), null);
  console.log('Session save/restore, video/frame selection and stale frame checks passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
