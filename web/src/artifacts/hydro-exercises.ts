// New teaching material, 2026-12-24. Sources describe principles, not the invented inputs.
type Text = {tr:string; en:string}
const both = (tr:string, en:string):Text => ({tr,en})
type Knob = { label:Text; unit:string; min:number; max:number; start:number }
const knob = (tr:string,en:string,unit:string,min:number,max:number,start:number):Knob =>
  ({ label:both(tr,en), unit, min, max, start })

export type Exercise = {
  id:string; title:Text; question:Text; assumption:Text
  fields:Knob[]; formula:string; unit:string; source:string; url:string
  solve:(values:number[])=>number
}
export const exercises:Exercise[] = [
  {
    id:'HYD-ROUNDTRIP', title:both('Pompajlı HES · Çevrim enerjisi','Pumped hydro · Round-trip energy'),
    question:both('Üst hazneye su basmak için kullanılan enerjinin ne kadarı geri alınır?',
      'How much of the electricity spent pumping uphill returns to the grid?'),
    assumption:both('Başlangıç ve bitiş su seviyeleri aynı. Çevrim verimi pompa ve türbin kayıplarını birlikte içerir.',
      'Water levels return to their starting points. Round-trip efficiency includes pumping and generation losses.'),
    fields:[knob('Pompa tüketimi','Pumping input','MWh',10,250,80),knob('Çevrim verimi','Round-trip efficiency','%',50,95,75)],
    formula:'Eₒᵤₜ = Eᵢₙ × η / 100', unit:'MWh', solve:([energy, efficiency])=>energy*efficiency/100,
    source:'U.S. DOE · Pumped Storage Hydropower', url:'https://www.energy.gov/cmei/water/pumped-storage-hydropower',
  },
  {
    id:'HYD-STORAGE',title:both('Barajlı HES · Hazne dengesi','Reservoir hydro · Water balance'),
    question:both('Altı saat sonra haznedeki su hacmi ne kadar değişir?',
      'How much does the stored water volume change over six hours?'),
    assumption:both('Debiler sabit. Buharlaşma, yağış ve sızıntı hesaba katılmıyor. Eksi değer suyun azaldığını gösterir.',
      'Flows are constant. Rain, evaporation and seepage are ignored. A negative value means less water in storage.'),
    fields:[knob('Giren su','Inflow','m³/s',0,50,18),knob('Toplam çıkış','Total outflow','m³/s',0,50,21)],
    formula:'ΔV = (Qᵢₙ − Qₒᵤₜ) × 6 × 3 600', unit:'m³', solve:([inflow,outflow])=>(inflow-outflow)*21600,
    source:'USGS · Water Budgets, Circular 1308',url:'https://pubs.usgs.gov/circ/2007/1308/',
  },
  {
    id:'HYD-POWER',title:both('Nehir tipi HES · Türbin gücü','Run-of-river hydro · Turbine power'),
    question:both('Sabit net düşüde debi değişirse üretilen güç ne olur?',
      'How much power is generated as flow varies at a fixed net head?'),
    assumption:both('Net düşü 24 m, su yoğunluğu 1 000 kg/m³ ve yerçekimi ivmesi 9,81 m/s² alınır. Verim türbin ve jeneratörü kapsar.',
      'Net head is 24 m, density is 1,000 kg/m³ and gravity is 9.81 m/s². Efficiency includes both turbine and generator.'),
    fields:[knob('Türbin debisi','Turbine flow','m³/s',0,20,5),knob('Toplam verim','Overall efficiency','%',50,95,85)],
    formula:'P = 9.81 × Q × 24 × η / 100',unit:'kW',solve:([flow,efficiency])=>9.81*flow*24*efficiency/100,
    source:'University of Washington · ME 342, §2',url:'https://courses.washington.edu/me342/hw9sol.pdf#page=3',
  },
  {
    id:'HYD-CAPACITY',title:both('HES · Aylık kapasite faktörü','Hydro · Monthly capacity factor'),
    question:both('Bir ay boyunca tesisin kapasite faktörü kaç olur?',
      'What capacity factor does the hydro plant achieve over one month?'),
    assumption:both('Kurulu güç 10 MW ve ay 30 gün. Tam güçte üretilebilecek enerji 7 200 MWh.',
      'The hydro plant is rated at 10 MW. In a 30-day month, continuous full output would yield 7,200 MWh.'),
    fields:[knob('Aylık üretim','Monthly output','MWh',0,7200,2700)],
    formula:'CF = 100 × E / (10 × 30 × 24)',unit:'%',solve:([energy])=>100*energy/7200,
    source:'U.S. EIA · Capacity factor',url:'https://www.eia.gov/tools/glossary/index.php?id=Capacity_factor',
  },
]
