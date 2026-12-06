// Independent emulator cross-check.
//
// Runs the diagnostic ROM under jsnes -- an unrelated third-party JavaScript NES
// emulator -- and reads the nametable back, to confirm the ROM is not relying on
// a quirk of this project's own verification emulator (tools/nesemu).
//
// jsnes is NOT a dependency of the build or the test suite. It is installed
// out-of-tree for this cross-check only:
//
//   mkdir -p /tmp/jsnes-check && cd /tmp/jsnes-check
//   npm --registry=https://registry.npmjs.org install jsnes@3.1.0
//   node tools/crosscheck/jsnes_crosscheck.mjs \
//       build/m0-diagnostics.nes /tmp/jsnes-check/node_modules/jsnes/src/index.js
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const [romPath, jsnesEntry] = process.argv.slice(2);
if (!romPath || !jsnesEntry) {
  console.error('usage: jsnes_crosscheck.mjs <rom.nes> <path/to/jsnes/src/index.js>');
  process.exit(64);
}

const jsnes = await import(pathToFileURL(jsnesEntry).href);
const NES = jsnes.NES ?? jsnes.default?.NES;
if (typeof NES !== 'function') {
  console.error('could not locate the NES constructor in', jsnesEntry);
  process.exit(65);
}

const bytes = readFileSync(romPath);
let romString = '';
for (const b of bytes) romString += String.fromCharCode(b);

const header = bytes.subarray(0, 16);
console.log('header mapper        ' +
  ((header[6] >> 4) | (header[7] & 0xf0) | ((header[8] & 0x0f) << 8)));
console.log('header prg 16k units ' + header[4]);
console.log('header chr  8k units ' + header[5]);
console.log('file bytes           ' + bytes.length);

const nes = new NES({ onFrame: () => {}, onAudioSample: () => {} });
try {
  nes.loadROM(romString);
} catch (e) {
  console.log('RESULT LOAD_FAILED: ' + e.message);
  process.exit(2);
}
console.log('loaded ok; jsnes mapper type ' + nes.rom.mapperType);

const frames = Number(process.env.FRAMES || 90);
try {
  for (let i = 0; i < frames; i++) nes.frame();
} catch (e) {
  console.log('RESULT RUN_FAILED: ' + e.message);
  process.exit(3);
}
console.log('ran ' + frames + ' frames without error');

// jsnes stores both nametables in ppu.vramMem from $2000. The font maps ASCII
// 32..94 onto tiles 0..62, so a tile byte converts back with + 32.
const vram = nes.ppu.vramMem;
const rows = [];
for (let r = 0; r < 24; r++) {
  let s = '';
  for (let c = 0; c < 32; c++) {
    const t = vram[0x2000 + r * 32 + c];
    s += (t >= 0 && t <= 62) ? String.fromCharCode(t + 32) : '.';
  }
  rows.push(s);
}
for (let r = 0; r < rows.length; r++) {
  if (rows[r].trim()) console.log(('  ' + r).slice(-2) + '|' + rows[r] + '|');
}

const joined = rows.join('\n');
const wanted = ['NES JRPG ENGINE', 'HARDWARE DIAGNOSTICS', 'PRG BANK TEST',
                'CHR BANK TEST', 'SAVE MEMORY TEST', 'STRESS TEST'];
const missing = wanted.filter((w) => !joined.includes(w));
if (missing.length) {
  console.log('RESULT MENU_INCOMPLETE missing: ' + missing.join(', '));
  process.exit(4);
}
console.log('RESULT OK: menu rendered correctly under jsnes');

// ---------------------------------------------------------------------------
// Optional second stage: drive the PRG and CHR bank tests under jsnes and read
// their result counters out of CPU RAM. jsnes implements mapper 4 independently
// of this project, so agreement here means the bank diagnostics are not merely
// agreeing with tools/nesemu's own MMC3 model.
//
// Addresses come from the build's map/debug files and are passed in as
// name=hex pairs, so this script hard-codes nothing about the ROM's layout.
// ---------------------------------------------------------------------------
// Accept the pairs either as separate arguments or as one whitespace-separated
// string, because not every shell word-splits an unquoted variable.
const symbols = {};
for (const token of process.argv.slice(4).join(' ').split(/\s+/)) {
  const [name, hex] = token.split('=');
  if (name && hex) symbols[name] = parseInt(hex, 16);
}
if (!Object.keys(symbols).length) process.exit(0);
for (const required of ['pad1', 'menu_index', 'pass_count', 'fail_count',
                        'test_state']) {
  if (!(required in symbols)) {
    console.log('RESULT BAD_SYMBOLS: missing ' + required +
                '; got ' + JSON.stringify(symbols));
    process.exit(64);
  }
}

const BTN = { A: 0, B: 1, SELECT: 2, START: 3, UP: 4, DOWN: 5, LEFT: 6, RIGHT: 7 };

function u8(name) {
  // An unknown name would otherwise become `undefined & 0x07ff` === 0 and
  // silently return whatever is at $0000.
  if (symbols[name] === undefined) {
    throw new Error('symbol not in the dump: ' + name);
  }
  return nes.cpu.mem[symbols[name] & 0x07ff];
}
function u16(name) {
  const a = symbols[name] & 0x07ff;
  return nes.cpu.mem[a] | (nes.cpu.mem[a + 1] << 8);
}
function run(n) { for (let i = 0; i < n; i++) nes.frame(); }
function press(button) {
  // Hold until the ROM reports the press, then until it reports the release:
  // a forced-blank redraw stops the controller being sampled for a frame or two.
  nes.buttonDown(1, button);
  for (let i = 0; i < 60 && u8('pad1') === 0; i++) run(1);
  run(3);
  nes.buttonUp(1, button);
  for (let i = 0; i < 60 && u8('pad1') !== 0; i++) run(1);
  run(2);
}

// The menu cursor stays where it was left, so navigate to the wanted entry by
// watching the ROM's own cursor variable rather than counting presses from zero.
function openMenuItem(index) {
  for (let guard = 0; guard < 20 && u8('menu_index') !== index; guard++) {
    press(u8('menu_index') < index ? BTN.DOWN : BTN.UP);
  }
  if (u8('menu_index') !== index) {
    console.log('RESULT NAVIGATION_FAILED: wanted menu entry ' + index +
                ', cursor stuck at ' + u8('menu_index'));
    process.exit(66);
  }
  press(BTN.A);
  run(4);
}

// ---------------------------------------------------------------------------
// --- Battery-backed save support, bounded ---
//
// Assignment 004-F section 6 asks whether the secondary emulator supports
// native saves. This is a BOUNDED check: it drives the ROM's own save screen
// and reads the ROM's verdict back. If jsnes does not map writable PRG RAM at
// $6000-$7FFF the ROM will simply report no valid record, and that is recorded
// as a limitation of the emulator rather than treated as a ROM failure. No
// effort is spent working around it -- Mesen is the reference for persistence,
// and it has already qualified it across six independent processes.
//
// Note on reads: u8() masks to the 2 KiB internal RAM mirror, which is right
// for the ROM's variables but cannot reach $6000. The save record is read
// through the full CPU address space instead.
// ---------------------------------------------------------------------------
// Return to the menu before navigating anywhere. One B press is not reliably
// enough: a press arriving during a screen's forced-blank redraw is lost, and
// while a screen is still open its own handler consumes the d-pad, so
// openMenuItem would press up and down with no effect and report the cursor
// stuck. ST_MENU is 0; see src/engine.inc.
function backToMenu() {
  for (let guard = 0; guard < 6 && u8('app_state') !== 0; guard++) {
    press(BTN.B);
    run(10);
  }
  return u8('app_state') === 0;
}

function checkSaveSupport() {
  let saveNote;
  try {
  if (!backToMenu()) {
    throw new Error('could not return to the menu from the CHR bank screen');
  }
  // Navigated inline rather than with openMenuItem, which exits the process on
  // failure. A save-support limitation must be reported, not fatal.
  for (let guard = 0; guard < 20 && u8('menu_index') !== 7; guard++) {
    press(u8('menu_index') < 7 ? BTN.DOWN : BTN.UP);
  }
  if (u8('menu_index') !== 7) {
    throw new Error('cursor stuck at ' + u8('menu_index'));
  }
  press(BTN.A);
  run(30);
  const classBefore = u8('sm_a_class');
  press(BTN.A);                       // ask the ROM to write a record
  run(40);
  const classAfter = u8('sm_a_class');
  const action = u8('sm_action');
  // The ROM's save record magic is 'N' 'J' 'D' '0' at $6000; see
  // src/runtime/save.s. Reading it directly says whether the write reached
  // cartridge RAM at all, independently of the ROM's own classification.
  const magic = [0, 1, 2, 3]
    .map((i) => String.fromCharCode(nes.cpu.mem[0x6000 + i]))
    .join('');
  const wroteMagic = magic === 'NJD0';

  console.log(`jsnes save memory: slot A class ${classBefore} -> ` +
              `${classAfter}, action ${action}, $6000 magic ${JSON.stringify(magic)}`);

  if (classAfter === 0 && wroteMagic) {
    saveNote = 'save memory: jsnes maps writable battery RAM and the ROM ' +
               'wrote and validated a record -- agrees with Mesen';
  } else if (wroteMagic) {
    saveNote = 'save memory: LIMITATION -- the record magic reached $6000 but ' +
               `the ROM classified the slot as ${classAfter} rather than ` +
               'VALID under jsnes. Not pursued: Mesen is the reference for ' +
               'persistence and has qualified it across six processes.';
  } else {
    saveNote = 'save memory: LIMITATION -- no record magic appeared at $6000, ' +
               'so jsnes does not appear to map writable PRG RAM for this ' +
               'board. Not pursued, for the same reason.';
  }
  } catch (e) {
    saveNote = 'save memory: LIMITATION -- the check could not be completed ' +
               'under jsnes (' + e.message + '). Not pursued.';
  }
  return saveNote;
}


// Run the save check FIRST, while the ROM is freshly at its menu. Returning to
// the menu from the CHR bank screen proved unreliable under jsnes, and chasing
// that is exactly the disproportionate effort Assignment 004-F section 6 rules
// out. Order costs nothing and sidesteps it.
const saveNote = checkSaveSupport();
console.log(saveNote);
if (!backToMenu()) {
  console.log('RESULT NAVIGATION_FAILED: could not leave the save screen');
  process.exit(66);
}

// --- PRG bank test: expect 128 passes (64 banks x 2 switchable windows) ---
openMenuItem(4);
press(BTN.A);
run(70);
const prgPass = u16('pass_count');
const prgFail = u16('fail_count');
console.log(`jsnes PRG bank test: pass=${prgPass} fail=${prgFail} state=${u8('test_state')}`);
press(BTN.B);
run(6);

// --- CHR bank test: expect 1152 checks ---
openMenuItem(5);
press(BTN.A);
run(50);
const chrPass = u16('pass_count');
const chrFail = u16('fail_count');
console.log(`jsnes CHR bank test: pass=${chrPass} fail=${chrFail} state=${u8('test_state')}`);

// ---------------------------------------------------------------------------
// Expected results, and one known, explained difference.
//
// PRG: 64 banks x 2 switchable windows = 128 checks, all passing.
//
// CHR: 1152 checks in four phases. 128 of them -- phase 2's third sub-check --
// program CHR register R0 with an ODD unit number and assert that the mapping
// does not move, because the MMC3 ignores bit 0 of R0 and R1 ("2 KiB banks can
// only select even numbered CHR banks. (The lowest bit is ignored.)", NESdev
// MMC3, verified 2026-12-05).
//
// jsnes 3.1.0 does not implement that rule: src/mappers/mapper4.js maps `arg`
// and `arg + 1` directly, without masking bit 0. Those 128 checks therefore
// fail here. The documentation decides this one: the ROM is right and the
// emulator is inaccurate, which is exactly what an independent cross-check is
// for. Physical validation settles it for certain -- see
// docs/hardware/PHYSICAL_VALIDATION.md check 7.
// ---------------------------------------------------------------------------
const CHR_TOTAL = 1152;
const CHR_ALIGNMENT_CHECKS = 128;

const problems = [];
if (prgPass !== 128 || prgFail !== 0) {
  problems.push(`PRG bank test: expected 128/0, got ${prgPass}/${prgFail}`);
}
let chrNote = null;
if (chrPass === CHR_TOTAL && chrFail === 0) {
  chrNote = 'CHR bank test: full agreement';
} else if (chrPass === CHR_TOTAL - CHR_ALIGNMENT_CHECKS &&
           chrFail === CHR_ALIGNMENT_CHECKS) {
  chrNote = 'CHR bank test: known difference -- jsnes does not implement the ' +
            'ignored low bit of the 2 KiB CHR registers, so the 128 alignment ' +
            'checks fail under it. Per NESdev MMC3 the ROM is correct.';
} else {
  problems.push(`CHR bank test: expected ${CHR_TOTAL}/0 or ` +
                `${CHR_TOTAL - CHR_ALIGNMENT_CHECKS}/${CHR_ALIGNMENT_CHECKS}, ` +
                `got ${chrPass}/${chrFail}`);
}

if (chrNote) console.log(chrNote);

if (problems.length) {
  console.log('RESULT CROSSCHECK_MISMATCH: ' + problems.join('; '));
  process.exit(5);
}
console.log('RESULT OK: cross-check complete, no unexplained differences');
