import { LngLat, type CustomLayerInterface, type Map as GlobeMap } from 'maplibre-gl'
import { Box3, Camera, DirectionalLight, type Group, HemisphereLight, LoadingManager, Matrix4, Scene, Vector3, WebGLRenderer } from 'three'
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js'
import { sitePath } from '../api'
import { disposeExterior as dispose, illustrativeExterior } from './exterior'
import { modelledModel, modelledSite } from './modelledSites'
import type { Layer } from './layers'
import type { AtlasSite } from './sites'
import { exteriorWaterMotion } from '../plants/hydro/exteriorWaterMotion'
import { localSun, type Sun } from './solar'

type Exterior = { key:string; abort:AbortController; body?:Group; span?:number }
export function exteriorLayer(getSites: () => AtlasSite[], getSun: () => Sun, getLayers: () => Layer[], getWaterMode:()=> 'live'|'paused'|'history',
  status: (id:string, value:'loading'|'ready'|'error') => void) {
  const camera=new Camera(), scene=new Scene(), ambient=new HemisphereLight('#edf5ff','#93927a',1.1)
  const light=new DirectionalLight('#fff1d3',1.7), projection=new Matrix4(), model=new Matrix4()
  light.castShadow=true
  Object.assign(light.shadow.camera,{left:-180,right:180,top:180,bottom:-180,near:1,far:760})
  light.shadow.camera.updateProjectionMatrix()
  light.shadow.mapSize.set(1024,1024)
  light.shadow.normalBias=.2
  scene.add(ambient,light)
  const cache=new Map<string,Exterior>()
  let shadowBody:Group|undefined, shadowMask='', textureRevision=0, shadowRevision=-1
  const shadowSun=new Vector3()
  function textureReady(){textureRevision++;map.triggerRepaint()}
  let map:GlobeMap, renderer:WebGLRenderer, motion:ReturnType<typeof exteriorWaterMotion>|undefined
  function forget(id:string, entry:Exterior) {
    entry.abort.abort()
    if (entry.body) dispose(entry.body)
    cache.delete(id)
  }
  function sync() {
    const sites = getSites()
    for (const [id,entry] of cache) if (!sites.some(s=>s.id===id && key(s)===entry.key)) forget(id,entry)
    map?.triggerRepaint()
  }
  function key(site:AtlasSite) {
    return JSON.stringify([site.model,site.modelFile,site.exterior,site.technology,site.thermal,site.site.equipmentIds,site.bearing,site.point,site.solarStorage])
  }
  async function load(site:AtlasSite,entry:Exterior) {
    try {
      let body:Group
      if (site.model==='illustrative') {
        const technology=site.thermal ? 'combined-cycle' : site.technology
        // A site can name a modelled plant on measured terrain instead of the generic illustration.
        const modelled=modelledSite(site.exterior)?.technology===technology ? await modelledModel(site.exterior) : undefined
        body=modelled ? modelled.exterior({waterTime:motion?.time, repaint:textureReady})
          : illustrativeExterior(technology, { storage: site.solarStorage, waterTime:motion?.time, repaint:textureReady })
      }
      else {
        const response=await fetch(sitePath('/api/v1/atlas/exterior?'+new URLSearchParams({site_id:site.id}),site.id),
          {signal:entry.abort.signal,credentials:'same-origin'})
        if (!response.ok) throw new Error('Exterior unavailable')
        // Installed GLBs must be self-contained, including textures.
        const manager = new LoadingManager().setURLModifier(url => {
          if (!url.startsWith('blob:') && !url.startsWith('data:')) throw new Error('External GLB resource')
          return url
        })
        const gltf=await new GLTFLoader(manager).parseAsync(await response.arrayBuffer(),'')
        body=gltf.scene
      }
      if (entry.abort.signal.aborted) {dispose(body);return}
      body.rotation.y=-site.bearing*Math.PI/180
      entry.body=body
      // Measured-terrain exteriors: keep them while the camera roams over their terrain.
      if (site.exterior) entry.span=modelledSite(site.exterior)?.span ?? 2400
      if (site.model === 'package') {
        const bounds = new Box3().setFromObject(body)
        if (!bounds.isEmpty()) {
          const x = Math.max(Math.abs(bounds.min.x), Math.abs(bounds.max.x))
          const z = Math.max(Math.abs(bounds.min.z), Math.abs(bounds.max.z))
          entry.span = Math.max(1, 2.2 * Math.hypot(x, z), 2.2 * (bounds.max.y - bounds.min.y))
        }
      }
      status(site.id,'ready')
      map.triggerRepaint()
    } catch { if (!entry.abort.signal.aborted) status(site.id,'error') }
  }
  // Before an exterior has loaded: the the wind farm ridge is five kilometres across, so a camera on one of its
  // turbines (Plants → Atlas) must start the load though the catalogue point is off screen.
  const firstSpan=(site:{exterior?:string})=>modelledSite(site.exterior)?.span ?? 960
  const layer:CustomLayerInterface = {
    id:'atlas-exteriors',type:'custom',renderingMode:'3d',
    onAdd(bound,gl) {
      map=bound
      motion=exteriorWaterMotion(map.getCanvas(),()=>map.triggerRepaint())
      renderer=new WebGLRenderer({canvas:map.getCanvas(),context:gl as WebGL2RenderingContext,antialias:true})
      renderer.autoClear=false
      renderer.shadowMap.enabled=true;renderer.shadowMap.autoUpdate=false
    },
    render(_gl,args) {
      const bounds=map.getBounds()
      const centre=map.getCenter()
      // An inspection camera can see the spillway even after the catalogue point leaves the viewport.
      const visible=map.getZoom()<12 ? [] : getSites().filter(site=>site.model && site.point &&
        (bounds.contains(site.point)||centre.distanceTo(LngLat.convert(site.point))<(cache.get(site.id)?.span??firstSpan(site))/2))
      for (const [id,entry] of cache) if (!visible.some(site=>site.id===id)) forget(id,entry)
      const mode=getWaterMode()
      const hydroVisible=visible.some(site=>site.model==='illustrative'&&site.technology==='hydro')
      motion?.update(mode==='live' && hydroVisible && getLayers().includes('water'),mode==='history')
      if (!visible.length) return
      projection.fromArray(args.defaultProjectionData.mainMatrix)
      renderer.resetState()
      // Shadow passes restore Three's viewport. Keep it in drawing-buffer pixels
      // when MapLibre resizes the shared canvas, including on screen rotation.
      renderer.setViewport(0,0,map.getCanvas().width,map.getCanvas().height)
      for (const site of visible) {
        const origin=site.point!
        let entry=cache.get(site.id)
        if (!entry) {
          entry={key:key(site),abort:new AbortController()}
          cache.set(site.id,entry)
          status(site.id,'loading')
          void load(site,entry)
        }
        if (!entry.body) continue
        const sun=localSun(getSun(),origin)
        ambient.intensity=.66+Math.max(0,sun.up)*1.1
        light.intensity=Math.max(0,Math.min(1,sun.up*6))*1.9
        light.position.set(sun.east,sun.up,-sun.north).multiplyScalar(350)
        model.fromArray(map.transform.getMatrixForModel(origin,0))
        camera.projectionMatrix.multiplyMatrices(projection,model)
        camera.projectionMatrixInverse.copy(camera.projectionMatrix).invert()
        if (site.model==='illustrative') for (const child of entry.body.children) {
          if (child.name) child.visible=getLayers().includes(child.name as Layer)
        }
        // Reuse stationary shadows between water frames until sunlight, the model, or a layer changes.
        const mask=getLayers().join('|')
        renderer.shadowMap.needsUpdate=shadowBody!==entry.body || shadowMask!==mask ||
          shadowRevision!==textureRevision || shadowSun.distanceToSquared(light.position)>.04
        shadowBody=entry.body;shadowMask=mask;shadowRevision=textureRevision;shadowSun.copy(light.position)
        scene.add(entry.body); renderer.render(scene,camera); scene.remove(entry.body)
      }
    },
    onRemove() { motion?.dispose(); for (const [id,entry] of cache) forget(id,entry); light.shadow.dispose(); renderer?.dispose() }
  }
  return {layer,sync,packageSpan: (id: string) => cache.get(id)?.span}
}
