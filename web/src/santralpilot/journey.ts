import type { TwinLevel } from './caseTwin'
import type { Coordinates } from '../fleetMap'
export type TrialScope={revision:string;synthetic:boolean;site_id:string;site:string;region:string;coordinates:Coordinates;unit_id:string;unit:string;zone:string;part:string;pad_id:string|null}
export type JourneyEvent={seq:number;actor:string;phase:string;at:string}
export type Journey={scope:TrialScope;events:JourneyEvent[]}
export const steps=[
  {id:'map',label:'Map',title:'Vaka hangi tesiste?',yontIo:'Map, vaka kapsamındaki tesisin katalog koordinatını gösterir.',model:'Konum seçimini yont.io yapar. Modelin girdisi C01 ölçüm paketidir.'},
  {id:'atlas',label:'Atlas',title:'Tesisin neresindeyiz?',yontIo:'Atlas, tesisin dış görünüşünden türbin salonuna geçişi gösterir.',model:'Bu adımda kamerayı siz veya sunum akışı hareket ettirir.'},
  {id:'plants',label:'Plants',title:'Alarm hangi parçayı kapsıyor?',yontIo:'Plants, Ünite 1 içindeki mil ve yatak grubunu işaretler.',model:'Model, pad ve komşu pad ölçümlerini aynı vaka içinde değerlendirir.'},
  {id:'readings',label:'Ölçümler',title:'Model hangi kanıtları kullanıyor?',yontIo:'yont.io karar anında erişilebilir altı kaydı kaynak kimliğiyle sunar.',model:'Yerel model vaka aracından kanıt ister. Sonuçtaki kaynak listesi kullanılan kayıtları gösterir.'},
  {id:'checks',label:'Kontroller',title:'Sıcaklık sapması nasıl sınanıyor?',yontIo:'yont.io aynı padin zaman içindeki değişimini ve eşzamanlı komşu pad farkını hesaplar.',model:'Model yük, yağ sıcaklığı, soğutma debisi ve ölçüm kalitesini birlikte inceler.'},
  {id:'decision',label:'Karar',title:'Alarm kime yönlendirildi?',yontIo:'yont.io öncelik ve kalite kurallarını uygular, inceleme kuyruğunu kaydeder.',model:'Yerel model önerisini kaynaklarla döndürür. Bakım kararını yetkili uzman verir.'},
] as const
export const twinLocations:Record<TwinLevel,{name:string;short:string;detail:string}>={
  facility:{name:'Tesis bütünü',short:'Tesis',detail:'Nehir ve santral sahası birlikte görünür. İşaret, türbin salonunun bulunduğu binayı gösterir.'},
  hall:{name:'Türbin salonu',short:'Santral binası',detail:'Çatı kesitinde köprü vinci, yapı aksları ve Ünite 1 aynı yerleşimde görünür.'},
  unit:{name:'Francis türbin-jeneratör ünitesi',short:'Ünite 1',detail:'Gövde kesitinde jeneratörün altındaki ortak mil üzerinden yatak grubuna inilir.'},
  bearing:{name:'Mil ve yatak grubu',short:'Yatak grubu',detail:'C01 işareti mil ve yatak grubunu gösterir. Tekil pad veya sensörün montaj yeri saha çizimiyle henüz doğrulanmadı.'},
}
export const phases:Record<string,string>={queued:'Kuyruğa alındı',bound:'Vaka kapsamı sabitlendi',started:'Çıkarım bilgisayarı çalıştırmayı aldı',evidence_read:'Kanıt aracı ölçümleri okudu',first_output:'İlk görünür model çıktısı alındı',routed:'Kuyruk kararı kaydedildi',cancelled:'Çalıştırma iptal edildi',failed:'Çalıştırma başarısız'}
export const signals:Record<string,string>={pad_c:'Pad sıcaklığı',peer_c:'Komşu pad sıcaklığı',oil_c:'Yağ sıcaklığı',load_mw:'Ünite yükü',cooling_lps:'Soğutma debisi'}
