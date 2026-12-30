// Il corpo a ologramma: WebGL2 scritto a mano, nessuna libreria. Gira, poi si ferma e il disegno si spegne finché serve.
import { movimentoRidotto, token } from "./comune.js";
import { tr } from "./lingua.js";

const colore = (nome) => { const n = parseInt(token(nome).slice(1), 16); return [n >> 16, (n >> 8) & 255, n & 255].map((c) => c / 255); };
const TAU = Math.PI * 2, DISTANZA = 5.2, CAMPO = 0.44; // la camera guarda da lontano, con poca prospettiva
const morbido = (x) => 1 - (1 - x) ** 4;

const VERTICE = `#version 300 es
layout(location=0) in vec3 p; layout(location=1) in vec2 mw; layout(location=2) in vec3 n; layout(location=3) in float s;
uniform mat4 vista; uniform mat3 giro; uniform float uso[17]; uniform float punto; uniform float scelto;
out vec3 vN; out vec3 vP; out float vUso; out float vPeso; out float vSolco; out float vScelto; flat out int vM;
void main(){ int m=int(mw.x+.5); float w=mw.y/255.; vec3 q=giro*p; vN=giro*n; vP=vec3(q.x,p.y,q.z); vPeso=m<17?w:0.; vUso=m<17?uso[m]*w:0.; vSolco=s/255.; vM=m;
 vScelto=m<17&&abs(float(m)-scelto)<.5?w:0.; gl_Position=vista*vec4(q,1.); gl_PointSize=punto; }`;
const CORPO = `#version 300 es
precision highp float; in vec3 vN; in vec3 vP; in float vUso; in float vPeso; in float vSolco; in float vScelto; flat in int vM;
uniform vec3 freddo, caldo; uniform float forza, comparsa, scala, onda, distanza; out vec4 o;
void main(){ vec3 N=normalize(vN), V=normalize(vec3(0.,0.,distanza)-vP); float f=1.-abs(dot(N,V));
 float bordo=pow(f,2.4), luce=.55+.45*max(dot(N,normalize(vec3(-.35,.5,.8))),0.);
 float righe=.80+.20*sin(gl_FragCoord.y*scala*1.9), solco=1.-.62*vSolco;
 float base=(.085+.11*vPeso*solco)*luce+.62*bordo;
 float u=vUso, acceso=pow(u,1.25);
 vec3 c=freddo*base*(1.-.55*u)+caldo*acceso*(.08+.60*luce*solco*solco+.42*bordo)+vec3(1.)*pow(u,5.)*.06*luce*solco;
 c+=(freddo*.25+vec3(.75))*vScelto*(.10+.55*bordo);
 float taglio=comparsa*2.3-1.15, d=taglio-vP.y;
 if(d<0.) discard;
 float fronte=comparsa<1.?exp(-d*26.):0.;
 float fascia=exp(-pow((vP.y-onda)*9.,2.));
 c=c*righe+freddo*(fronte*1.6+fascia*.35*(.35+bordo));
 o=vec4(c*forza,1.); }`;
const PUNTI = `#version 300 es
precision highp float; in vec3 vN; in vec3 vP; in float vUso; in float vPeso; in float vSolco; in float vScelto; flat in int vM;
uniform vec3 freddo, caldo; uniform float forza, comparsa; out vec4 o;
void main(){ if(comparsa*2.3-1.15<vP.y) discard; o=vec4(mix(freddo,caldo,smoothstep(.1,.6,vUso))*forza*(.35+.9*vUso),1.); }`;
const CODICE = `#version 300 es
precision highp float; in vec3 vN; in vec3 vP; in float vUso; in float vPeso; in float vSolco; in float vScelto; flat in int vM; out vec4 o;
void main(){ o=vec4(vPeso>.3?float(vM+1)/255.:0.,0.,0.,1.); }`;
const PIANO_V = `#version 300 es
in vec2 q; uniform mat4 vista; out vec2 u; uniform float quota, raggio; void main(){ u=q*raggio; gl_Position=vista*vec4(q.x*raggio,quota,q.y*raggio,1.); }`;
const PIANO_F = `#version 300 es
precision highp float; in vec2 u; uniform vec3 freddo; uniform float ang, comparsa; out vec4 o;
float riga(float r,float c,float s){ return smoothstep(s+fwidth(r),s,abs(r-c)); }
void main(){ float r=length(u), a=atan(u.y,u.x)+ang; float t=0.;
 t+=riga(r,.52,.004)*.9+riga(r,.74,.003)*.5+riga(r,.98,.002)*.3;
 float tacche=step(.62,fract(a*72./6.28318)); t+=smoothstep(.60,.605,r)*smoothstep(.645,.64,r)*tacche*.55;
 float archi=step(.5,fract(a*3./6.28318+.1)); t+=riga(r,.87,.006)*archi*.8;
 t+=exp(-r*r*7.)*.34;
 o=vec4(freddo*t*comparsa,1.); }`;
const CONO_V = `#version 300 es
in vec2 q; uniform mat4 vista; uniform float quota; out vec2 u; void main(){ float r=mix(.5,.95,q.y); u=q; gl_Position=vista*vec4(cos(q.x)*r,quota+q.y*1.5,sin(q.x)*r,1.); }`;
const CONO_F = `#version 300 es
precision highp float; in vec2 u; uniform vec3 freddo; uniform float comparsa; out vec4 o;
void main(){ float t=pow(1.-u.y,2.6)*(.75+.25*sin(u.x*36.)); o=vec4(freddo*t*.055*comparsa,1.); }`;
const SCHERMO_V = `#version 300 es
out vec2 u; void main(){ vec2 q=vec2((gl_VertexID<<1)&2,gl_VertexID&2); u=q; gl_Position=vec4(q*2.-1.,0.,1.); }`;
const SFOCA = `#version 300 es
precision highp float; in vec2 u; uniform sampler2D img; uniform vec2 passo; uniform float soglia; out vec4 o;
void main(){ vec3 c=vec3(0.); float t=0.; for(int i=-7;i<=7;i++){ float w=exp(-float(i*i)/18.); vec3 x=texture(img,u+passo*float(i)).rgb; c+=max(x-soglia,0.)*w; t+=w; } o=vec4(c/t,1.); }`;
const UNISCI = `#version 300 es
precision highp float; in vec2 u; uniform sampler2D img, alone; uniform vec3 fondo; out vec4 o;
void main(){ vec3 c=texture(img,u).rgb+texture(alone,u).rgb*1.35; c=1.-exp(-c*1.35); o=vec4(fondo+c*(1.-fondo),1.); }`;

function programma(gl, vertice, frammento) {
  const p = gl.createProgram();
  for (const [tipo, testo] of [[gl.VERTEX_SHADER, vertice], [gl.FRAGMENT_SHADER, frammento]]) {
    const s = gl.createShader(tipo);
    gl.shaderSource(s, testo); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS) ?? 0;
  for (let i = 0; i < n; i++) { const nome = gl.getActiveUniform(p, i).name; u[nome.replace("[0]", "")] = gl.getUniformLocation(p, nome); }
  return { p, u };
}

/** Matrice camera × prospettiva, già spostata in modo che il corpo stia nella parte libera del riquadro. */
function vista(rapporto) {
  const f = 1 / Math.tan(CAMPO / 2), vicino = 1, lontano = 12, alza = 0.1, c = Math.cos(alza), s = Math.sin(alza);
  // Se il riquadro è stretto si allarga il campo: le braccia aperte devono entrare.
  const k = f * Math.min(1, rapporto / 0.74) * 0.98, a = (lontano + vicino) / (vicino - lontano), b = (2 * lontano * vicino) / (vicino - lontano);
  const V = [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0.07, -DISTANZA, 1];
  const P = [k / rapporto, 0, 0, 0, 0, k, 0, 0, 0, 0, a, -1, 0, 0, b, 0], m = new Float32Array(16);
  for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) for (let x = 0; x < 4; x++) m[i * 4 + j] += P[x * 4 + j] * V[i * 4 + x];
  return m;
}

let modello; // si scarica una volta sola
async function leggiModello() {
  const risposta = await fetch("ologramma/corpo.bin");
  if (!risposta.ok) throw new Error(tr("Manca il modello del corpo."));
  const b = await risposta.arrayBuffer(), v = new DataView(b), nv = v.getUint32(4, true), nt = v.getUint32(8, true);
  const passo = 12, vertici = new Uint8Array(b, 16, nv * passo), triangoli = new Uint16Array(b.slice(16 + nv * passo, 16 + nv * passo + nt * 6));
  // Centro e verso di ogni muscolo (lato destro dello schermo, visto di fronte): servono alle etichette e a scegliere dove fermarsi.
  const ancore = Array.from({ length: 17 }, () => ({ p: [0, 0, 0], n: [0, 0, 0], t: 0 }));
  for (let i = 0; i < nv; i++) {
    const o = 16 + i * passo, m = v.getUint8(o + 6), w = v.getUint8(o + 7);
    if (m > 16 || w < 90 || v.getInt16(o, true) <= 0) continue;
    const a = ancore[m]; a.t += w;
    for (let k = 0; k < 3; k++) { a.p[k] += (v.getInt16(o + k * 2, true) / 16000) * w; a.n[k] += (v.getInt8(o + 8 + k) / 127) * w; }
  }
  for (const a of ancore) { a.p = a.p.map((x) => x / a.t); const l = Math.hypot(...a.n) || 1; a.n = a.n.map((x) => x / l); }
  return { vertici, triangoli, ancore, nv };
}

/**
 * Mette l'ologramma in `el`. Restituisce {usa, scegli, guarda, gira, proietta, chiudi} oppure lancia un errore se manca WebGL2.
 * alClic(indice|null): zona toccata. alQuadro(fermo): dopo ogni disegno, per spostare le etichette.
 */
export async function ologramma(el, { alClic, alQuadro } = {}) {
  const tela = document.createElement("canvas");
  const gl = tela.getContext("webgl2", { alpha: false, antialias: false, powerPreference: "high-performance" });
  if (!gl) throw new Error(tr("Questo browser non mostra la grafica 3D."));
  modello ??= leggiModello().catch((e) => { modello = null; throw e; });
  const { vertici, triangoli, ancore, nv } = await modello;
  el.prepend(tela);

  const freddo = colore("bici").map((c, i) => c * 0.62 + [0.25, 0.85, 0.95][i] * 0.38), caldo = colore("accento"), fondo = colore("fondo");
  let prog, buffer, telai = {}, largo = 0, alto = 0, V = vista(1);
  const usi = new Float32Array(17), arrivo = new Float32Array(17), partenza = new Float32Array(17);
  let ang = 0, viaggio = null, tinta = null, comparsa = movimentoRidotto ? 1 : 0, nascita = null, scelto = -1, quadro = 0, trascina = null, spinta = 0, onda = -9, vivo = true, prima = 0;

  function prepara() {
    prog = { corpo: programma(gl, VERTICE, CORPO), punti: programma(gl, VERTICE, PUNTI), codice: programma(gl, VERTICE, CODICE), piano: programma(gl, PIANO_V, PIANO_F),
      cono: programma(gl, CONO_V, CONO_F), sfoca: programma(gl, SCHERMO_V, SFOCA), unisci: programma(gl, SCHERMO_V, UNISCI) };
    const vaoCorpo = gl.createVertexArray(); gl.bindVertexArray(vaoCorpo);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, vertici, gl.STATIC_DRAW);
    for (const [i, n, tipo, norma, o] of [[1, 2, gl.UNSIGNED_BYTE, false, 6], [2, 3, gl.BYTE, true, 8], [3, 1, gl.UNSIGNED_BYTE, false, 11]]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, tipo, norma, 12, o); }
    // Le posizioni sono interi in sedicimillesimi: si dividono qui, così lo shader resta uguale per tutti.
    const pos = new Float32Array(nv * 3), v = new DataView(vertici.buffer, vertici.byteOffset, vertici.byteLength);
    for (let i = 0; i < nv; i++) for (let k = 0; k < 3; k++) pos[i * 3 + k] = v.getInt16(i * 12 + k * 2, true) / 16000;
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, triangoli, gl.STATIC_DRAW);
    const forma = (p, dati) => { const a = gl.createVertexArray(), i = gl.getAttribLocation(p.p, "q"); gl.bindVertexArray(a); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(dati), gl.STATIC_DRAW); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 2, gl.FLOAT, false, 0, 0); return a; };
    const cono = []; for (let i = 0; i <= 72; i++) cono.push((i / 72) * TAU, 0, (i / 72) * TAU, 1);
    buffer = { corpo: vaoCorpo, piano: forma(prog.piano, [-1, -1, 1, -1, -1, 1, 1, 1]), cono: forma(prog.cono, cono), nulla: gl.createVertexArray() };
    gl.bindVertexArray(null);
    telai = {}; largo = 0;
  }

  function misura() {
    const r = el.getBoundingClientRect(), densita = Math.min(devicePixelRatio || 1, 2), w = Math.max(2, Math.round(r.width * densita)), a = Math.max(2, Math.round(r.height * densita));
    if (w === largo && a === alto) return;
    largo = tela.width = w; alto = tela.height = a; V = vista(w / a);
    for (const t of Object.values(telai)) { gl.deleteFramebuffer(t.f); if (t.t) gl.deleteTexture(t.t); for (const x of t.r ?? []) gl.deleteRenderbuffer(x); }
    const conTexture = (lw, la) => { const t = gl.createTexture(), f = gl.createFramebuffer(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, lw, la, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
      for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x);
      gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); return { f, t, w: lw, a: la }; };
    const conBuffer = (lw, la, campioni) => { const f = gl.createFramebuffer(), c = gl.createRenderbuffer(), z = gl.createRenderbuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f);
      gl.bindRenderbuffer(gl.RENDERBUFFER, c); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, campioni, gl.RGBA8, lw, la); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, c);
      gl.bindRenderbuffer(gl.RENDERBUFFER, z); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, campioni, gl.DEPTH_COMPONENT24, lw, la); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, z); return { f, r: [c, z], w: lw, a: la }; };
    const q = 4, lw = Math.ceil(w / q), la = Math.ceil(a / q);
    telai = { scena: conBuffer(w, a, Math.min(4, gl.getParameter(gl.MAX_SAMPLES))), nitida: conTexture(w, a), uno: conTexture(lw, la), due: conTexture(lw, la), codice: conBuffer(lw, la, 0) };
  }

  const matriceGiro = () => { const c = Math.cos(ang), s = Math.sin(ang); return new Float32Array([c, 0, -s, 0, 1, 0, s, 0, c]); };
  const uniformi = (p, valori) => { gl.useProgram(p.p); for (const [k, x] of Object.entries(valori)) { const l = p.u[k]; if (l == null) continue; if (typeof x === "number") gl.uniform1f(l, x); else if (k === "vista") gl.uniformMatrix4fv(l, false, x); else if (k === "giro") gl.uniformMatrix3fv(l, false, x); else if (k === "uso") gl.uniform1fv(l, x); else gl.uniform3fv(l, x); } };
  const corpo = () => gl.drawElements(gl.TRIANGLES, triangoli.length, gl.UNSIGNED_SHORT, 0);

  function disegna() {
    misura();
    const comuni = { vista: V, giro: matriceGiro(), uso: usi, scelto, freddo, caldo, comparsa: morbido(Math.min(1, comparsa * 1.02)), scala: 1 / Math.min(devicePixelRatio || 1, 2), onda, distanza: DISTANZA, punto: 1, forza: 1, quota: -1.0 };
    gl.bindFramebuffer(gl.FRAMEBUFFER, telai.scena.f); gl.viewport(0, 0, largo, alto); gl.clearColor(0, 0, 0, 1); gl.depthMask(true); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.disable(gl.DEPTH_TEST); gl.depthMask(false);
    const base = Math.min(1, comparsa * 2.5);
    gl.bindVertexArray(buffer.piano); uniformi(prog.piano, { ...comuni, raggio: 0.93, ang: ang * 0.5, comparsa: base }); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    gl.bindVertexArray(buffer.cono); uniformi(prog.cono, { ...comuni, comparsa: base }); gl.drawArrays(gl.TRIANGLE_STRIP, 0, 146);
    gl.bindVertexArray(buffer.corpo); gl.enable(gl.CULL_FACE);
    // Prima il lato nascosto, appena visibile: è ciò che rende il corpo trasparente.
    gl.cullFace(gl.FRONT); uniformi(prog.corpo, { ...comuni, forza: 0.16 }); corpo();
    gl.cullFace(gl.BACK); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.depthMask(true); gl.colorMask(false, false, false, false); uniformi(prog.corpo, comuni); corpo();
    gl.colorMask(true, true, true, true); gl.depthMask(false); corpo();
    uniformi(prog.punti, { ...comuni, punto: Math.max(1, largo / 900), forza: 0.2 }); gl.drawArrays(gl.POINTS, 0, Math.floor(nv / 4));
    gl.disable(gl.CULL_FACE); gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, telai.scena.f); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, telai.nitida.f); gl.blitFramebuffer(0, 0, largo, alto, 0, 0, largo, alto, gl.COLOR_BUFFER_BIT, gl.NEAREST);
    gl.bindVertexArray(buffer.nulla); gl.activeTexture(gl.TEXTURE0); gl.useProgram(prog.sfoca.p); gl.uniform1i(prog.sfoca.u.img, 0);
    for (const [da, a, dx, dy, soglia] of [[telai.nitida, telai.uno, 1, 0, 0.34], [telai.uno, telai.due, 0, 1, 0]]) { gl.bindFramebuffer(gl.FRAMEBUFFER, a.f); gl.viewport(0, 0, a.w, a.a); gl.bindTexture(gl.TEXTURE_2D, da.t); gl.uniform2f(prog.sfoca.u.passo, (dx * 1.3) / a.w, (dy * 1.3) / a.a); gl.uniform1f(prog.sfoca.u.soglia, soglia); gl.drawArrays(gl.TRIANGLES, 0, 3); }
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, largo, alto); gl.useProgram(prog.unisci.p); gl.uniform1i(prog.unisci.u.img, 0); gl.uniform1i(prog.unisci.u.alone, 1); gl.uniform3fv(prog.unisci.u.fondo, fondo);
    gl.bindTexture(gl.TEXTURE_2D, telai.nitida.t); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, telai.due.t); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.activeTexture(gl.TEXTURE0);
  }

  const inMoto = () => viaggio || tinta || nascita != null || trascina || Math.abs(spinta) > 0.0004;
  function passo(ora) {
    quadro = 0;
    if (!vivo || !el.isConnected) return;
    const dt = Math.min(50, ora - (prima || ora)); prima = ora;
    if (nascita != null) { nascita ||= ora; comparsa = Math.min(1, (ora - nascita) / 1700); if (comparsa >= 1) nascita = null; }
    if (viaggio) { viaggio.t0 ||= ora; const x = Math.min(1, (ora - viaggio.t0) / viaggio.ms); ang = viaggio.da + (viaggio.a - viaggio.da) * morbido(x); onda = 1.25 - 2.6 * ((x * 1.6) % 1); if (x >= 1) { viaggio = null; ang %= TAU; onda = -9; } }
    if (tinta) { tinta.t0 ||= ora; const x = Math.min(1, (ora - tinta.t0) / 900); for (let i = 0; i < 17; i++) usi[i] = partenza[i] + (arrivo[i] - partenza[i]) * morbido(x); if (x >= 1) tinta = null; }
    if (!trascina && Math.abs(spinta) > 0.0004) { ang += spinta * dt; spinta *= 0.94 ** (dt / 16); } else if (!trascina) spinta = 0;
    disegna();
    alQuadro?.(!inMoto());
    if (inMoto()) chiedi(); else prima = 0;
  }
  const chiedi = () => { if (!quadro && vivo) quadro = requestAnimationFrame(passo); };

  /** Angolo da cui un muscolo si vede bene, di tre quarti. */
  function angoloPer(i) {
    const { n } = ancore[i];
    return n[2] >= -0.15 ? -Math.min(0.42, Math.max(0.12, Math.atan2(n[0], Math.max(n[2], 0.2)) * 0.6)) : Math.PI + Math.min(0.42, Math.max(0.12, Math.atan2(n[0], -n[2]) * 0.6));
  }
  function vai(a, giri = 0, ms = 1100) {
    spinta = 0;
    if (movimentoRidotto) { ang = a; viaggio = null; chiedi(); return; }
    let d = (a - ang) % TAU; if (d > Math.PI) d -= TAU; if (d < -Math.PI) d += TAU;
    if (giri) d = ((d % TAU) + TAU) % TAU + (giri - 1) * TAU;
    viaggio = { da: ang, a: ang + d, ms, t0: 0 };
    chiedi();
  }

  function zona(e) {
    const r = tela.getBoundingClientRect(), t = telai.codice, x = Math.floor(((e.clientX - r.left) / r.width) * t.w), y = Math.floor((1 - (e.clientY - r.top) / r.height) * t.a), px = new Uint8Array(4);
    gl.bindFramebuffer(gl.FRAMEBUFFER, t.f); gl.viewport(0, 0, t.w, t.a); gl.clearColor(0, 0, 0, 1); gl.depthMask(true); gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE); gl.cullFace(gl.BACK); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.bindVertexArray(buffer.corpo); uniformi(prog.codice, { vista: V, giro: matriceGiro(), uso: usi, scelto, punto: 1 }); corpo();
    gl.readPixels(x, y, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); gl.disable(gl.CULL_FACE); gl.disable(gl.DEPTH_TEST); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return px[0] ? px[0] - 1 : null;
  }
  const annulla = new AbortController(), ascolta = (o, nome, f) => o.addEventListener(nome, f, { signal: annulla.signal });
  ascolta(tela, "pointerdown", (e) => { if (e.button) return; tela.setPointerCapture(e.pointerId); trascina = { x: e.clientX, y: e.clientY, inizio: ang, t: e.timeStamp, mosso: false }; viaggio = null; spinta = 0; onda = -9; });
  ascolta(tela, "pointermove", (e) => {
    if (!trascina) { if (e.pointerType === "mouse" && !inMoto()) tela.style.cursor = zona(e) != null ? "pointer" : "grab"; return; }
    const dx = e.clientX - trascina.x, k = 5.2 / el.clientWidth;
    if (Math.abs(dx) > 4) trascina.mosso = true;
    if (!trascina.mosso) return;
    const nuovo = trascina.inizio + dx * k; spinta = (nuovo - ang) / Math.max(8, e.timeStamp - trascina.t); trascina.t = e.timeStamp; ang = nuovo; tela.style.cursor = "grabbing"; chiedi();
  });
  const lascia = (e) => { if (!trascina) return; const { mosso, t } = trascina; trascina = null; tela.style.cursor = "grab"; if (e.timeStamp - t > 80 || movimentoRidotto) spinta = 0; spinta = Math.max(-0.012, Math.min(0.012, spinta)); if (!mosso && e.type === "pointerup") alClic?.(zona(e)); chiedi(); };
  ascolta(tela, "pointerup", lascia); ascolta(tela, "pointercancel", lascia);
  ascolta(tela, "webglcontextlost", (e) => { e.preventDefault(); cancelAnimationFrame(quadro); quadro = -1; });
  ascolta(tela, "webglcontextrestored", () => { quadro = 0; prepara(); chiedi(); });
  prepara();
  const osserva = new ResizeObserver(chiedi); osserva.observe(el);

  return {
    /** Nuovi valori 0..1 nell'ordine dei muscoli; il colore cambia con una dissolvenza. */
    usa(valori) { partenza.set(usi); arrivo.set(valori); if (movimentoRidotto) usi.set(valori); else tinta = { t0: 0 }; chiedi(); },
    scegli(i) { scelto = i ?? -1; chiedi(); },
    guarda(i) { vai(angoloPer(i)); },
    volta(a) { vai(a); },
    /** Compare dal basso girando su se stesso e si ferma con il muscolo `i` in vista. */
    entra(i) { if (!movimentoRidotto) nascita = 0; vai(i == null ? -0.3 : angoloPer(i), 2, 4600); },
    gira(i) { vai(i == null ? -0.3 : angoloPer(i), 2, 4200); },
    /** Posizione sullo schermo (px nel riquadro) del centro del muscolo sui due lati del corpo, dal più visibile. */
    proietta(i) {
      const { p, n } = ancore[i], c = Math.cos(ang), s = Math.sin(ang), r = el.getBoundingClientRect();
      return [1, -1].map((lato) => {
        const x = p[0] * lato, nx = n[0] * lato, q = [c * x + s * p[2], p[1], -s * x + c * p[2]], verso = -s * nx + c * n[2];
        const w = V[3] * q[0] + V[7] * q[1] + V[11] * q[2] + V[15], X = V[0] * q[0] + V[4] * q[1] + V[8] * q[2] + V[12], Y = V[1] * q[0] + V[5] * q[1] + V[9] * q[2] + V[13];
        return { x: (X / w * 0.5 + 0.5) * r.width, y: (0.5 - Y / w * 0.5) * r.height, verso };
      }).sort((a, b) => b.verso - a.verso);
    },
    chiudi() { vivo = false; cancelAnimationFrame(quadro); annulla.abort(); osserva.disconnect(); gl.getExtension("WEBGL_lose_context")?.loseContext(); tela.remove(); },
  };
}
