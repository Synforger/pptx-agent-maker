// Drives a headless Chrome through a scenario over the DevTools protocol, for test_window_no_jump.py.
//
// usage: node chrome_frames.mjs <chrome binary> <scenario.json>
// The scenario is { page: <url of the page that holds the frames>, steps: [...] }. A step is one of
//   { do: 'eval',   frame, js }                       run `js` in the frame (a frame is named by its address after the origin)
//   { do: 'state',  frame, js, as }                   run `js` in the frame and keep its value under `as`
//   { do: 'until',  frame, js, timeoutMs }            wait until `js` is true in the frame
//   { do: 'reload', frame }                           load the frame again
//   { do: 'get',    url }                             ask the test for something (= change what the server shows)
//   { do: 'wait',   ms }
//   { do: 'shot',   path }                            write a picture of the page that holds the frames to `path` (a PNG)
// It prints { kept: { as: value }, failed: <what failed, or null> } as JSON.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';

const [chromePath, scenarioPath] = process.argv.slice(2);
const scenario = JSON.parse(fs.readFileSync(scenarioPath, 'utf8'));
const ANSWER_MS = 8000;
// How long Chrome may take to open its debugging port: a cold start on a busy CI runner has taken more than 10 s
const CHROME_START_MS = 25000;
const kept = {};

const freePort = () => new Promise((resolve) => {
  const probe = net.createServer().listen(0, '127.0.0.1', () => { const { port } = probe.address(); probe.close(() => resolve(port)); });
});

const port = await freePort();
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'frames-'));
const chrome = spawn(chromePath, ['--headless=new', '--disable-gpu', `--remote-debugging-port=${port}`,
  `--user-data-dir=${profile}`, '--window-size=1500,900', 'about:blank'], { stdio: 'ignore' });

let failed = null;
try {
  const deadline = Date.now() + CHROME_START_MS;
  let isListening = false;
  while (!isListening && Date.now() < deadline) {
    try { await fetch(`http://127.0.0.1:${port}/json/version`); isListening = true; } catch { await sleep(100); }
  }
  if (!isListening) throw new Error(`Chrome did not open its debugging port within ${CHROME_START_MS / 1000} s`);
  const targets = await (await fetch(`http://127.0.0.1:${port}/json`)).json();
  const socket = new WebSocket(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((resolve) => { socket.onopen = resolve; });
  let counter = 0;
  const answers = new Map();
  const contexts = new Map(); // frame id -> the id of the frame's page context
  socket.onmessage = (message) => {
    const said = JSON.parse(message.data);
    if (said.id && answers.has(said.id)) { answers.get(said.id)(said); answers.delete(said.id); return; }
    if (said.method === 'Runtime.executionContextCreated' && said.params.context.auxData?.isDefault) {
      contexts.set(said.params.context.auxData.frameId, said.params.context.id);
    }
    if (said.method === 'Runtime.executionContextDestroyed') {
      for (const [frame, id] of contexts) if (id === said.params.executionContextId) contexts.delete(frame);
    }
    if (said.method === 'Runtime.executionContextsCleared') contexts.clear();
  };
  // A call that gets no answer (= a frame that was just reloaded) ends with null, so the scenario goes on
  const call = (method, params = {}) => new Promise((resolve) => {
    const id = ++counter;
    answers.set(id, resolve);
    socket.send(JSON.stringify({ id, method, params }));
    setTimeout(() => { if (answers.delete(id)) resolve(null); }, ANSWER_MS);
  });
  await call('Runtime.enable');
  await call('Page.enable');

  const frameNamed = async (name) => {
    const tree = (await call('Page.getFrameTree')).result.frameTree;
    const addressOf = (frame) => { try { const url = new URL(frame.url); return url.pathname + url.search; } catch { return null; } };
    const found = (tree.childFrames || []).find((child) => addressOf(child.frame) === name);
    return found ? found.frame.id : null;
  };
  const inFrame = async (name, js, patienceMs = ANSWER_MS) => {
    for (let waited = 0; waited < patienceMs; waited += 100) {
      const id = await frameNamed(name);
      if (id && contexts.has(id)) {
        const done = await call('Runtime.evaluate', { expression: js, contextId: contexts.get(id), awaitPromise: true, returnByValue: true });
        if (done && done.result && done.result.result && !done.result.exceptionDetails) return done.result.result.value;
      }
      await sleep(100);
    }
    return undefined;
  };

  await call('Page.navigate', { url: scenario.page });
  for (const step of scenario.steps) {
    if (step.do === 'wait') await sleep(step.ms);
    else if (step.do === 'get') await fetch(step.url);
    else if (step.do === 'shot') {
      const taken = await call('Page.captureScreenshot', { format: 'png' });
      if (taken && taken.result) fs.writeFileSync(step.path, Buffer.from(taken.result.data, 'base64'));
    }
    else if (step.do === 'eval') await inFrame(step.frame, step.js);
    else if (step.do === 'state') kept[step.as] = await inFrame(step.frame, step.js);
    else if (step.do === 'reload') {
      // Goes on once the frame has a new page: a state read before that is the old page's
      const id = await frameNamed(step.frame);
      const old = contexts.get(id);
      await inFrame(step.frame, 'setTimeout(() => location.reload(), 0)');
      for (let waited = 0; waited < ANSWER_MS && (!contexts.has(id) || contexts.get(id) === old); waited += 50) await sleep(50);
    }
    else if (step.do === 'until') {
      const limit = Date.now() + (step.timeoutMs || 10000);
      while (Date.now() < limit && (await inFrame(step.frame, step.js, 500)) !== true) await sleep(100);
      if ((await inFrame(step.frame, step.js, 500)) !== true) { failed = `never true in ${step.frame}: ${step.js}`; break; }
    }
  }
  try { await call('Browser.close'); } catch { /* the process is ended below */ }
} finally {
  // A Chrome that has ended already sends no more `exit`: waiting for it would leave the script unsettled, and its error unsaid
  if (chrome.exitCode === null && chrome.signalCode === null) {
    const ended = new Promise((resolve) => chrome.once('exit', resolve));
    chrome.kill();
    await ended;
  }
  fs.rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
}
process.stdout.write(JSON.stringify({ kept, failed }));
process.exit(0);
