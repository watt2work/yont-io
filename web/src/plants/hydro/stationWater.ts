import { BufferGeometry, DoubleSide, Float32BufferAttribute, type Group, Mesh, MeshPhongMaterial, MirroredRepeatWrapping, SRGBColorSpace, TextureLoader } from 'three'
import reservoirPhoto from './media/reservoir-water.webp'
import tailracePhoto from './media/tailrace-water.webp'

// These flows illustrate the exterior geometry. Measured or simulated discharge belongs to Plants.
export const spillBayOffsets=[-23,-9,5] as const
export const channel={x:-19,z:30,angle:-.55,width:8,length:53}
export type WaterTime={value:number}
type Surface='reservoir'|'river'|'chute'|'return'|'stream'
type Point=[number,number,number]

export function waterSurface(kind:Surface,time:WaterTime,repaint?:()=>void) {
  const still=kind==='reservoir'
  const photo=new TextureLoader().load(still?reservoirPhoto:tailracePhoto,()=>{if(!disposed)repaint?.()})
  let disposed=false
  photo.wrapS=photo.wrapT=MirroredRepeatWrapping;photo.colorSpace=SRGBColorSpace;photo.anisotropy=4
  const mat=new MeshPhongMaterial({map:photo,color:'#ffffff',specular:still?'#93b8c8':'#7c9d9e',shininess:still?85:34,
    side:DoubleSide,vertexColors:true,transparent:true,depthWrite:false})
  mat.addEventListener('dispose',()=>{disposed=true})
  mat.customProgramCacheKey=()=>'hes-water-v1-'+kind
  mat.onBeforeCompile=shader=>{
    shader.uniforms.waterSeconds=time
    const declarations='uniform float waterSeconds; varying vec2 surfaceXZ; varying float bankU;\n'
    shader.vertexShader=declarations+shader.vertexShader
    shader.vertexShader=shader.vertexShader.replace('#include <beginnormal_vertex>',`#include <beginnormal_vertex>
      surfaceXZ=position.xz; bankU=uv.x;
      vec2 p=surfaceXZ;
      float a=p.x*.58+p.y*.36-waterSeconds*.86+.52*sin(p.y*.22+p.x*.12);
      float b=p.y*.93-p.x*.39-waterSeconds*1.07+.39*cos(p.x*.27-p.y*.16);
      objectNormal.x += .084*cos(a)+.043*sin(b);
      objectNormal.z += .086*sin(b)-.028*cos(a);`)
    shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>',`#include <begin_vertex>
      transformed.y+=${still?'.021':'.038'}*sin(a)+.016*cos(b);`)
    shader.fragmentShader=declarations+shader.fragmentShader
    const define='#define REGION_'+kind.toUpperCase()+'\n'
    shader.fragmentShader=define+shader.fragmentShader.replace('#include <map_fragment>',`
      float tm=waterSeconds;
      vec2 coord=surfaceXZ;
      float edge=smoothstep(.55,1.,abs(bankU*2.-1.));
      vec2 uv1=coord*vec2(.043,.039), uv2=coord.yx*vec2(.083,-.071);
      float speed=.15;
      #ifdef REGION_RESERVOIR
        speed=.023;
      #endif
      uv1.y-=tm*speed; uv2.x-=tm*speed*.63;
      uv1.x+=.06*sin(coord.y*.12+tm*.28)+.035*sin(coord.x*.28-tm*.21);
      float grain=texture2D(map,uv2).g;
      float filaments=texture2D(map,uv1+vec2(grain*.16,grain*.09)).g;
      float ripples=.52*sin(coord.x*1.13+coord.y*.62+grain*6.-tm*.88)+.30*cos(coord.x*.49-coord.y*.83+filaments*4.+tm*.64)+.18*sin(coord.y*1.47+grain*9.);
      float glint=smoothstep(.73,.97,ripples)*(.25+.55*grain);
      vec3 deep=vec3(.014,.069,.077),shoal=vec3(.065,.148,.113);
      vec3 water=mix(deep,shoal,edge*.75+grain*.23);
      float aeration=.0;
      #ifdef REGION_RIVER
        float below=max(coord.y+23.,0.);
        float lanes=.0;
        for(int i=0;i<3;i++){
          float centre=-82.8+float(i)*14.+below*.14;
          float lateral=(coord.x-centre)/(4.8+below*.083);
          lanes+=exp(-lateral*lateral);
        }
        aeration=.026+smoothstep(-33.,-22.,coord.y)*min(1.,lanes)*exp(-below*.048)*.80+.025*edge;
      #endif
      #ifdef REGION_CHUTE
        aeration=.39+.46*smoothstep(-38.,-19.,coord.y);
      #endif
      #ifdef REGION_RETURN
        aeration=.13+.24*smoothstep(15.,50.,coord.y);
      #endif
      #ifdef REGION_STREAM
        aeration=.03+.07*edge;
      #endif
      float web=smoothstep(.15,.66,filaments*.80+grain*.29);
      #ifdef REGION_CHUTE
        float stream=texture2D(map,vec2(coord.x*.25+grain*.26,coord.y*.038-tm*.17)).g;
        web=mix(web,smoothstep(.10,.61,stream),.49);
      #endif
      vec3 reflected=vec3(.25,.34,.38)*(glint*.13+filaments*.13);
      #ifdef REGION_RESERVOIR
        water=mix(water,vec3(.037,.077,.049),edge*(.32+grain*.26));
        reflected+=vec3(.17,.22,.23)*(.16+.20*grain+.09*filaments);
      #endif
      diffuseColor.rgb*=mix(water+reflected,vec3(.70,.84,.84),clamp(web*aeration,0.,.94));
    `)
  }
  return mat
}

// Rows follow the centreline. Across-stream UVs also provide a shoreline and wall mask.
export function waterRibbon(group:Group,kind:Surface,time:WaterTime,rows:number,across:number,
  point:(along:number,cross:number)=>Point,repaint?:()=>void,fringe=false){
  const positions:number[]=[],uv:number[]=[],tint:number[]=[],indices:number[]=[]
  for(let i=0;i<=rows;i++)for(let j=0;j<=across;j++){
    const u=j/across,v=i/rows,[x,y,z]=point(v,u*2-1)
    positions.push(x,y,z);uv.push(u,v);tint.push(1,1,1,fringe?Math.min(1,(275-Math.abs(z))/28):1)
    if(i<rows && j<across){const n=i*(across+1)+j;indices.push(n,n+across+1,n+1,n+1,n+across+1,n+across+2)}
  }
  const geometry=new BufferGeometry()
  geometry.setAttribute('position',new Float32BufferAttribute(positions,3));geometry.setAttribute('uv',new Float32BufferAttribute(uv,2))
  geometry.setAttribute('color',new Float32BufferAttribute(tint,4));geometry.setIndex(indices);geometry.computeVertexNormals()
  const mesh=new Mesh(geometry,waterSurface(kind,time,repaint))
  mesh.name='water-'+kind;mesh.receiveShadow=true;mesh.renderOrder=2;group.add(mesh)
}
export function addDischarge(group:Group,damX:number,time:WaterTime,repaint?:()=>void){
  for(const offset of spillBayOffsets){
    waterRibbon(group,'chute',time,28,8,(v,c)=>{
      const z=-41+v*24, grade=Math.min(1,Math.max(0,(z+38)/18))
      // Follow the concrete chute down to the apron and flare into the plunge pool.
      const y=6.82-6.35*(grade*grade*(3-2*grade))
      return [damX+offset+c*(4.55+1.7*grade),Math.max(y,3.43-.234*(z+29.7)),z]
    },repaint)
  }
  const {x,z,angle,width,length}=channel
  waterRibbon(group,'return',time,36,6,(v,c)=>{
    const longitudinal=(v-.5)*length,lateral=c*width*.5
    return [x+Math.sin(angle)*longitudinal+Math.cos(angle)*lateral,.77-v*.26,z+Math.cos(angle)*longitudinal-Math.sin(angle)*lateral]
  },repaint)
}
