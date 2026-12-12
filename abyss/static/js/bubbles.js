/* The scene is a transparent WebGL layer over the static cover artwork. */
(() => {
  "use strict";
  const canvas = document.getElementById("sea-bubbles");
  if (!canvas) return;
  const hero = canvas.parentElement;
  let gl, program, buffer, frame, last, failed = false;
  let visible = true, ratio, width, height, elapsed = 0;
  let drift = 0, desired = 0;
  const burst = [];
  const maxBurst = 24;
  const seeds = [
    [.018,.30,19],[.055,.81,10],[.112,.07,8],[.336,.76,11],
    [.426,.57,25],[.455,.47,8],[.485,.13,17],[.509,.85,13],
    [.569,.40,9],[.846,.11,15],[.935,.45,26],[.966,.33,9],[.98,.74,17]
  ];
  const points = new Float32Array((seeds.length + maxBurst) * 4);

  // One point per bubble. Reconstruct the hemisphere normal per fragment.
  const vertex = `
    attribute vec4 bubble;
    varying mediump float fade;
    void main() {
      gl_Position = vec4(bubble.xy, 0., 1.);
      gl_PointSize = bubble.z;
      fade = bubble.w;
    }`;
  const fragment = `
    precision mediump float;
    varying mediump float fade;
    void main() {
      vec2 p = gl_PointCoord * 2. - 1.;
      float d = dot(p,p);
      if(d >= 1.) discard;
      vec3 n = vec3(p, sqrt(1.-d));
      float fresnel = pow(1.-n.z, 2.);
      vec3 tint = .77 + .22*cos(7.*n.z + p.y*3. + vec3(0.,2.,4.));
      float rim = smoothstep(.79,.93,d);
      float glint = pow(max(0.,dot(n,normalize(vec3(-.52,-.64,.54)))),45.);
      float arc = smoothstep(.55,.92,p.y) * (1.-smoothstep(.67,.9,d));
      float light = clamp(.86*rim + 2.*glint + arc, 0., 1.);
      vec3 rgb = mix(tint,vec3(1.),light);
      float a = (.08 + .62*fresnel + light) * (1.-smoothstep(.91,1.,d));
      gl_FragColor = vec4(rgb, min(1.,a)*fade);
    }`;

  function init() {
    gl = canvas.getContext("webgl", { alpha:true, antialias:false, depth:false });
    if (!gl) return false;
    program = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return false;
    gl.useProgram(program);
    buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    const loc = gl.getAttribLocation(program, "bubble");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 4, gl.FLOAT, false, 0, 0);
    gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    resize();
    return true;
  }

  function resize() {
    if (!gl) return;
    ratio = Math.min(devicePixelRatio, 1.5);
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    gl.viewport(0, 0, canvas.width, canvas.height);
  }
  function tick(now) {
    frame = requestAnimationFrame(tick);
    if (now - last < 1000 / 36) return;
    const dt = Math.min(.07, (now - last) / 1000);
    elapsed += dt;
    last = now;
    drift += (desired - drift) * dt * 3;
    let head = 0;
    function put(x, y, radius, alpha) {
      points[head++] = 2 * x / width - 1;
      points[head++] = 1 - 2 * y / height;
      points[head++] = 2 * radius * ratio;
      points[head++] = alpha;
    }
    const phone = width <= 760;
    seeds.forEach(([x,y,r], i) => {
      if (phone && i % 2) return;
      const level = 1.1 - ((1.1 - y + elapsed * (.013 + i % 4 * .004)) % 1.2);
      put(width * x + Math.sin(elapsed * .6 + i) * 10 + drift * r,
          level * (phone ? width * .6 : height), r * (phone ? .57 : 1), .88);
    });
    for (let i = burst.length - 1; i >= 0; i--) {
      const b = burst[i];
      const age = (elapsed - b.start) / b.life;
      if (age >= 1) { burst.splice(i,1); continue; }
      put(b.x + b.vx * age, b.y - age * 135, b.r * (.55 + age), 1 - age * age);
    }
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.bufferData(gl.ARRAY_BUFFER, points, gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.POINTS, 0, head / 4);
  }

  function sync() {
    cancelAnimationFrame(frame);
    const paused = document.body.classList.contains("motion-paused");
    canvas.hidden = paused || failed;
    if (document.hidden || !visible || canvas.hidden) return;
    if (!gl && !init()) { failed = true; return; }
    if (!width || !height) resize();
    last = performance.now();
    frame = requestAnimationFrame(tick);
  }
  hero.addEventListener("pointermove", e => { desired = e.clientX / innerWidth - .5; });
  hero.addEventListener("pointerleave", () => { desired = 0; });
  hero.addEventListener("click", e => {
    if (canvas.hidden || e.target.closest("a,button")) return;
    const box = hero.getBoundingClientRect();
    for (let i = 0; i < 6; i++) {
      burst.push({ start:elapsed, life:1 + Math.random(), vx:(Math.random() - .5) * 155,
        x:e.clientX - box.left, y:e.clientY - box.top, r:7 + Math.random() * 21 });
    }
    if (burst.length > maxBurst) burst.splice(0, burst.length - maxBurst);
  });
  canvas.addEventListener("webglcontextlost", e => {
    e.preventDefault();
    failed = true;
    sync();
  });
  canvas.addEventListener("webglcontextrestored", () => { failed = false; gl = null; sync(); });
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; sync(); }).observe(hero);
  }
  addEventListener("resize", resize);
  document.addEventListener("visibilitychange", sync);
  document.addEventListener("abyss-motion", sync);
  sync();
})();
