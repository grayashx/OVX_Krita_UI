// Runs the authoritative ChromaCraft HTML script in a minimal DOM stub and
// evaluates JSON test cases for HTML-vs-Python parity checks.
//
// Usage: node js_reference_harness.js path/to/reference-script.js < cases.json > result.json

const fs = require("fs");
const vm = require("vm");

const scriptPath = process.argv[2];
if (!scriptPath) {
  console.error("usage: node js_reference_harness.js <reference-script.js> < cases.json");
  process.exit(2);
}
const script = fs.readFileSync(scriptPath, "utf8");

const elements = new Map();
let lastBlob = null;
let clipboard = "";
let downloaded = null;

function makeContext() {
  const ctx = {
    createImageData(w, h) {
      return { data: new Uint8ClampedArray(w * h * 4), width: w, height: h };
    },
    createLinearGradient() {
      return { addColorStop() {} };
    },
    putImageData() {},
    clearRect() {},
    drawImage() {},
    fillRect() {},
    strokeRect() {},
    save() {},
    restore() {},
    beginPath() {},
    arc() {},
    stroke() {},
    fill() {},
    moveTo() {},
    lineTo() {},
    closePath() {},
  };
  return ctx;
}

function makeElement(tag, id) {
  const el = {
    tagName: String(tag || "div").toUpperCase(),
    id: id || "",
    children: [],
    _listeners: {},
    dataset: {},
    style: {},
    classList: {
      add() {},
      remove() {},
      toggle() {},
      contains() {
        return false;
      },
    },
    attributes: {},
    textContent: "",
    value: "",
    title: "",
    width: 0,
    height: 0,
    getContext() {
      if (!el._ctx) el._ctx = makeContext();
      return el._ctx;
    },
    append(...nodes) {
      for (const node of nodes) el.children.push(node);
    },
    appendChild(node) {
      el.children.push(node);
      return node;
    },
    addEventListener(type, handler) {
      (el._listeners[type] = el._listeners[type] || []).push(handler);
    },
    removeEventListener() {},
    setAttribute(name, value) {
      el.attributes[name] = value;
    },
    getAttribute(name) {
      return el.attributes[name];
    },
    querySelector() {
      if (!el._queryStub) el._queryStub = makeElement("div");
      return el._queryStub;
    },
    querySelectorAll() {
      return [];
    },
    click() {
      const handlers = el._listeners.click || [];
      for (const handler of handlers) handler({ target: el, preventDefault() {} });
    },
    closest() {
      return null;
    },
  };
  Object.defineProperty(el, "innerHTML", {
    get() {
      return "";
    },
    set(value) {
      if (value === "") el.children = [];
    },
  });
  return el;
}

function getElement(id) {
  if (!elements.has(id)) {
    const tag = /Canvas/i.test(id) ? "canvas" : /Select$/.test(id) ? "select" : "div";
    const el = makeElement(tag, id);
    if (id === "wheelCanvas") {
      el.width = 310;
      el.height = 310;
    }
    elements.set(id, el);
  }
  return elements.get(id);
}

const document = {
  activeElement: { tagName: "BODY" },
  getElementById: getElement,
  createElement(tag) {
    const el = makeElement(tag);
    if (String(tag).toLowerCase() === "a") {
      el.click = function () {
        if (lastBlob) {
          downloaded = {
            filename: el.download || "",
            content: lastBlob.parts.map((part) => String(part)).join(""),
          };
        }
        const handlers = el._listeners.click || [];
        for (const handler of handlers) handler({ target: el, preventDefault() {} });
      };
    }
    return el;
  },
};

class Blob {
  constructor(parts, options) {
    this.parts = parts || [];
    this.type = (options && options.type) || "";
  }
}

const URLStub = {
  createObjectURL(blob) {
    lastBlob = blob;
    return "blob:chromacraft-stub";
  },
  revokeObjectURL() {},
};

const storage = new Map();
const localStorageStub = {
  getItem(key) {
    return storage.has(key) ? storage.get(key) : null;
  },
  setItem(key, value) {
    storage.set(key, String(value));
  },
  removeItem(key) {
    storage.delete(key);
  },
  clear() {
    storage.clear();
  },
};

const windowStub = {
  addEventListener() {},
  removeEventListener() {},
};

const navigatorStub = {
  clipboard: {
    writeText(text) {
      clipboard = String(text);
      return Promise.resolve();
    },
  },
};

const sandbox = {
  console,
  Math,
  Number,
  String,
  Array,
  Object,
  JSON,
  Date,
  parseInt,
  parseFloat,
  isNaN,
  isFinite,
  Uint8ClampedArray,
  Blob,
  URL: URLStub,
  document,
  window: windowStub,
  navigator: navigatorStub,
  localStorage: localStorageStub,
  setTimeout() {
    return 0;
  },
  clearTimeout() {},
};
sandbox.globalThis = sandbox;

vm.createContext(sandbox);
const exportCode = `
globalThis.__api = {
  DEFAULTS,
  STYLE_PROFILES,
  STYLE_PROFILE_ROWS,
  RATIO_MOODS,
  state,
  setCase(c) {
    state.wheelHue = c.wheelHue;
    state.s = c.s;
    state.v = c.v;
    state.mode = c.mode;
    state.spread = c.spread;
    state.toneShift = c.toneShift;
    state.wheelType = c.wheelType || "rgb";
    state.colorSpace = c.colorSpace || "hsv";
    state.lockedColors = c.locks || {};
    proportionStyle = c.style || "anime";
    const styleSelect = document.getElementById("proportionStyle");
    if (styleSelect) styleSelect.value = proportionStyle;
    if (Array.isArray(c.proportions)) {
      proportionValues = c.proportions.slice();
      currentProportionCount = c.proportions.length;
    } else {
      proportionValues = [];
      currentProportionCount = 0;
    }
    document.getElementById("hexInput").value = c.hexInput || "";
    return true;
  },
  generatePalette,
  getStyle() { return proportionStyle; },
  getProportions() { return proportionValues.slice(); },
  ensurePaletteProportions,
  redistributePaletteProportions,
  applyHarmonyStyle,
  computeRgb,
  hsvToRgb,
  rgbToHsv,
  perceptualHsvToRgb,
  getOffsetsForMode,
  getHarmonyRoleLabel,
  getShiftedParams,
  formatToneLabel,
  propHexToOklch,
  propOklchToHex,
  percentArray,
  circularHueBlend,
  buildGplContent,
  buildColorForShift,
  updateSpreadVisibility,
  spreadText() {
    updateSpreadVisibility();
    return {
      display: spreadControlGroup.style.display,
      label: spreadLabel.textContent,
      value: spreadValue.textContent,
    };
  },
  trigger(id) {
    document.getElementById(id).click();
    return { clipboard, downloaded };
  },
  clearClipboard() { clipboard = ""; downloaded = null; },
  readText(id) { return document.getElementById(id).textContent; },
  applyHexFromInput,
};
`;

vm.runInContext(script + "\n" + exportCode, sandbox, { filename: "chromacraft_reference.js" });
const api = sandbox.__api;

let input = "";
process.stdin.setEncoding("utf8");
process.stdin.on("data", (chunk) => {
  input += chunk;
});
process.stdin.on("end", () => {
  const cases = input.trim() ? JSON.parse(input) : {};
  const out = {};

  if (cases.meta) {
    out.meta = {
      defaults: api.DEFAULTS,
      profiles: api.STYLE_PROFILES,
      ratioMoods: api.RATIO_MOODS,
      profileRows: api.STYLE_PROFILE_ROWS,
      harmonyOptions: [],
    };
  }

  if (cases.math) {
    out.math = [];
    for (const item of cases.math) {
      if (item.kind === "hsv") out.math.push(api.hsvToRgb(item.h, item.s, item.v));
      else if (item.kind === "rgbhsv") out.math.push(api.rgbToHsv(item.r, item.g, item.b));
      else if (item.kind === "perceptual")
        out.math.push(api.perceptualHsvToRgb(item.hue, item.s, item.v));
      else if (item.kind === "propToOklch") out.math.push(api.propHexToOklch(item.hex));
      else if (item.kind === "propToHex") out.math.push(api.propOklchToHex(item.oklch));
      else if (item.kind === "percent") out.math.push(api.percentArray(item.values));
      else if (item.kind === "circular") out.math.push(api.circularHueBlend(item.from, item.to, item.amount));
      else if (item.kind === "shifted") out.math.push(api.getShiftedParams(item.shift, item.s, item.v));
      else if (item.kind === "formatTone") out.math.push(api.formatToneLabel(item.shift));
    }
  }

  if (cases.offsets) {
    out.offsets = cases.offsets.map((item) => {
      api.state.mode = item.mode;
      return {
        offsets: api.getOffsetsForMode(item.mode, item.spread),
        labels: api
          .getOffsetsForMode(item.mode, item.spread)
          .map((offset, index, arr) =>
            api.getHarmonyRoleLabel(offset, index, arr.length)
          ),
      };
    });
  }

  if (cases.palettes) {
    out.palettes = [];
    for (const item of cases.palettes) {
      api.setCase(item);
      const palette = api.generatePalette();
      const result = {
        palette,
        proportions: api.getProportions(),
        spread: api.spreadText(),
      };
      if (item.includeGpl) result.gpl = api.buildGplContent();
      if (item.includeCss) {
        api.clearClipboard();
        document.getElementById("copyCssBtn").click();
        result.css = clipboard;
      }
      if (item.includeJson) {
        api.clearClipboard();
        document.getElementById("copyJsonBtn").click();
        result.jsonText = clipboard;
      }
      out.palettes.push(result);
    }
  }

  if (cases.redistributions) {
    out.redistributions = [];
    for (const item of cases.redistributions) {
      api.setCase({
        wheelHue: 210,
        s: 0.85,
        v: 0.92,
        mode: "split_complementary",
        spread: 30,
        toneShift: 0,
        style: "anime",
        proportions: item.start,
      });
      const steps = [];
      for (const step of item.steps) {
        api.redistributePaletteProportions(step.index, step.value);
        steps.push(api.getProportions());
      }
      out.redistributions.push({ steps, final: api.getProportions() });
    }
  }

  if (cases.hexInputs) {
    out.hexInputs = [];
    for (const item of cases.hexInputs) {
      api.setCase({
        wheelHue: 210,
        s: 0.85,
        v: 0.92,
        mode: "split_complementary",
        spread: 30,
        toneShift: 0,
        style: "anime",
        hexInput: item.hex,
      });
      getElement("hexInput").value = item.hex;
      api.clearClipboard();
      api.applyHexFromInput();
      out.hexInputs.push({
        wheelHue: api.state.wheelHue,
        s: api.state.s,
        v: api.state.v,
        toast: api.readText("toastBanner"),
      });
    }
  }

  process.stdout.write(JSON.stringify(out));
});
