// Draws the Universe with plain WebGL2: a baked nebula, stars, orbit lines, and every body as one square that its shader
// turns into a lit ball. No library, no picture files. `painter(canvas)` returns null where WebGL2 is missing.
const NOISE = `
float hash(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float noise(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);
  return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),
             mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*noise(p);p=p*2.03+7.1;a*=.5;}return s;}`;
const HEAD = '#version 300 es\nprecision highp float;\n';
const CAMERA = `uniform vec3 uR,uU,uD,uE;uniform vec2 uShift;uniform float uFocal,uAspect;
vec4 seen(vec3 v){float d=-v.z;return vec4(uFocal/uAspect*v.x-uShift.x*d,uFocal*v.y-uShift.y*d,0.,d);}
vec3 toView(vec3 w){return vec3(dot(w,uR),dot(w,uU),dot(w,uD));}`;

const FULL = HEAD + 'out vec2 q;void main(){vec2 p=vec2(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.);q=p;gl_Position=vec4(p,0,1);}';
const NEBULA = HEAD + NOISE + `in vec2 q;out vec4 o;void main(){
  float a=q.x*3.14159265,b=q.y*1.57079633;vec3 d=vec3(sin(a)*cos(b),sin(b),cos(a)*cos(b));
  vec3 w=d*2.2+vec3(fbm(d*2.+3.),fbm(d*2.+9.),fbm(d*2.+17.))*1.5;
  float band=exp(-pow(dot(d,normalize(vec3(.25,1.,.3)))*2.4,2.));
  float g=pow(fbm(w+1.),2.6),b2=pow(fbm(w*1.3+20.),2.8),v=pow(fbm(w*.9+40.),3.);
  vec3 c=vec3(.020,.024,.030)+vec3(.16,.42,.14)*g*.55+vec3(.10,.28,.52)*b2*.75+vec3(.38,.16,.44)*v*.7;
  c*=.75+2.1*band;c*=.55+.75*smoothstep(.25,.7,fbm(w*3.+60.));
  o=vec4(c,1);}`;
// The heat around the Sun, on the page: uHeat is its middle, its radius (in half heights) and how strong. It bends what is behind it.
const HEAT = `uniform vec4 uHeat;
vec2 shimmer(vec2 at,float aspect,float t){vec2 g=(at-uHeat.xy)*vec2(aspect,1.)/max(uHeat.z,.001);float l=length(g),w=uHeat.w*smoothstep(4.6,1.1,l);
  return w*min(uHeat.z,.3)*.075*vec2(sin(g.y*7.-t*5.)+.6*sin(g.y*15.+g.x*4.-t*8.),.6*sin(g.x*8.+g.y*3.-t*4.))/vec2(aspect,1.);}`;
const SKY = HEAD + NOISE + HEAT + `uniform vec3 uR,uU,uD;uniform vec2 uShift;uniform float uFocal,uAspect;uniform float uT;uniform sampler2D uSky;in vec2 q;out vec4 o;
float dither(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
void main(){vec2 p=q+uShift+shimmer(q,uAspect,uT);vec3 d=normalize(uR*p.x*uAspect/uFocal+uU*p.y/uFocal-uD);
  vec3 c=texture(uSky,vec2(atan(d.x,d.z)/6.2831853+.5,asin(clamp(d.y,-1.,1.))/3.14159265+.5)).rgb;
  float n=floor(uT/9.),s=(uT-n*9.)/.9;                                                  // now and then a shooting star
  if(s<1.){vec3 A=normalize(vec3(sin(n*2.4),.25+.4*fract(n*.618),cos(n*2.4))),way=normalize(cross(A,vec3(cos(n),.6,sin(n))));
    vec3 e=d-A;float l=dot(e,way)-s*.5,far=length(e-way*dot(e,way));
    c+=vec3(.85,.95,1.)*smoothstep(.0022,.0,far)*smoothstep(-.16,0.,l)*step(l,0.)*sin(s*3.14)*step(0.,dot(d,A));}
  if(uHeat.w>.01){vec2 g=(q-uHeat.xy)*vec2(uAspect,1.)/uHeat.z;float l=length(g);              // hot air: a warm haze with wisps that rise
    if(l<6.5){float wisp=fbm(vec3(g*1.1+shimmer(q,uAspect,uT)*6./uHeat.z-vec2(0.,uT*.35),uT*.12));
      c+=uHeat.w*vec3(1.,.36,.09)*(.20*exp(-l*.62)+.75*pow(wisp,3.)*exp(-l*.5))*smoothstep(6.5,3.5,l);}}
  o=vec4(c+(dither(gl_FragCoord.xy)-.5)/255.*1.5,1);}`;
const STAR_V = HEAD + CAMERA + HEAT + `layout(location=0)in vec4 a;layout(location=1)in vec4 b;uniform float uT,uDpr;out vec4 c;void main(){
  gl_Position=seen(toView(a.xyz));gl_Position.xy+=shimmer(gl_Position.xy/max(gl_Position.w,.001),uAspect,uT)*gl_Position.w;gl_Position.z=0.;gl_PointSize=a.w*uDpr;c=vec4(b.rgb,.55+.45*sin(uT*(.4+b.a*1.6)+b.a*40.));}`;
const STAR_F = HEAD + 'in vec4 c;out vec4 o;void main(){float r=length(gl_PointCoord-.5)*2.;float a=exp(-r*r*4.5)*c.a;o=vec4(c.rgb*a,0);}';
const LINE_V = HEAD + CAMERA + 'layout(location=0)in vec3 a;out float d;void main(){vec3 v=toView(a-uE);d=-v.z;gl_Position=seen(v);}';
const LINE_F = HEAD + 'uniform vec4 uInk;in float d;out vec4 o;void main(){if(d<.2)discard;o=vec4(uInk.rgb*uInk.a,0);}';

// Dust around the flyer, drawn out into streaks by speed: a box of points that wraps around the camera.
const DUST_V = HEAD + CAMERA + `layout(location=0)in vec4 a;uniform vec3 uWay;out float c;void main(){
  vec3 p=mod(a.xyz*36.-uE,36.)-18.;c=smoothstep(18.,9.,length(p))*smoothstep(1.,4.,length(p))*(1.-a.w);
  vec3 v=toView(p+uWay*a.w);gl_Position=seen(v);}`;
const DUST_F = HEAD + 'uniform vec4 uInk;in float c;out vec4 o;void main(){o=vec4(uInk.rgb*uInk.a*c,0);}';
const BODY_V = HEAD + CAMERA + `layout(location=0)in vec4 a;layout(location=1)in vec4 b;layout(location=2)in vec4 c;layout(location=3)in vec4 e;layout(location=4)in float f;
out vec2 p;flat out vec3 ink,ink2,light;flat out float kind,seed,flag,alpha;void main(){
  vec2 k=vec2(gl_VertexID&1,gl_VertexID>>1)*2.-1.;kind=b.w;flag=e.w;
  float pad=kind<.5||kind>3.5?4.2:kind<1.5?(flag>.5?2.35:1.4):3.;p=k*pad;
  ink=b.rgb;ink2=c.rgb;seed=c.w;light=normalize(e.xyz-a.xyz);alpha=f;
  vec3 v=toView(a.xyz-uE);v.xy+=p*a.w;gl_Position=seen(v);}`;
const BODY_F = HEAD + NOISE + `uniform vec3 uR,uU,uD;uniform float uT;
in vec2 p;flat in vec3 ink,ink2,light;flat in float kind,seed,flag,alpha;out vec4 o;
vec3 world(vec3 n){return n.x*uR+n.y*uU+n.z*uD;}
vec4 sun(float r){
  float fade=1.-smoothstep(3.,4.2,r);
  float a=atan(p.y,p.x),rays=.75+.5*noise(vec3(cos(a)*2.5,sin(a)*2.5,uT*.18+seed));
  vec3 glow=ink*(.55*exp(-(r-1.)*2.6)*rays+.13*exp(-(r-1.)*.85))*fade;
  if(r>1.02)return vec4(glow,0.);
  vec3 n=world(vec3(p,sqrt(max(0.,1.-r*r))));
  float f=fbm(n*3.2+vec3(0.,uT*.07,seed)),g=fbm(n*8.+f*2.-uT*.05);
  vec3 c=mix(ink*.75,vec3(1.,.99,.93),smoothstep(.25,.72,f*.55+g*.6));
  c+=ink*pow(r,5.)*.55;c*=1.12-.22*r;
  float e=1.-smoothstep(.985,1.02,r);return vec4(mix(glow,c,e),e);}
// The Sun itself (day mode): boiling, with a ring of fire whose tongues lick outwards.
vec4 blaze(float r){
  vec2 way=p/max(r,.001);float h=max(0.,r-1.),fade=1.-smoothstep(3.1,4.2,r);
  float big=fbm(vec3(way*2.3,r*.9-uT*.42)),fine=fbm(vec3(way*6.5+big,r*2.6-uT*1.15));
  float reach=.10+2.6*pow(big,2.6)+.22*fine;                                               // how far the fire gets here
  float fire=pow(max(0.,1.-h/reach),1.5)*(.45+1.1*fine);
  vec3 hot=mix(vec3(.85,.10,.01),vec3(1.,.50,.08),smoothstep(.05,.55,fire));hot=mix(hot,vec3(1.,.90,.52),smoothstep(.5,1.05,fire));
  vec3 glow=(hot*fire*1.25+vec3(1.,.42,.08)*(.50*exp(-h*3.4)+.17*exp(-h*1.0)))*fade;
  if(r>1.02)return vec4(glow,min(.6,fire*.6)*fade);
  vec3 n=world(vec3(p,sqrt(max(0.,1.-r*r))));
  float f=fbm(n*2.6+vec3(0.,uT*.09,3.)),k=fbm(n*7.+f*3.-uT*.11),v=fbm(n*15.+k*2.+uT*.16);
  float t=f*.5+k*.55+v*.25;
  vec3 c=mix(vec3(.80,.16,.01),vec3(1.,.52,.07),smoothstep(.34,.60,t));c=mix(c,vec3(1.,.88,.48),smoothstep(.56,.86,t));
  c=c*(1.22-.30*r*r)+vec3(1.,.55,.14)*pow(r,7.)*.75;                                       // and a burning rim
  float e=1.-smoothstep(.98,1.02,r);return vec4(mix(glow,c,e),max(e,min(.6,fire*.6)));}
vec4 planet(float r){
  vec4 ball=vec4(0.);float z=sqrt(max(0.,1.-r*r));
  float ph=seed*.7+uT*.05;float tip=.35*sin(seed);
  if(r<1.02){
    vec3 n=world(vec3(p,z)/max(1.,r));
    vec3 s=vec3(n.x*cos(tip)-n.y*sin(tip),n.x*sin(tip)+n.y*cos(tip),n.z);
    s=vec3(s.x*cos(ph)+s.z*sin(ph),s.y,-s.x*sin(ph)+s.z*cos(ph));
    vec3 c;float shine=0.;float look=mod(seed,3.);
    if(look<1.){float w=fbm(s*2.5+seed);float t=sin(s.y*13.+w*4.5)*.5+.5;                    // a gas giant: bands and swirls
      c=mix(ink2,ink,t);c=mix(c,vec3(1),.16*smoothstep(.55,.8,fbm(vec3(s.x*3.,s.y*13.,s.z*3.)+seed)));}
    else if(look<2.){float h=fbm(s*2.3+seed),land=smoothstep(.49,.53,h);                       // seas, land and clouds
      c=mix(ink2*(.7+.8*h),ink*(.55+.85*fbm(s*7.+seed)),land);shine=1.-land;
      c=mix(c,vec3(.95),.75*smoothstep(.53,.70,fbm(s*3.4+vec3(uT*.012,seed,0.))));}
    else{float h=fbm(s*3.+seed),k=fbm(s*11.+seed*2.);                                         // rock: ridges and craters
      c=mix(ink2,ink,smoothstep(.3,.68,h))*(.55+.95*k);}
    float d=dot(n,light),day=smoothstep(-.12,.75,d);
    vec3 h=normalize(light+uD);
    c=c*(.13+1.2*day)+vec3(1.,.96,.88)*shine*pow(max(0.,dot(n,h)),42.)*.65*day;
    c+=ink*pow(1.-z,2.6)*(.16+1.15*smoothstep(-.35,.6,d));
    float e=1.-smoothstep(.985,1.02,r);ball=vec4(c*e,e);}
  float side=dot(world(vec3(p/max(r,.001),0.)),light);
  ball.rgb+=(1.-ball.a)*ink*exp(-(max(r,1.)-1.)*15.)*.55*smoothstep(-.5,.7,side)*(1.-smoothstep(1.25,1.4,r));   // its air
  if(flag>.5){vec3 w=normalize(vec3(.32,1.,.18));vec3 N=vec3(dot(w,uR),dot(w,uU),dot(w,uD));
    float rz=-(N.x*p.x+N.y*p.y)/(abs(N.z)<.03?.03:N.z),q=length(vec3(p,rz));
    float a=smoothstep(1.3,1.36,q)*(1.-smoothstep(2.16,2.24,q))*(.28+.72*noise(vec3(q*17.,seed,1.)))*(1.-.85*smoothstep(.03,.0,abs(q-1.86)));
    vec3 at=world(vec3(p,rz));float along=dot(at,light);
    float shade=along<0.?mix(.16,1.,smoothstep(.92,1.04,length(at-light*along))):1.;
    vec4 ring=vec4(mix(ink,vec3(.95,.92,.85),.45)*shade*.85,1.)*a*.62;
    ball=(r>1.||rz>z)?ring+ball*(1.-ring.a):ball;}
  return ball;}
vec4 moon(float r){
  int f=int(flag+.5);bool fresh=(f&1)>0,saved=(f&2)>0,sent=(f&4)>0,hot=(f&8)>0;
  vec4 c=vec4(0.);float z=sqrt(max(0.,1.-r*r));
  if(r<1.08){vec3 n=world(vec3(p,z)/max(1.,r));float d=max(0.,dot(n,light));
    vec3 k=mix(ink,vec3(1),fresh?.45:.12)*(.42+.35*noise(n*4.+seed))+ink*.5*d+vec3(.35)*pow(d,3.);
    if(sent)k=mix(k,vec3(.35),.55);
    float e=1.-smoothstep(.92,1.08,r);c=vec4(k*(hot?1.35:1.)*e,e);}
  float pulse=fresh?.75+.35*sin(uT*2.4+seed*6.):.32;
  c.rgb+=(1.-c.a)*mix(ink,vec3(1),fresh?.35:0.)*exp(-max(0.,r-1.)*2.6)*pulse*.6*(1.-smoothstep(2.2,3.,r));
  float line=0.;vec3 li=vec3(1);
  if(saved){line=1.-smoothstep(.0,.16,abs(r-1.7));li=vec3(1.,.82,.35);}
  if(sent){line=1.-smoothstep(.0,.16,abs(r-1.7));li=vec3(.61,.93,.41);}
  if(hot){line=max(line,1.-smoothstep(.0,.17,abs(r-2.25)));li=mix(li,vec3(1),.6);}
  return vec4(mix(c.rgb,li,line*.95),max(c.a,line*.95));}
// The Moon itself (night mode): seas, craters of three sizes, a dark side and a pale halo.
vec4 luna(float r){
  vec4 c=vec4(0.);
  if(r<1.02){
    vec3 n=world(vec3(p,sqrt(max(0.,1.-r*r)))/max(1.,r)),s=n;float a=uT*.02;s=vec3(s.x*cos(a)+s.z*sin(a),s.y,s.z*cos(a)-s.x*sin(a));
    float k=.80-.34*smoothstep(.46,.60,fbm(s*1.7+4.))+.22*(fbm(s*9.)-.5),size=2.1;
    for(int i=0;i<3;i++){
      vec3 q=s*size+float(i)*7.3,cell=floor(q);
      for(int j=0;j<8;j++){vec3 at=cell+vec3(j&1,(j>>1)&1,j>>2)+floor(fract(q)-.5);
        float h=hash(at+.5);if(h<.66)continue;
        float d=length(q-at-.5-.3*(vec3(hash(at+3.1),hash(at+5.7),hash(at+9.2))-.5))/(.75*h*h-.2+.12*fbm(q*2.5));
        k+=(-.12*(1.-smoothstep(.4,.95,d))+.09*smoothstep(.7,.95,d)*(1.-smoothstep(1.,1.5,d)))/(1.+.3*float(i));}
      size*=2.1;}
    float day=smoothstep(-.08,.55,dot(n,light)),e=1.-smoothstep(.985,1.02,r);
    c=vec4(ink*k*(.06+1.08*day)*e,e);}
  float side=dot(world(vec3(p/max(r,.001),0.)),light);
  c.rgb+=(1.-c.a)*ink2*(.42*exp(-(max(r,1.)-1.)*7.)+.13*exp(-(max(r,1.)-1.)*1.9))*(.55+.45*side)*(1.-smoothstep(2.1,3.,r));
  return c;}
void main(){float r=length(p);vec4 c=kind<.5?sun(r):kind<1.5?planet(r):kind<2.5?moon(r):kind<3.5?luna(r):blaze(r);if(c.a+c.r+c.g+c.b<.003)discard;o=c*alpha;}`;

const FLOATS = 17, ORBIT_POINTS = 160;
export { FLOATS, ORBIT_POINTS };

export function painter(canvas) {
  const gl = canvas.getContext('webgl2', { alpha: false, antialias: true, depth: false, powerPreference: 'high-performance' });
  if (!gl) return null;
  const program = (vs, fs) => {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    const at = {};
    return { p, u: name => (at[name] ??= gl.getUniformLocation(p, name)) };
  };
  const nebula = program(FULL, NEBULA), sky = program(FULL, SKY), star = program(STAR_V, STAR_F), line = program(LINE_V, LINE_F), dust = program(DUST_V, DUST_F), body = program(BODY_V, BODY_F);
  const layout = (buffer, sizes, instanced) => {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao); gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    const stride = sizes.reduce((a, b) => a + b) * 4;
    let at = 0;
    sizes.forEach((n, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, stride, at); if (instanced) gl.vertexAttribDivisor(i, 1); at += n * 4; });
    gl.bindVertexArray(null);
    return vao;
  };

  // the nebula is worked out once, into a map of the whole sky
  const W = 2048, H = 1024, map = gl.createTexture(), frame = gl.createFramebuffer(), empty = gl.createVertexArray();
  gl.bindTexture(gl.TEXTURE_2D, map);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, W, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
  gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, map, 0);
  gl.viewport(0, 0, W, H); gl.useProgram(nebula.p); gl.bindVertexArray(empty); gl.drawArrays(gl.TRIANGLES, 0, 3);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null);

  const STARS = 2600, dots = new Float32Array(STARS * 8);
  for (let i = 0; i < STARS; i++) {
    const y = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, r = Math.sqrt(1 - y * y), warm = Math.random(), big = Math.random() ** 9;
    dots.set([r * Math.cos(a), y, r * Math.sin(a), 1.6 + big * 6, .75 + warm * .25, .85, 1.05 - warm * .35, Math.random()], i * 8);
  }
  const starBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, starBuffer); gl.bufferData(gl.ARRAY_BUFFER, dots, gl.STATIC_DRAW);
  const starVao = layout(starBuffer, [4, 4]);
  const GRAINS = 420, grains = new Float32Array(GRAINS * 8);
  for (let i = 0; i < GRAINS; i++) { const p = [Math.random(), Math.random(), Math.random()]; grains.set([...p, 0, ...p, 1], i * 8); }
  const dustBuffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, dustBuffer); gl.bufferData(gl.ARRAY_BUFFER, grains, gl.STATIC_DRAW);
  const dustVao = layout(dustBuffer, [4]);
  const lineBuffer = gl.createBuffer(), lineVao = layout(lineBuffer, [3]);
  const bodyBuffer = gl.createBuffer(), bodyVao = layout(bodyBuffer, [4, 4, 4, 4, 1], true);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  return {
    circles(points) { gl.bindBuffer(gl.ARRAY_BUFFER, lineBuffer); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW); },
    // `lines`: one [r, g, b, alpha] per circle (an orbit, a gate), in the order of circles(); `bodies`: FLOATS numbers each, the far ones first
    draw({ eye, cam, t, dpr, lines, bodies, count, way, haste, heat = [0, 0, 1, 0] }) {
      const w = canvas.width, h = canvas.height;
      const use = pr => {
        gl.useProgram(pr.p);
        for (const [k, v] of [['uR', eye.R], ['uU', eye.U], ['uD', eye.D], ['uE', eye.E]]) gl.uniform3fv(pr.u(k), v);
        gl.uniform2fv(pr.u('uShift'), cam.shift); gl.uniform1f(pr.u('uFocal'), cam.focal); gl.uniform1f(pr.u('uAspect'), w / h);
        gl.uniform1f(pr.u('uT'), t); gl.uniform1f(pr.u('uDpr'), dpr); gl.uniform4fv(pr.u('uHeat'), heat);
      };
      gl.viewport(0, 0, w, h);
      use(sky); gl.bindVertexArray(empty); gl.drawArrays(gl.TRIANGLES, 0, 3);
      use(star); gl.bindVertexArray(starVao); gl.drawArrays(gl.POINTS, 0, STARS);
      if (haste > .02) {                                       // `way`: how far a streak reaches, `haste` 0..1: how bright
        use(dust); gl.bindVertexArray(dustVao); gl.uniform3fv(dust.u('uWay'), way); gl.uniform4fv(dust.u('uInk'), [.72, .86, 1, haste]);
        gl.drawArrays(gl.LINES, 0, GRAINS * 2);
      }
      use(line); gl.bindVertexArray(lineVao);
      lines.forEach((ink, i) => { gl.uniform4fv(line.u('uInk'), ink); gl.drawArrays(gl.LINE_LOOP, i * ORBIT_POINTS, ORBIT_POINTS); });
      use(body); gl.bindVertexArray(bodyVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, bodyBuffer); gl.bufferData(gl.ARRAY_BUFFER, bodies.subarray(0, count * FLOATS), gl.DYNAMIC_DRAW);
      gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, count);
    },
    free() { gl.getExtension('WEBGL_lose_context')?.loseContext(); },
  };
}
