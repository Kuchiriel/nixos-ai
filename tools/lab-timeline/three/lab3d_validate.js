#!/usr/bin/env node
/**
 * lab3d_validate.js — Validação da cena 3D com Node.js (sem Chromium, sem jsdom)
 * 
 * Uso: node three/lab3d_validate.js
 * 
 * Valida:
 * 1. MACH_STAGES parse correto (8 marcos)
 * 2. lab3d.js inicializa sem erros (Three.js mockado)
 * 3. Cada marco tem 54 pickables (objetos clicáveis)
 * 4. Drilldown responde para peças principais
 */

const fs = require('fs');
const path = require('path');

// Carrega index.html
const indexPath = path.join(__dirname, 'index.html');
const html = fs.readFileSync(indexPath, 'utf8');

// Extrai MACH_STAGES
const stagesMatch = html.match(/const MACH_STAGES=(\[.*?\]);/s);
if (!stagesMatch) {
  console.error('ERRO: MACH_STAGES não encontrado no index.html');
  process.exit(1);
}
const MACH_STAGES = Function('return ' + stagesMatch[1])();
console.log(`MACH_STAGES: ${MACH_STAGES.length} marcos`);

// Extrai script principal (lab3d.js inline)
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(x => x[1]);
const mainScript = scripts.find(s => s.includes('function build(stage)') && s.includes('window.lab3d'));
if (!mainScript) {
  console.error('ERRO: script principal lab3d não encontrado');
  process.exit(1);
}

// Mock mínimo do DOM para o script rodar
const mockElements = {};
function createMockElement(id) {
  const el = {
    id,
    textContent: '',
    innerHTML: '',
    style: {},
    addEventListener: () => {},
    getBoundingClientRect: () => ({ left: 0, top: 0, width: 800, height: 600 }),
    appendChild: (child) => { el.children = el.children || []; el.children.push(child); },
    children: [],
    parentElement: null,
  };
  mockElements[id] = el;
  return el;
}

// Cria elementos necessários
const canvas = createMockElement('lab3dCanvas');
canvas.clientWidth = 800;
canvas.clientHeight = 600;
const label = createMockElement('lab3dStageLabel');
const slider = createMockElement('lab3dStage');
slider.min = 0;
slider.max = String(MACH_STAGES.length - 1);
slider.value = String(MACH_STAGES.length - 1);

// Mock document.getElementById
global.document = {
  getElementById: (id) => mockElements[id] || null,
  createElement: (tag) => {
    const el = createMockElement(`mock-${Date.now()}-${Math.random()}`);
    el.tagName = tag.toUpperCase();
    el.getContext = () => ({
      fillStyle: '',
      fillRect: () => {},
      strokeStyle: '',
      lineWidth: 0,
      strokeRect: () => {},
      fillText: () => {},
      font: '',
      textAlign: '',
      textBaseline: '',
    });
    return el;
  },
  body: { appendChild: () => {} },
  querySelectorAll: () => [],
};

// Mock window
global.window = {
  THREE: null,
  lab3d: null,
  machDetail: (part, stage, level) => {},
  requestAnimationFrame: (cb) => setTimeout(cb, 16),
  cancelAnimationFrame: (id) => clearTimeout(id),
  navigator: { userAgent: 'node' },
  devicePixelRatio: 1,
  performance: { now: () => Date.now() },
};

// Mock Three.js mínimo necessário para o script rodar
const THREE = {
  Scene: class {
    constructor() {
      this.children = [];
      this.background = null;
      this.fog = null;
    }
    add(obj) { this.children.push(obj); }
  },
  PerspectiveCamera: class {
    constructor() {
      this.position = { set: () => {}, copy: () => {} };
      this.aspect = 1;
      this.lookAt = () => {};
      this.updateProjectionMatrix = () => {};
    }
  },
  WebGLRenderer: class {
    constructor() {
      this.domElement = { style: {} };
      this.setPixelRatio = () => {};
      this.setSize = () => {};
      this.render = () => {};
    }
  },
  Color: class {
    constructor(c) { this.r = this.g = this.b = 0; }
    set(c) { return this; }
    setHSL() { return this; }
    copy() { return this; }
  },
  Fog: class { constructor() {} },
  AmbientLight: class { constructor() {} },
  DirectionalLight: class { constructor() { this.position = { set: () => {} }; } },
  Group: class {
    constructor() {
      this.children = [];
      this.rotation = { y: 0 };
      this.position = { set: () => {}, copy: () => {} };
      this.userData = {};
    }
    add(obj) { this.children.push(obj); }
    traverse(fn) {
      fn(this);
      this.children.forEach(c => c.traverse && c.traverse(fn));
    }
  },
  Mesh: class {
    constructor(geometry, material) {
      this.geometry = geometry;
      this.material = material;
      this.position = { set: () => {}, copy: () => {} };
      this.rotation = { y: 0 };
      this.userData = {};
    }
  },
  Sprite: class {
    constructor(material) {
      this.material = material;
      this.position = { set: () => {} };
      this.scale = { set: () => {} };
    }
  },
  SpriteMaterial: class {
    constructor(params) {
      this.map = params.map;
      this.transparent = params.transparent;
      this.depthTest = params.depthTest;
    }
  },
  CanvasTexture: class {
    constructor(canvas) { this.needsUpdate = false; }
  },
  BoxGeometry: class {
    constructor() { this.dispose = () => {}; }
  },
  CylinderGeometry: class {
    constructor() { this.dispose = () => {}; }
  },
  ConeGeometry: class {
    constructor() { this.dispose = () => {}; }
  },
  TubeGeometry: class {
    constructor() { this.dispose = () => {}; }
  },
  EdgesGeometry: class { constructor(geom) { this.dispose = () => {}; } },
  LineSegments: class { constructor(geom, mat) { this.geometry = geom; this.material = mat; } },
  LineBasicMaterial: class { constructor(params) { this.color = params.color; } },
  MeshStandardMaterial: class {
    constructor(params) {
      this.color = params.color;
      this.roughness = params.roughness;
      this.metalness = params.metalness;
      this.transparent = params.transparent;
      this.opacity = params.opacity;
      this.map = params.map;
      this.dispose = () => {};
    }
  },
  MeshBasicMaterial: class { constructor(params) { this.color = params.color; } },
  Vector3: class {
    constructor(x=0,y=0,z=0) { this.x=x; this.y=y; this.z=z; }
    set(x,y,z) { this.x=x; this.y=y; this.z=z; return this; }
    copy(v) { this.x=v.x; this.y=v.y; this.z=v.z; return this; }
    add(v) { this.x+=v.x; this.y+=v.y; this.z+=v.z; return this; }
    sub(v) { this.x-=v.x; this.y-=v.y; this.z-=v.z; return this; }
    multiplyScalar(s) { this.x*=s; this.y*=s; this.z*=s; return this; }
    length() { return Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z); }
    normalize() { const l=this.length(); if(l>0){this.x/=l;this.y/=l;this.z/=l;} return this; }
    setFromUnitVectors() { return this; }
    clone() { return new THREE.Vector3(this.x,this.y,this.z); }
  },
  Euler: class { constructor() {} },
  Quaternion: class {
    constructor() { this.x=0;this.y=0;this.z=0;this.w=1; }
    setFromUnitVectors() { return this; }
    copy() { return this; }
  },
  Matrix4: class { constructor() {} },
  Raycaster: class {
    constructor() { this.params = {}; }
    setFromCamera() {}
    intersectObjects() { return []; }
  },
  CatmullRomCurve3: class {
    constructor(pts) { this.points = pts; }
  },
  TubeGeometry: class {
    constructor(curve, ...args) { this.parameters = { curve, args }; this.dispose = () => {}; }
  },
  Texture: class { constructor() { this.needsUpdate = false; } },
};

// Injeta THREE no window global
global.window = {
  THREE: THREE,
  lab3d: null,
  machDetail: (part, stage, level) => {},
  requestAnimationFrame: (cb) => setTimeout(cb, 16),
  cancelAnimationFrame: (id) => clearTimeout(id),
  navigator: { userAgent: 'node' },
  devicePixelRatio: 1,
  performance: { now: () => Date.now() },
  document: global.document,
};

global.document = {
  getElementById: (id) => mockElements[id] || null,
  createElement: (tag) => {
    const el = createMockElement(`mock-${Date.now()}-${Math.random()}`);
    el.tagName = tag.toUpperCase();
    el.getContext = () => ({
      fillStyle: '',
      fillRect: () => {},
      strokeStyle: '',
      lineWidth: 0,
      strokeRect: () => {},
      fillText: () => {},
      font: '',
      textAlign: '',
      textBaseline: '',
    });
    return el;
  },
  body: { appendChild: () => {} },
  querySelectorAll: () => [],
};

global.THREE = THREE;

// Executa script principal
try {
  eval(mainScript);
  console.log('Script principal executado OK');
} catch (e) {
  console.error('ERRO ao executar script principal:', e.message);
  process.exit(1);
}

// Verifica se lab3d foi criado
if (!global.window.lab3d || !global.window.lab3d.showStage) {
  console.error('ERRO: window.lab3d não foi criado');
  process.exit(1);
}

console.log('lab3d inicializado OK');

// Testa cada marco
let totalPickables = 0;
let stagesWithIssues = 0;

for (let i = 0; i < MACH_STAGES.length; i++) {
  const stage = MACH_STAGES[i];
  console.log(`\nTestando marco ${i}: d=${stage.d}, label=${stage.label}`);
  
  try {
    global.window.lab3d.showStage(i);
    
    // Conta pickables
    let pickableCount = 0;
    if (global.window.lab3d && global.window.lab3d.count) {
      pickableCount = global.window.lab3d.count();
    } else if (global.window.lab3d && global.window.lab3d.machine) {
      let count = 0;
      global.window.lab3d.machine.traverse(obj => {
        if (obj.userData && obj.userData.part) count++;
      });
      pickableCount = count;
    }
    
    console.log(`  Pickables: ${pickableCount}`);
    totalPickables += pickableCount;
    
    if (pickableCount !== 54) {
      console.log(`  ⚠️  Esperado 54, obtido ${pickableCount}`);
      stagesWithIssues++;
    }
    
    // Testa drilldown em algumas peças principais
    if (global.window.lab3d && global.window.lab3d.machine) {
      const testParts = ['token', 'attn', 'loop', 'head', 'kv'];
      testParts.forEach(part => {
        let found = false;
        global.window.lab3d.machine.traverse(obj => {
          if (obj.userData && obj.userData.part === part) found = true;
        });
        if (!found) {
          console.log(`  ⚠️  Peça "${part}" não encontrada`);
        }
      });
    }
    
  } catch (e) {
    console.error(`  ERRO no marco ${i}:`, e.message);
    stagesWithIssues++;
  }
}

console.log(`\n=== RESUMO ===`);
console.log(`Total de marcos: ${MACH_STAGES.length}`);
console.log(`Total pickables: ${totalPickables}`);
console.log(`Média pickables/marco: ${(totalPickables / MACH_STAGES.length).toFixed(1)}`);
console.log(`Marcos com issues: ${stagesWithIssues}`);

if (stagesWithIssues === 0 && MACH_STAGES.length === 8) {
  console.log('\n✅ VALIDAÇÃO PASSOU');
  process.exit(0);
} else {
  console.log('\n❌ VALIDAÇÃO FALHOU');
  process.exit(1);
}