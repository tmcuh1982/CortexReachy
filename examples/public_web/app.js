import * as T from '/three.module.js'

const canvas = document.querySelector('canvas')
const state = document.querySelector('#state')
const sites = [...document.querySelectorAll('nav button')]
const controls = document.querySelectorAll('fieldset')
let site = 0

function select(index) {
  site = index
  sites.forEach((button,i) => button.setAttribute('aria-pressed', String(index === i)))
}
sites.forEach((button,i) => button.onclick = () => select(i))

async function render(){
 const renderer=new T.WebGLRenderer({canvas,alpha:true,antialias:true})
 renderer.setPixelRatio(Math.min(2,devicePixelRatio))
 const scene=new T.Scene(),camera=new T.PerspectiveCamera(36,1,.01,8)
 const light=new T.DirectionalLight(0xfff6ea,2.4);light.position.set(3,-2,4)
 scene.add(light,new T.HemisphereLight(0xe9f9ff,0xa0b2cc,1.8))
 const [raw,parts]=await (await fetch('/geometry')).json()
 const geo={}
 for(const [id,[pos,idx]] of Object.entries(raw)){
  const g=geo[id]=new T.BufferGeometry()
  g.setAttribute('position',new T.Float32BufferAttribute(pos,3));g.setIndex(idx);g.computeVertexNormals()
 }
 const robots=[0,1].map(i=>{
  const group=new T.Group();scene.add(group);group.rotation.x=-Math.PI/2
  return parts.map(([id,rgb])=>{
   const mesh=new T.Mesh(geo[id],new T.MeshStandardMaterial({color:new T.Color(...rgb,T.SRGBColorSpace),roughness:.48}))
   mesh.matrixAutoUpdate=false;group.add(mesh);return mesh
  })
 })
 let yaw=0,zoom=1,last=null,dirty=true
 canvas.onpointerdown=e=>{last=e.clientX;canvas.setPointerCapture(e.pointerId)}
 canvas.onpointermove=e=>{if(last!==null){yaw+=(e.clientX-last)*.012;last=e.clientX;dirty=true}}
 canvas.onlostpointercapture=()=>last=null
 canvas.onwheel=e=>{e.preventDefault();zoom=T.MathUtils.clamp(zoom+e.deltaY*.001,.55,2);dirty=true}
 new ResizeObserver(()=>dirty=true).observe(canvas)
 function draw(){
  requestAnimationFrame(draw)
  if(!dirty)return
  dirty=false
  const w=canvas.clientWidth,h=canvas.clientHeight
  if(!w||!h)return
  if(canvas.width!==Math.floor(w*renderer.getPixelRatio())||canvas.height!==Math.floor(h*renderer.getPixelRatio()))renderer.setSize(w,h,false)
  camera.aspect=w/(2*h);camera.updateProjectionMatrix()
  const d=Math.max(.84,.42/camera.aspect)*zoom
  camera.position.set(d*Math.cos(yaw),.17+d*.16,d*Math.sin(yaw));camera.lookAt(0,.17,0)
  renderer.setScissorTest(true)
  for(let i=0;i<2;i++){
   robots.forEach((r,j)=>r[0].parent.visible=i===j)
   renderer.setViewport(i*w/2,0,w/2,h);renderer.setScissor(i*w/2,0,w/2,h);renderer.render(scene,camera)
  }
 }
 draw()

 const ws = new WebSocket('ws://' + location.host + '/scene')
 ws.binaryType = 'arraybuffer'
 ws.onclose = () => {
   controls.forEach(group => group.disabled = true)
   state.textContent = 'Session terminée'
 }
 document.querySelectorAll('[data-c]').forEach(button => {
   button.onclick = () => {
     if (ws.readyState === WebSocket.OPEN) ws.send(site + ':' + button.dataset.c)
   }
 })
 ws.onmessage = e => {
  if (typeof e.data === 'string') {
   const [i,,line] = JSON.parse(e.data)
   document.querySelector('#speaker').textContent = 'Jarvis · ' + sites[i].textContent
   document.querySelector('#reply').textContent = line
   return
  }
  if (controls[0].disabled) {
   state.textContent = '● En direct'
   controls.forEach(group => group.disabled = false)
  }
  const a=new Float32Array(e.data)
  let n=0
  for(const meshes of robots)for(const m of meshes){
   m.matrix.set(a[n+3],a[n+4],a[n+5],a[n],a[n+6],a[n+7],a[n+8],a[n+1],a[n+9],a[n+10],a[n+11],a[n+2],0,0,0,1)
   m.matrixWorldNeedsUpdate=true;n+=12
  }
  dirty=true
 }
}

async function start() {
 const settings = await (await fetch('/settings')).json()
 select(settings.site === 'PL' ? 1 : 0)
 if (settings.prompt) {
   document.querySelector('#mux').hidden = false
   document.querySelector('#prompt').textContent = settings.prompt
   const button = document.querySelector('#generate')
   const answer = document.querySelector('#answer')
   button.onclick = async () => {
     button.disabled = true
     answer.textContent = 'Génération…'
     try {
       const response = await fetch('/greeting', {
         method:'POST', headers:{'X-Demo-Action':'greeting'}, credentials:'omit'
       })
       if (!response.ok) throw new Error()
       answer.textContent = await response.text()
     } catch {
       answer.textContent = 'Réponse indisponible ou non vérifiée. La simulation reste disponible.'
     } finally {
       button.disabled = false
     }
   }
 }
 await render()
}
start().catch(() => state.textContent = 'Vérifier WebGL et le serveur')
