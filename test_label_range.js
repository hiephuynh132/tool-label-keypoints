const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('edit_keypoints.html', 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
new vm.Script(source);
const names = ['resetDefaultIndexRange', 'updateIndexRangeBounds', 'getLabelRange', 'goPrevFrame', 'goNextFrame'];
const functions = names.map(name => {
  const start = source.search(new RegExp('    (async )?function ' + name + '\\('));
  assert.ok(start >= 0, name);
  return source.slice(start, source.indexOf('\n    }', start) + 6);
}).join('\n');
const fields = {useIndexRange: {checked: true}, rangeStartIdx: {value: '0'}, rangeEndIdx: {value: '0'}};
const context = {
  images: [], currentImageIndex: 0, pendingViewState: null,
  $id: id => fields[id], isAutoSaveEnabled: () => false,
  captureCurrentViewState: () => null, selectImageByMode: async () => {}
};
vm.createContext(context);
vm.runInContext(functions, context);
(async () => {
  for (const [count, start, end] of [[0,0,0], [1,0,0], [2,0,1], [5,1,3], [100,20,79], [101,20,80]]) {
    context.images = Array(count).fill('frame');
    context.resetDefaultIndexRange();
    assert.deepEqual(Array.from(context.getLabelRange()), [start, end]);
    if (!count) continue;
    context.currentImageIndex = start;
    await context.goPrevFrame();
    assert.equal(context.currentImageIndex, start);
    await context.goNextFrame(count);
    assert.equal(context.currentImageIndex, end);
    await context.goNextFrame();
    assert.equal(context.currentImageIndex, end);
  }
  fields.useIndexRange.checked = false;
  context.currentImageIndex = 80;
  await context.goNextFrame(100);
  assert.equal(context.currentImageIndex, 100);
  await context.goPrevFrame(200);
  assert.equal(context.currentImageIndex, 0);
  console.log('JavaScript syntax, default range and navigation checks passed');
})().catch(error => { console.error(error); process.exitCode = 1; });
