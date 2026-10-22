import {bundle} from '@remotion/bundler';
import {openBrowser, renderStill, selectComposition} from '@remotion/renderer';
import {mkdir, readFile} from 'node:fs/promises';
import path from 'node:path';

const root = path.resolve(import.meta.dirname, '..');
const timing = JSON.parse(await readFile(path.join(root, 'src/timing.json'), 'utf8'));
const browserExecutable = process.env.REMOTION_BROWSER_EXECUTABLE || undefined;
const serveUrl = await bundle({entryPoint: path.join(root, 'src/index.ts')});
const browser = await openBrowser('chrome', {browserExecutable});
const directory = path.join(root, 'out/checks');
await mkdir(directory, {recursive: true});
try {
  const composition = await selectComposition({serveUrl, id: 'BookKeeperJA', puppeteerInstance: browser});
  if (composition.durationInFrames !== timing.durationInFrames) throw new Error('Timeline and narration durations differ.');
  for (const scene of timing.scenes) {
    const samples = [Math.min(scene.durationInFrames - 1, 3 * timing.fps)];
    if (scene.id === 'routing') samples.push(14 * timing.fps);
    if (scene.id === 'practice') samples.push(Math.ceil(scene.captions[4].startMs / 1000 * timing.fps) + timing.fps);
    for (let i = 0; i < samples.length; i++) {
      await renderStill({serveUrl, composition, puppeteerInstance: browser, frame: scene.startFrame + samples[i], output: path.join(directory, `${scene.id}-${i + 1}.png`)});
      console.log(`Checked render: ${scene.id} ${i + 1}`);
    }
  }
} finally {
  await browser.close({silent: true});
}
