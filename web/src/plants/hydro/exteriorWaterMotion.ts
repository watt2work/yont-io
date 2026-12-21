// A single low-frequency repaint is sufficient for the illustrative outdoor flow.
export function exteriorWaterMotion(host:HTMLElement,repaint:()=>void) {
  const time={value:0},reduced=matchMedia('(prefers-reduced-motion: reduce)')
  let onscreen=false,eligible=false,previous=0,timer:ReturnType<typeof setTimeout>|undefined
  function stop(){if(timer!==undefined)clearTimeout(timer);timer=undefined;previous=0}
  function active(){return eligible && onscreen && !document.hidden && !reduced.matches}
  function wake(){stop();repaint()}
  function update(visibleWater:boolean,frozen=false){
    eligible=visibleWater
    if(frozen)time.value=0
    if(!active()||frozen){stop();return}
    const now=performance.now()
    if(previous)time.value+=Math.min(.18,(now-previous)/1000)
    previous=now
    if(timer===undefined)timer=setTimeout(()=>{timer=undefined;if(active())repaint()},80)
  }
  const visibility=new IntersectionObserver(entries=>{onscreen=entries.some(e=>e.isIntersecting);wake()})
  visibility.observe(host);document.addEventListener('visibilitychange',wake);reduced.addEventListener('change',wake)
  return {time,update,dispose(){eligible=false;stop();visibility.disconnect();document.removeEventListener('visibilitychange',wake);reduced.removeEventListener('change',wake)}}
}
