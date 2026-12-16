// Part of Webdoo, based on Odoo. See LICENSE file for full copyright and licensing details.
//
// 3D backgrounds of Webdoo: a few scenes drawn with three.js (MIT) and their own
// shaders. Bundled with three.js into ../lib/webdoo_3d.min.js by
// tools/webdoo/build_3d.sh; the page only downloads that file when a block uses
// a 3D background.
import {
    AdditiveBlending,
    NormalBlending,
    DoubleSide,
    InstancedBufferAttribute,
    InstancedMesh,
    Matrix4,
    BufferAttribute,
    BufferGeometry,
    Color,
    IcosahedronGeometry,
    LineBasicMaterial,
    LineSegments,
    Mesh,
    PerspectiveCamera,
    PlaneGeometry,
    Points,
    Scene,
    ShaderMaterial,
    Vector2,
    WebGLRenderer,
    ColorManagement,
    LinearSRGBColorSpace,
} from "three";

// The scenes work directly in the page's sRGB colors (what the theme palette
// says is what the shaders get), so three.js color conversion stays off.
ColorManagement.enabled = false;

// 3D simplex noise (Ashima Arts / Ian McEwan, MIT) used by every scene.
const NOISE = /* glsl */ `
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0);const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy));vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz);vec3 l=1.0-g;vec3 i1=min(g.xyz,l.zxy);vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx;vec3 x2=x0-i2+C.yyy;vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857;vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z);vec4 x_=floor(j*ns.z);vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy;vec4 y=y_*ns.x+ns.yyyy;vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy);vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0;vec4 s1=floor(b1)*2.0+1.0;vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x);vec3 p1=vec3(a0.zw,h.y);vec3 p2=vec3(a1.xy,h.z);vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0);m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}`;

function uniforms(colors) {
    return {
        uTime: { value: 0 },
        uPointer: { value: new Vector2(0, 0) },
        uBg: { value: new Color(colors.bg) },
        uA: { value: new Color(colors.a) },
        uB: { value: new Color(colors.b) },
        uC: { value: new Color(colors.c) },
        uRatio: { value: 1 },
    };
}

/**
 * Each scene returns { scene, camera, material(s) } and an optional update(t).
 * They are built from the palette of the block: background, accent and two
 * companions, so a scene always matches the theme.
 */
const SCENES = {
    // Glass panes: on a dark block the glass adds light; on a light block it
    // lays tinted glass over the page, so it reads in both.
    glass(colors, options) {
        // A slow fan of thin glass panes around an upright axis, beside the text:
        // the theme colors run through each pane and its edges catch the light.
        const scene = new Scene();
        const camera = new PerspectiveCamera(35, 1, 0.1, 60);
        camera.position.set(0, 0, 13);
        const count = 18;
        const geometry = new PlaneGeometry(2.1, 3.0, 1, 1);
        const seeds = new Float32Array(count);
        for (let i = 0; i < count; i++) {
            seeds[i] = i / count;
        }
        geometry.setAttribute("aSeed", new InstancedBufferAttribute(seeds, 1));
        const u = uniforms(colors);
        u.uDark = { value: colors.dark ? 1 : 0 };
        const material = new ShaderMaterial({
            uniforms: u,
            transparent: true,
            depthWrite: false,
            side: DoubleSide,
            blending: colors.dark ? AdditiveBlending : NormalBlending,
            premultipliedAlpha: true,
            vertexShader: `
                uniform float uTime; uniform vec2 uPointer;
                attribute float aSeed; varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vSeed;
                void main(){
                  vUv=uv; vSeed=aSeed;
                  // each pane sits on a helix and turns with it, opening like a fan
                  float a=aSeed*6.28+uTime*0.07+uPointer.x*0.35;
                  float y=(aSeed-0.5)*4.4+sin(uTime*0.2+aSeed*6.28)*0.12;
                  float c=cos(a), s=sin(a);
                  float tilt=0.35+0.25*sin(aSeed*12.0+uTime*0.1)+uPointer.y*0.2;
                  vec3 p=position;
                  p=vec3(p.x, p.y*cos(tilt)-p.z*sin(tilt), p.y*sin(tilt)+p.z*cos(tilt));
                  p+=vec3(1.7,0.0,0.0);
                  vec3 w=vec3(c*p.x+s*p.z, p.y+y, -s*p.x+c*p.z);
                  vec3 n=vec3(0.0,-sin(tilt),cos(tilt)); n=vec3(c*n.x+s*n.z, n.y, -s*n.x+c*n.z);
                  vec4 mv=modelViewMatrix*instanceMatrix*vec4(w,1.0);
                  vN=normalize(normalMatrix*n); vV=normalize(-mv.xyz);
                  gl_Position=projectionMatrix*mv;
                }`,
            fragmentShader: `
                uniform vec3 uA; uniform vec3 uB; uniform vec3 uC; uniform float uDark; uniform float uTime;
                varying vec2 vUv; varying vec3 vN; varying vec3 vV; varying float vSeed;
                void main(){
                  vec3 n=normalize(vN); vec3 v=normalize(vV);
                  float facing=abs(dot(n,v));
                  float fr=pow(1.0-facing,3.0);
                  float e=min(min(vUv.x,1.0-vUv.x),min(vUv.y,1.0-vUv.y));
                  float edge=smoothstep(0.018,0.0,e);
                  // a band of color sliding through the glass
                  float band=smoothstep(0.0,1.0,0.5+0.5*sin(vUv.y*3.2+vUv.x*1.3+vSeed*9.0+uTime*0.25));
                  vec3 tint=mix(uA,uB,band);
                  float body=0.06+0.32*fr+0.10*band;
                  if(uDark>0.5){
                    vec3 o=tint*body+mix(uC,tint,0.35)*edge*(0.35+0.65*fr);
                    gl_FragColor=vec4(o,max(o.r,max(o.g,o.b)));
                  } else {
                    float a=clamp(body*0.9+edge*0.55,0.0,0.75);
                    gl_FragColor=vec4(mix(tint,uC,0.25+0.5*edge)*a,a);
                  }
                }`,
        });
        const mesh = new InstancedMesh(geometry, material, count);
        const m = new Matrix4();
        for (let i = 0; i < count; i++) {
            mesh.setMatrixAt(i, m);
        }
        scene.add(mesh);
        return {
            scene, camera, u,
            update(t, aspect) {
                // beside the text of a wide block; in a narrow one (a phone) it only
                // rises from the bottom edge, under the text; centered in a picture
                // (options.centered)
                camera.position.z = aspect < 1 ? 17 : 13;
                const wide = aspect > 1.2;
                mesh.position.x = wide && !options.centered ? 2.6 : 0;
                mesh.position.y = wide || options.centered ? 0 : -Math.tan((17.5 * Math.PI) / 180) * camera.position.z - 0.6;
                mesh.rotation.y = 0.0;
            },
        };
    },


    // A slow, folded landscape of light lines.
    terrain(colors) {
        const scene = new Scene();
        const camera = new PerspectiveCamera(50, 1, 0.1, 100);
        camera.position.set(0, 2.2, 5.2);
        camera.lookAt(0, 0, -1.2);
        const u = uniforms(colors);
        const geometry = new PlaneGeometry(14, 10, 140, 100);
        geometry.rotateX(-Math.PI / 2);
        const material = new ShaderMaterial({
            uniforms: u,
            transparent: true,
            wireframe: true,
            vertexShader: `${NOISE}
                uniform float uTime; uniform vec2 uPointer; varying float vH; varying float vD;
                void main(){
                  vec3 p=position;
                  float n=snoise(vec3(p.x*0.28+uPointer.x*0.3,p.z*0.28-uTime*0.12,uTime*0.05));
                  n+=0.5*snoise(vec3(p.x*0.7,p.z*0.7-uTime*0.2,1.0));
                  p.y+=n*0.75; vH=n;
                  vec4 mv=modelViewMatrix*vec4(p,1.0); vD=-mv.z;
                  gl_Position=projectionMatrix*mv;
                }`,
            fragmentShader: `
                uniform vec3 uA; uniform vec3 uB; uniform vec3 uBg; varying float vH; varying float vD;
                void main(){
                  vec3 c=mix(uB,uA,smoothstep(-0.6,0.9,vH));
                  float fade=smoothstep(11.0,3.0,vD);
                  gl_FragColor=vec4(mix(uBg,c,fade),fade*0.9);
                }`,
        });
        scene.add(new Mesh(geometry, material));
        return { scene, camera, u };
    },

    // Drifting dust with soft light, joined by faint threads near the pointer.
    particles(colors) {
        const scene = new Scene();
        const camera = new PerspectiveCamera(60, 1, 0.1, 100);
        camera.position.z = 6;
        const count = 1600;
        const pos = new Float32Array(count * 3);
        const seed = new Float32Array(count);
        for (let i = 0; i < count; i++) {
            pos[i * 3] = (Math.random() - 0.5) * 14;
            pos[i * 3 + 1] = (Math.random() - 0.5) * 8;
            pos[i * 3 + 2] = (Math.random() - 0.5) * 6;
            seed[i] = Math.random();
        }
        const geometry = new BufferGeometry();
        geometry.setAttribute("position", new BufferAttribute(pos, 3));
        geometry.setAttribute("aSeed", new BufferAttribute(seed, 1));
        const u = uniforms(colors);
        const material = new ShaderMaterial({
            uniforms: u,
            transparent: true,
            depthWrite: false,
            blending: colors.dark ? AdditiveBlending : NormalBlending,
            vertexShader: `${NOISE}
                uniform float uTime; uniform vec2 uPointer; uniform float uRatio; attribute float aSeed; varying float vSeed;
                void main(){
                  vec3 p=position; vSeed=aSeed;
                  p.x+=snoise(vec3(p.yz*0.2,uTime*0.06+aSeed))*0.9;
                  p.y+=snoise(vec3(p.xz*0.2,uTime*0.05-aSeed))*0.9;
                  p.xy+=uPointer*(0.25+aSeed*0.35);
                  vec4 mv=modelViewMatrix*vec4(p,1.0);
                  gl_PointSize=(2.0+aSeed*7.0)*uRatio*(6.0/-mv.z);
                  gl_Position=projectionMatrix*mv;
                }`,
            fragmentShader: `
                uniform vec3 uA; uniform vec3 uB; uniform vec3 uC; varying float vSeed;
                void main(){
                  float d=length(gl_PointCoord-0.5); float a=smoothstep(0.5,0.0,d);
                  vec3 c=vSeed<0.5?mix(uA,uB,vSeed*2.0):mix(uB,uC,vSeed*2.0-1.0);
                  gl_FragColor=vec4(c,a*0.85);
                }`,
        });
        scene.add(new Points(geometry, material));
        return { scene, camera, u };
    },

    // A living, slowly breathing form lit by the palette.
    blob(colors, options) {
        const scene = new Scene();
        const camera = new PerspectiveCamera(45, 1, 0.1, 100);
        camera.position.z = 5.5;
        const u = uniforms(colors);
        const material = new ShaderMaterial({
            uniforms: u,
            vertexShader: `${NOISE}
                uniform float uTime; uniform vec2 uPointer; varying vec3 vN; varying float vD;
                void main(){
                  float d=snoise(normal*0.75+vec3(uTime*0.12,uPointer*0.3));
                  d+=0.18*snoise(normal*1.6-vec3(0.0,uTime*0.16,0.0));
                  vec3 p=position+normal*d*0.3; vD=d;
                  vN=normalize(normalMatrix*normal);
                  gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.0);
                }`,
            fragmentShader: `
                uniform vec3 uA; uniform vec3 uB; uniform vec3 uC; uniform vec3 uBg; varying vec3 vN; varying float vD;
                void main(){
                  float fr=pow(1.0-abs(vN.z),2.2);
                  float l=dot(vN,normalize(vec3(-0.4,0.6,0.7)))*0.5+0.5;
                  vec3 c=mix(uA,uB,smoothstep(-0.5,0.7,vD));
                  c=mix(c*mix(0.55,1.1,l),uC,fr*0.55);
                  gl_FragColor=vec4(c,1.0);
                }`,
        });
        const mesh = new Mesh(new IcosahedronGeometry(1.45, 64), material);
        mesh.position.x = 1.6;
        scene.add(mesh);
        return {
            scene, camera, u,
            update(t, aspect) {
                mesh.rotation.y = t * 0.05;
                // beside the text of a wide block; in a narrow one (a phone) it only
                // rises from the bottom edge, under the text; centered in a picture
                // (options.centered)
                const wide = aspect > 1.2;
                mesh.position.x = wide && !options.centered ? Math.min(1.15 * aspect, 3.0) : options.centered ? 0 : 0.8;
                mesh.position.y = wide || options.centered ? 0 : -Math.tan(Math.PI / 8) * 5.5 - 0.5;
            },
        };
    },

    // Full-bleed flowing color, like light through silk.
    silk(colors) {
        const scene = new Scene();
        const camera = new PerspectiveCamera(50, 1, 0.1, 10);
        const u = uniforms(colors);
        const material = new ShaderMaterial({
            uniforms: u,
            depthTest: false,
            vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.0,1.0); }`,
            fragmentShader: `${NOISE}
                uniform float uTime; uniform vec2 uPointer; uniform vec3 uA; uniform vec3 uB; uniform vec3 uC; uniform vec3 uBg; varying vec2 vUv;
                void main(){
                  vec2 p=vUv*vec2(1.6,1.0)+uPointer*0.05;
                  float n1=snoise(vec3(p*1.3,uTime*0.05));
                  float n2=snoise(vec3(p*2.2+n1*0.6,uTime*0.08+3.0));
                  float band=smoothstep(-0.2,0.9,sin((p.x+p.y*0.6+n2*0.9)*5.0)*0.5+0.5);
                  vec3 c=mix(uBg,uA,smoothstep(-0.3,1.0,n1)*0.6);
                  c=mix(c,uB,smoothstep(0.2,1.0,n2)*0.35);
                  c=mix(c,uC,band*0.08);
                  gl_FragColor=vec4(c,1.0);
                }`,
        });
        scene.add(new Mesh(new PlaneGeometry(2, 2), material));
        return { scene, camera, u };
    },

    // Fine contour lines flowing across the block, like a topographic map.
    contours(colors) {
        const scene = new Scene();
        const camera = new PerspectiveCamera(50, 1, 0.1, 10);
        const u = uniforms(colors);
        const material = new ShaderMaterial({
            uniforms: u,
            depthTest: false,
            transparent: true,
            vertexShader: `varying vec2 vUv; void main(){ vUv=uv; gl_Position=vec4(position.xy,0.0,1.0); }`,
            fragmentShader: `${NOISE}
                uniform float uTime; uniform vec2 uPointer; uniform float uRatio; uniform vec3 uA; uniform vec3 uB; uniform vec3 uBg; varying vec2 vUv;
                void main(){
                  vec2 p=vUv*vec2(2.2,1.3)+uPointer*0.04;
                  float h=snoise(vec3(p*1.1,uTime*0.04))+0.5*snoise(vec3(p*2.3,uTime*0.06+7.0));
                  float lines=h*9.0; float f=fract(lines);
                  float w=fwidth(lines)*1.2;
                  float line=smoothstep(w,0.0,f)+smoothstep(1.0-w,1.0,f);
                  vec3 c=mix(uB,uA,smoothstep(-0.8,0.9,h));
                  gl_FragColor=vec4(mix(uBg,c,line*0.85),1.0);
                }`,
        });
        material.extensions = { derivatives: true };
        scene.add(new Mesh(new PlaneGeometry(2, 2), material));
        return { scene, camera, u };
    },

    // Rings of light turning in depth.
    orbits(colors) {
        const scene = new Scene();
        const camera = new PerspectiveCamera(55, 1, 0.1, 100);
        camera.position.set(0, 0, 7);
        const rings = [];
        const palette = [colors.a, colors.b, colors.c];
        for (let r = 0; r < 9; r++) {
            const radius = 1.2 + r * 0.42;
            const segs = 160;
            const pts = new Float32Array(segs * 6);
            for (let i = 0; i < segs; i++) {
                const a0 = (i / segs) * Math.PI * 2;
                const a1 = ((i + 1) / segs) * Math.PI * 2;
                pts.set([Math.cos(a0) * radius, Math.sin(a0) * radius, 0, Math.cos(a1) * radius, Math.sin(a1) * radius, 0], i * 6);
            }
            const g = new BufferGeometry();
            g.setAttribute("position", new BufferAttribute(pts, 3));
            const ring = new LineSegments(g, new LineBasicMaterial({
                color: new Color(palette[r % 3]), transparent: true, opacity: 0.25 + 0.5 * (1 - r / 9),
            }));
            ring.rotation.x = 1.1 + r * 0.05;
            ring.rotation.y = r * 0.35;
            scene.add(ring);
            rings.push(ring);
        }
        return {
            scene, camera, u: uniforms(colors),
            update(t, aspect, pointer) {
                rings.forEach((ring, i) => {
                    ring.rotation.z = t * (0.04 + i * 0.012) * (i % 2 ? -1 : 1);
                    ring.rotation.x = 1.1 + i * 0.05 + pointer.y * 0.15;
                    ring.rotation.y = i * 0.35 + pointer.x * 0.15;
                });
                scene.position.x = aspect > 1.2 ? 2.2 : 0;
            },
        };
    },
};

export const SCENE_NAMES = Object.keys(SCENES);

/**
 * Mount a scene in ``container`` (absolutely positioned behind the content).
 *
 * @param {HTMLElement} container
 * @param {Object} options { scene, colors: {bg, a, b, c, dark}, speed, interactive, still }
 * @returns {Function} destroy
 */
export function mount(container, options) {
    const build = SCENES[options.scene] || SCENES.terrain;
    let renderer;
    try {
        renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
    } catch {
        return () => {};  // no WebGL: the block keeps its plain background
    }
    const ratio = Math.min(window.devicePixelRatio || 1, 1.75);
    renderer.setPixelRatio(ratio);
    renderer.outputColorSpace = LinearSRGBColorSpace;
    // transparent: the section keeps its own color, gradient or image underneath
    renderer.setClearColor(new Color(options.colors.bg), 0);
    const canvas = renderer.domElement;
    canvas.setAttribute("aria-hidden", "true");
    container.appendChild(canvas);
    const world = build(options.colors, options);
    if (world.u) {
        world.u.uRatio.value = ratio;
    }
    const pointer = new Vector2(...(options.pointer || [0, 0]));
    const target = pointer.clone();
    let aspect = 1;
    const resize = () => {
        const { width, height } = container.getBoundingClientRect();
        if (!width || !height) {
            return;
        }
        renderer.setSize(width, height, false);
        canvas.style.width = "100%";
        canvas.style.height = "100%";
        aspect = width / height;
        world.camera.aspect = aspect;
        world.camera.updateProjectionMatrix();
    };
    resize();
    const speed = options.speed || 1;
    // not 0: the first frame already has some movement in it; a still picture
    // can ask for another moment (options.time) and pointer (options.pointer)
    let time = options.time ?? 3;
    let last = performance.now();
    let frame = null;
    let visible = true;
    const draw = (now) => {
        const dt = Math.min((now - last) / 1000, 0.1);
        last = now;
        time += dt * speed;
        pointer.lerp(target, 0.05);
        if (world.u) {
            world.u.uTime.value = time;
            world.u.uPointer.value.copy(pointer);
        }
        world.update?.(time, aspect, pointer);
        renderer.render(world.scene, world.camera);
    };
    const loop = (now) => {
        draw(now);
        frame = visible ? requestAnimationFrame(loop) : null;
    };
    const onPointer = (ev) => {
        const rect = container.getBoundingClientRect();
        target.set(((ev.clientX - rect.left) / rect.width) * 2 - 1, -(((ev.clientY - rect.top) / rect.height) * 2 - 1));
    };
    const ro = new ResizeObserver(() => {
        resize();
        if (options.still) {
            draw(performance.now());
        }
    });
    ro.observe(container);
    let io;
    if (options.still) {
        draw(performance.now());
    } else {
        // only animate while the block is on screen
        io = new IntersectionObserver(([entry]) => {
            visible = entry.isIntersecting;
            if (visible && !frame) {
                last = performance.now();
                frame = requestAnimationFrame(loop);
            }
        });
        io.observe(container);
        if (options.interactive) {
            window.addEventListener("pointermove", onPointer, { passive: true });
        }
    }
    return () => {
        visible = false;
        if (frame) {
            cancelAnimationFrame(frame);
        }
        ro.disconnect();
        io?.disconnect();
        window.removeEventListener("pointermove", onPointer);
        world.scene.traverse((obj) => {
            obj.geometry?.dispose();
            obj.material?.dispose();
        });
        renderer.dispose();
        renderer.forceContextLoss?.();
        canvas.remove();
    };
}
