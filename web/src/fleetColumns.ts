import type { Language } from './preferences'

export type FleetColumn = { field:string; label:Record<Language,string>; visible:boolean; format:'text'|'number'|'date'; unit:string }
const column = (field:string,en:string,tr:string): FleetColumn => ({ field,label:{en,tr},visible:true,format:'text',unit:'' })
export const defaultColumns = [
  column('plant','Plant','Tesis'), column('category','Technology','Teknoloji'), column('commissioned','Commissioned','Devreye alma'),
  column('units','Units','Üniteler'), column('now','Now (MW)','Anlık (MW)'), column('installed','Installed (MW)','Kurulu (MW)'),
  { ...column('atlas','Atlas','Atlas'), visible:false }, column('twin','Digital Twin','Dijital ikiz'),
]
export const customField = /^[a-zA-Z][a-zA-Z0-9_-]{0,47}$/
