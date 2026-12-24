const wells = Object.fromEntries([1, 2, 3].flatMap(n => [
  [`Kuyu ${n}`, `Well ${n}`],
  [`Kuyu ${n} debisi`, `Well ${n} flow`],
  [`Kuyu ${n} kuyu başı basıncı`, `Well ${n} wellhead pressure`],
  [`Kuyu ${n} kuyu başı sıcaklığı`, `Well ${n} wellhead temperature`],
]))
const levels = Object.fromEntries([1, 2].flatMap(n => [
  [`Kondenser ${n}`, `Condenser ${n}`],
  [`Türbin ${n} giriş basıncı`, `Turbine ${n} inlet pressure`],
  [`Türbin ${n} giriş sıcaklığı`, `Turbine ${n} inlet temperature`],
  [`Türbin ${n} pentan debisi`, `Turbine ${n} pentane flow`],
  [`Kondenser ${n} yoğuşma basıncı`, `Condenser ${n} condensing pressure`],
  [`Kondenser ${n} kondensat sıcaklığı`, `Condenser ${n} condensate temperature`],
  [`Kondenser ${n} fan hızı`, `Condenser ${n} fan speed`],
]))

export const geothermalEnglish: Record<string, string> = {
  ...wells,
  ...levels,
  'Jeotermal dijital ikiz': 'Geothermal digital twin',
  'Brüt aktif güç': 'Gross active power',
  'Net güç (sayaç)': 'Net power (meter)',
  'İç tüketim': 'Auxiliary consumption',
  'Stator sıcaklığı': 'Stator temperature',
  'Yatak sıcaklığı': 'Bearing temperature',
  'Dış hava sıcaklığı': 'Outdoor air temperature',
  'Brine besleme debisi': 'Brine supply flow',
  'Brine besleme sıcaklığı': 'Brine supply temperature',
  'Brine besleme basıncı': 'Brine supply pressure',
  'Eşanjör fark basıncı': 'Exchanger differential pressure',
  'Reenjeksiyon sıcaklığı': 'Reinjection temperature',
  'Jeneratör ve sayaç': 'Generator and meter',
  'Üretim kuyuları': 'Production wells',
  'Brine hattı ve eşanjörler': 'Brine line and exchangers',
  'Kademe I (yüksek basınç)': 'Level I (high pressure)',
  'Kademe II (alçak basınç)': 'Level II (low pressure)',
  'Genel': 'Overview',
  'Santral': 'Plant',
  'Kondenser altı': 'Under the condenser',
  'Türbin-jeneratör': 'Turbine-generator',
  'Eşanjörler': 'Exchangers',
  'Kuyu başı': 'Wellhead',
  'Şalt sahası': 'Switchyard',
  'Türbin I': 'Turbine I',
  'Türbin II': 'Turbine II',
  'Jeneratör': 'Generator',
  'Kontrol binası': 'Control building',
  'Reenjeksiyon': 'Reinjection',
  'Sahne yükleniyor…': 'Loading scene…',
  'JES dijital ikizi': 'Geothermal plant digital twin',
  ...(import.meta.env.YONT_DEMO ? { 'Gediz JES': 'Gediz geothermal plant' } : {}),
  'Santrali saha, kuyular ve santral alanıyla gez': 'Tour the plant with its field, wells and plant area',
  'İkizde incele': 'Inspect in the twin',
  'JES inceleme görünümü': 'Geothermal plant inspection view',
  'Saha ve kuyular': 'Field and wells',
  'üretim kuyusu': 'production well',
  'yüksek basınç kademesi': 'high-pressure level',
  'alçak basınç kademesi': 'low-pressure level',
  'hava soğutmalı': 'air-cooled',
  'Reenjeksiyon kuyusu': 'Reinjection well',
  'Şalt sahası ve sayaç': 'Switchyard and meter',
  'Üretim kuyusu: kuyu başı vanaları ve ölçüm. Akışkan, yalıtımlı hatla santrale iner.':
    'Production well: wellhead valves and metering. The fluid runs down to the plant in an insulated line.',
  'Isısı alınmış akışkan bu kuyudan rezervuara geri basılır.': 'The cooled fluid is pumped back into the reservoir through this well.',
  'Santral trafosu, 154 kV şalt sahası ve satış sayacı; enerji iletim hattıyla şebekeye verilir.':
    'Plant transformer, 154 kV switchyard and sales meter; the power goes to the grid on the transmission line.',
  'Jeotermal akışkan ön ısıtıcı ve buharlaştırıcılarda ısısını pentana verir, sonra reenjeksiyona gider.':
    'The geothermal fluid gives its heat to pentane in the preheaters and vaporisers, then goes to reinjection.',
  'Yüksek basınç kademesi: buharlaşan pentan türbinde genişleyip jeneratörü çevirir.':
    'High-pressure level: the vaporised pentane expands in the turbine and drives the generator.',
  'Alçak basınç kademesi: ikinci pentan çevrimi, akışkandan kalan ısıyı kullanır.':
    'Low-pressure level: a second pentane cycle uses the heat left in the fluid.',
  'İki türbin kademesinin ortak jeneratörü.': 'The generator shared by the two turbine levels.',
  'Hava soğutmalı kondenser: fanlar pentan buharını yoğuşturur ve ölçülen fan hızıyla döner.':
    'Air-cooled condenser: the fans condense the pentane vapour and turn at the measured fan speed.',
  'Kumanda ve elektrik binası: santral kumandası, koruma panoları ve iç ihtiyaç.':
    'Control and electrical building: plant control, protection panels and auxiliary supply.',
  'Bakış noktaları': 'Viewpoints',
  'Sensörler': 'Sensors',
  '{n} sn': '{n} s',
  'Sentetik tesis ölçümleri': 'Synthetic plant readings',
  'Geçmiş sentetik ölçümler': 'Historical synthetic readings',
  'Tesis ölçümleri': 'Plant readings',
  'Geçmiş tesis ölçümleri': 'Historical plant readings',
  '3B grafik kullanılamıyor. Ölçümler sağdaki listede.': '3D graphics are unavailable. The readings are in the list on the right.',
  '3B saha Copernicus DEM ve OpenStreetMap verisiyle kurulmuştur. Konum, kuyu yerleri ve yerleşim temsilîdir. Kondenser fanları ölçülen fan hızıyla döner.':
    'The 3D site is built from Copernicus DEM and OpenStreetMap data. The location, well sites and layout are representative. The condenser fans turn at the measured fan speed.',
  'Kondenserler': 'Condensers',
  'Set ve yardımcı sistemleri': 'The set and its auxiliary systems',
  // The turbine-generator (machine.ts, GeothermalParts.vue) and its parts, from machine.glb.
  'Türbin-jeneratör kesiti':
    'Turbine-generator section',
  'Tüm bileşen':
    'Whole component',
  'Türbin-jeneratörün tamamı':
    'The whole turbine-generator',
  'Set boyuna kesilmiş: kademeler, salmastralar ve stator görünür':
    'Set cut lengthwise: stages, seals and stator in view',
  'Set bütün: sahadaki gibi':
    'Set whole: as on site',
  'Etkileşimli 3B türbin-jeneratör kesiti':
    'Interactive 3D turbine-generator section',
  'Türbin-jeneratör yükleniyor…':
    'Loading the turbine-generator…',
  'Türbin-jeneratör Ormat OEC iki kademeli ünite düzeninde, Mis-1 durum tablosundan boyutlandırılmıştır; ölçüler temsilîdir. Mil hattı ünite üretirken 1500 dev/dk döner (ekranda yavaşlatılmış).':
    'The turbine-generator follows the Ormat OEC two-level unit layout, sized from the Mis-1 state table; dimensions are representative. The shaft line turns at 1500 rpm while the unit generates (slowed on screen).',
  'Kaplinler':
    'Couplings',
  'Yağlama ünitesi':
    'Lube oil unit',
  'Yüksek basınç kademesinin türbini: üç kademeli eksenel impuls türbin, rotoru tek taraftan rulmanlarla yataklanır ve jeneratöre doğrudan bağlıdır (1500 dev/dk). Buhar üstten radyal girer, egzoz eksenel çıkıp reküperatöre gider.':
    'The high-pressure level turbine: a three-stage axial impulse turbine with an overhung rotor on its own bearings, coupled directly to the generator (1500 rpm). Vapour enters radially from above; the exhaust leaves axially to the recuperator.',
  'Alçak basınç kademesinin türbini: iki kademeli eksenel impuls türbin, jeneratörün öbür ucunda. Egzozu doğrudan kendi hava soğutmalı kondenserine gider.':
    'The low-pressure level turbine: a two-stage axial impulse turbine at the other end of the generator. Its exhaust goes straight to its own air-cooled condenser.',
  'İki ucundan tahrik edilen 4 kutuplu senkron jeneratör (50 Hz, 1500 dev/dk); fırçasız uyartıcılı, üstte hava-hava soğutuculu. Yataklar gövde dışında, basınçlı yağla beslenir.':
    'A 4-pole synchronous generator driven from both ends (50 Hz, 1500 rpm) with a brushless exciter and an air-to-air cooler on top. The bearings sit outside the frame on forced oil.',
  'Her türbini jeneratöre bağlayan esnek disk paketli aralıklı kaplinler ve sarı muhafazaları; devir algılayıcıları muhafazaların üstünde.':
    'The flexible disc-pack spacer couplings joining each turbine to the generator, with their yellow guards; the speed pickups sit on the guards.',
  'Altı yatağı ve salmastraları besleyen yağ ünitesi: tank, iki AC ve bir DC pompa, çift filtre, fanlı yağ soğutucusu ve kaide boyunca besleme ve dönüş hatları.':
    'The oil unit feeding the six bearings and the seals: tank, two AC pumps and one DC pump, duplex filters, a fan oil cooler, and supply and drain headers along the pedestal.',
  'Bağlantılar':
    'Connections',
  'Buhar sandığı':
    'Vapour chest',
  'Egzoz difüzörü göbeği':
    'Exhaust diffuser hub',
  'Egzoz konisi ve çıkış flanşı':
    'Exhaust cone and outlet flange',
  'Filtre ve soğutucu':
    'Filters and cooler',
  'Giriş hattı':
    'Inlet line',
  'Giriş kesme ve ayar vanaları':
    'Inlet trip and control valves',
  'Gövde':
    'Casing',
  'Hatlar':
    'Headers',
  'Hava-hava soğutucu':
    'Air-to-air cooler',
  'Jeneratör taban şasesi':
    'Generator baseframe',
  'Jeneratör yatakları':
    'Generator bearings',
  'Kademe gövdesi':
    'Stage casing',
  'Kademeler':
    'Stages',
  'Kaide':
    'Pedestal',
  'Kaplin I':
    'Coupling I',
  'Kaplin II':
    'Coupling II',
  'Kaplin muhafazası I':
    'Coupling guard I',
  'Kaplin muhafazası II':
    'Coupling guard II',
  'Mekanik salmastra gövdesi':
    'Mechanical seal housing',
  'Nozul halkaları':
    'Nozzle rings',
  'Pompalar':
    'Pumps',
  'Rulmanlı yataklar':
    'Rolling bearings',
  'Salmastra':
    'Seal',
  'Salmastra yüzeyleri':
    'Seal faces',
  'Stator':
    'Stator',
  'Stator nüvesi ve sargısı':
    'Stator core and winding',
  'Tank':
    'Tank',
  'Türbin baypas hattı ve vanası':
    'Turbine bypass line and valve',
  'Türbin rotoru':
    'Turbine rotor',
  'Türbin taban şasesi':
    'Turbine baseframe',
  'Türbin-jeneratör kaidesi':
    'Turbine-generator pedestal',
  'Uyarma':
    'Excitation',
  'Uyartıcı rotoru ve diyot tekerleği':
    'Exciter rotor and diode wheel',
  'Uyartıcı statoru':
    'Exciter stator',
  'Uç kutusu':
    'Terminal box',
  'Yatak gövdesi':
    'Bearing housing',
  'Yataklar':
    'Bearings',
  'Yağ besleme ve dönüş hatları':
    'Oil supply and drain headers',
  'Yağ pompaları':
    'Oil pumps',
  'Yağ tankı ve şase':
    'Oil tank and skid',
  'Çift filtre ve soğutucu':
    'Duplex filters and cooler',
  '11 kV faz uçları (VARSAYIM gerilim) ve akım trafoları; kablolar alttan kaide içindeki kanaldan çıkar.':
    'The 11 kV phase terminals (ASSUMED voltage) and current transformers; the cables leave from below through the duct in the pedestal.',
  '2 kademeli eksenel impuls türbinin gövdesi; radyal bölünmüş: buhar sandığına cıvatalı flanşla bağlanır, bakımda eksen boyunca sökülür.':
    'The casing of the two-stage axial impulse turbine; radially split: bolted to the vapour chest by a flange and drawn off along the axis for maintenance.',
  '3 kademeli eksenel impuls türbinin gövdesi; radyal bölünmüş: buhar sandığına cıvatalı flanşla bağlanır, bakımda eksen boyunca sökülür.':
    'The casing of the three-stage axial impulse turbine; radially split: bolted to the vapour chest by a flange and drawn off along the axis for maintenance.',
  'Aşağıda hızlı kapanan acil kesme vanası (yaylı, hidrolik açılır), üstünde türbine giden buharı ayarlayan kelebek ayar vanası. Giriş basınç ve sıcaklık vericileri aradaki boruda.':
    'Below, the fast-closing emergency trip valve (spring-closed, opened hydraulically); above it, the butterfly control valve setting the vapour to the turbine. The inlet pressure and temperature transmitters sit on the pipe between.',
  'Besleme kolektörü kaide boyunca her yatağa bir kol verir; dönüş hattı eğimli, yağı yerçekimiyle tanka geri getirir.':
    'The supply header runs along the pedestal with a branch to each bearing; the sloped drain header brings the oil back to the tank by gravity.',
  'Betonarme kaide; şaseler ankraj cıvatalarıyla ve dolgu harcıyla bağlanır. Kablolar ve yağ dönüşü içindeki kanallardan geçer.':
    'A reinforced concrete pedestal; the baseframes are held by anchor bolts and grout. Cables and the oil drain run through ducts inside it.',
  'Biri milde dönen, biri gövdede duran iki karbon/silisyum karbür halka; aradaki ince yağ filmi sızdırmazlığı sağlar.':
    'Two carbon / silicon carbide rings, one turning on the shaft and one fixed in the housing; the thin oil film between them seals.',
  'Buhar girişin radyal ağzından bu halka hazneye dolar ve ilk nozul halkasına dağılır. Tasarım girişi 1141 kPa / 131.8 °C (durum tablosu).':
    'Vapour fills this annular chamber from the radial inlet and spreads to the first nozzle ring. Design inlet 1141 kPa / 131.8 °C (state table).',
  'Buhar girişin radyal ağzından bu halka hazneye dolar ve ilk nozul halkasına dağılır. Tasarım girişi 626 kPa / 101.9 °C (durum tablosu).':
    'Vapour fills this annular chamber from the radial inlet and spreads to the first nozzle ring. Design inlet 626 kPa / 101.9 °C (state table).',
  'Devreye alma ve türbin açmasında buharı türbinin yanından doğrudan egzoz kanalına verir; kademe basıncı korunur.':
    'At start-up and on a turbine trip it passes the vapour round the turbine straight into the exhaust duct; the level pressure is held.',
  'Dönen kaplini örten sarı sac muhafaza; içinde devir algılayıcısı.':
    'The yellow sheet guard over the turning coupling, with the speed pickup inside.',
  'Dört çıkık kutuplu rotor (1500 dev/dk, 50 Hz); kutup sargıları fırçasız uyartıcıdan döner diyotlarla beslenir.':
    'A four salient-pole rotor (1500 rpm, 50 Hz); the pole windings are fed from the brushless exciter through rotating diodes.',
  'Esnek disk paketli aralıklı kaplin; mil kaçıklıklarını ve ısıl uzamayı alır, türbin torkunu jeneratöre iletir.':
    'A flexible disc-pack spacer coupling; it takes up shaft misalignment and thermal growth and carries the turbine torque to the generator.',
  'Fırçasız uyartıcının sabit kutupları; AVR\'den gelen küçük akımla uyarılır (VARSAYIM: II tarafında, gövde içinde).':
    'The fixed poles of the brushless exciter, excited by a small current from the AVR (ASSUMED: on the II side, inside the frame).',
  'Gövde dışında iki ayaklı kaymalı yatak; basınçlı yağla beslenir. Renk yatak sıcaklığını gösterir.':
    'Two pedestal sleeve bearings outside the frame, on forced oil. The colour shows the bearing temperature.',
  'Gövdenin üstündeki borulu soğutucu: iç devre havası boruların dışından, dış hava içinden geçer; iki fan dış havayı çeker. Kapalı devre (IC611 sınıfı, VARSAYIM).':
    'The tube cooler on top of the frame: the inner circuit air passes outside the tubes, the outside air through them; two fans draw the outside air. Closed circuit (IC611 class, ASSUMED).',
  'Her kademenin önündeki sabit nozul halkası buharı hızlandırıp çark kanatlarına yöneltir (impuls kademe).':
    'The fixed nozzle ring before each stage speeds the vapour up and turns it onto the wheel blades (impulse stage).',
  'Kaideye ankrajlı çelik şase; gövdeyi ve yatak ayaklarını taşır, hizalama pullarıyla ayarlanır.':
    'A steel baseframe anchored to the pedestal; it carries the frame and the bearing pedestals and is set with alignment shims.',
  'Kaplin tarafında silindirik makaralı, çark tarafında küresel makaralı rulman; organik akışkanlı türbinlerde rulman tercih edilir (Ormat patenti US 10718236).':
    'A cylindrical roller bearing on the coupling side and a spherical roller bearing on the wheel side; organic fluid turbines favour rolling bearings (Ormat patent US 10718236).',
  'Kaynaklı çelik gövde; statoru taşır, iç havayı üstteki soğutucuya yönlendirir. Renk stator sargı sıcaklığını gösterir.':
    'A welded steel frame; it carries the stator and guides the inner air to the cooler on top. The colour shows the stator winding temperature.',
  'Mil, gövdeden çıktığı yerde mekanik salmastrayla sızdırmaz tutulur; n-pentan dışarı kaçmaz, yağ içeri girmez. Yıkama ve kaçak boruları üstte.':
    'Where the shaft leaves the casing a mechanical seal keeps it tight: no n-pentane escapes, no oil gets in. The flush and leak-off pipes are on top.',
  'Silisli sac paketi ve iki katlı bakır sargı; sargı başları paketin iki ucunda. Sıcaklık sensörleri oluklardadır.':
    'The silicon steel lamination stack and the two-layer copper winding; the end windings are at both ends of the stack. The temperature sensors sit in the slots.',
  'Son kademeden çıkan buhar eksenel olarak bu koniden çıkış kanalına geçer (DN1000); kanal kondensere gider.':
    'Vapour from the last stage passes axially through this cone into the outlet duct (DN1000); the duct goes to the condenser.',
  'Son kademeden çıkan buhar eksenel olarak bu koniden çıkış kanalına geçer (DN1200); kanal reküperatöre gider.':
    'Vapour from the last stage passes axially through this cone into the outlet duct (DN1200); the duct goes to the recuperator.',
  'Son çarkın arkasındaki konik göbek; buharı yavaşlatıp basıncı geri kazanır.':
    'The conical hub behind the last wheel; it slows the vapour and recovers pressure.',
  'Tek taraftan yataklanmış mil ve 2 çark (2.83 MW tasarım işi); jeneratörle aynı devirde (1500 dev/dk) döner.':
    'An overhung shaft with 2 wheels (2.83 MW design work); it turns at the generator speed (1500 rpm).',
  'Tek taraftan yataklanmış mil ve 3 çark (6.16 MW tasarım işi); jeneratörle aynı devirde (1500 dev/dk) döner.':
    'An overhung shaft with 3 wheels (6.16 MW design work); it turns at the generator speed (1500 rpm).',
  'Uyartıcının döner sargısı ve yanındaki döner diyot tekerleği; fırçaya gerek bırakmaz.':
    'The exciter\'s rotating winding and the rotating diode wheel beside it; no brushes needed.',
  'Yatak gövdesini, gövde ayaklarını ve egzoz desteğini taşıyan, kaideye ankrajlı çelik şase.':
    'The steel baseframe anchored to the pedestal, carrying the bearing housing, the casing feet and the exhaust support.',
  'Yağlama yağının deposu (~3 m³, VARSAYIM); seviye göstergesi ve ısıtıcısı var. Yağ yataklardan buraya geri akar.':
    'The lube oil reservoir (~3 m³, ASSUMED) with a level gauge and a heater. The oil flows back here from the bearings.',
  'Çalışırken değiştirilebilen çift filtre ve yağı sahadaki havayla soğutan fanlı yağ soğutucusu; ardından basınç ayar vanası ve akümülatör.':
    'Duplex filters that can be changed over in service and a fan oil cooler using the site air; then the pressure control valve and the accumulator.',
  'İki AC ana pompa (biri yedek) ve acil durum için DC pompa; durmada yatakları korur.':
    'Two AC main pumps (one standby) and a DC emergency pump that protects the bearings on a stop.',
  'İki rulmanlı yatağı taşıyan döküm gövde (rotor tek taraftan yataklanır, çarklar dışarıda kalır); basınçlı yağla beslenir.':
    'The cast housing carrying the two rolling bearings (the rotor is overhung, the wheels stay outside); fed with forced oil.',
  // The process equipment (equipment.ts, GeothermalParts.vue) and their parts, from the equipment GLBs.
  'Bileşenler ve süreç ekipmanı Mis-1 durum tablosundan boyutlandırılmış temsilî modellerdir.':
    'The components and the process equipment are representative models sized from the Mis-1 state table.',
  'Hava soğutmalı kondenser II':
    'Air-cooled condenser II',
  'Kondenser II':
    'Condenser II',
  'Fan güvertesi':
    'Fan deck',
  'Demetlerin altı':
    'Under the bundles',
  'Çıkış başlıkları':
    'Outlet headers',
  'Döşeme':
    'Slab',
  'Kanatlı boru demetleri':
    'Finned tube bundles',
  'Bölme başına 3 demet x 2 sıra; 1 in boru, 57 mm alüminyum kanat, 3 sıra. Borular ortadaki giriş başlığından kenardaki çıkış başlığına 6° eğimle iner; pentan içeride yoğuşur.':
    'Per bay 3 bundles x 2 rows; 1 in tube, 57 mm aluminium fin, 3 rows. Tubes slope down 6° from the central inlet header to the edge outlet header; the pentane condenses inside.',
  'Boru demetleri':
    'Tube bundles',
  'Kondensat toplama':
    'Condensate collection',
  'Çıkış başlıklarından gelen sıvı pentan kenar kolektörlerinde toplanır ve drenaj bölmesinden kondensat tankına iner.':
    'Liquid pentane from the outlet headers collects in the edge collectors and runs down through the drain bay to the condensate tank.',
  'Kondensat':
    'Condensate',
  'Fan güvertesi ve halkaları':
    'Fan deck and rings',
  'Bölme başına 3 x 2 fan, Ø4.9 m; halka ve emiş ağzı havayı fana yönlendirir.':
    '3 x 2 fans per bay, Ø4.9 m; the ring and inlet bell guide air to the fan.',
  'Fanlar':
    'Fans',
  'Fan tahrikleri':
    'Fan drives',
  'Göbeğin altında köprü kirişine asılı motor ve kayış tahriki, değişken hızlı sürücüyle (VARSAYIM); yatak gövdesi fan milini taşır.':
    'Motor and belt drive hung from a bridge beam under the hub, with a variable-speed drive (ASSUMED); the bearing housing carries the fan shaft.',
  'Başlıklar':
    'Headers',
  'Ortada buhar giriş, kenarda yoğuşma çıkış kutu başlıkları; dış yüzlerindeki tapalar her borunun temizlik ağzıdır.':
    'Box headers: steam inlet in the centre, condensate outlet at the edge; the plugs on their outer faces are the cleaning access of each tube.',
  'Yürüme yolları':
    'Walkways',
  'Fan güvertesinde ortada ve kenarlarda yürüme yolları, korkuluklar ve bankanın ucunda kafesli merdiven.':
    'Walkways in the centre and at the edges of the fan deck, handrails and a caged ladder at the end of the bank.',
  'Plenum':
    'Plenum',
  'Demetlerle fan güvertesi arasındaki saç muhafaza: fanlar havayı demetlerden yukarı çeker (emişli çekiş).':
    'Sheet-metal enclosure between the bundles and the fan deck: the fans draw air up through the bundles (induced draught).',
  'Taşıyıcı çelik yapı':
    'Supporting steel structure',
  'Galvanizli çelik kolonlar ve çaprazlar; 6 bölme x 2 sırt sırta sıra, bölme 7.9 m. Boru demetleri ortadan kenarlara eğimli kirişlere oturur.':
    'Galvanised steel columns and bracing; 6 bays x 2 back-to-back rows, bay 7.9 m. The tube bundles sit on beams sloping from the centre to the edges.',
  'Yapı':
    'Structure',
  'Borular':
    'Tubes',
  'Her sırada 41 boru; görünen her boru birkaçını temsil eder.':
    '41 tubes in each row; each tube shown represents several.',
  'Buhar kolektörleri':
    'Steam manifolds',
  'Türbin egzoz kanalı bankanın başında ikiye ayrılır; her sıranın giriş başlıkları altındaki kolektörden demet başına bir branşmanla beslenir. Alüminyum kaplı yalıtım.':
    'The turbine exhaust duct splits in two at the head of the bank; each row is fed from the manifold under its inlet headers by one branch per bundle. Aluminium-clad insulation.',
  'Fan 1':
    'Fan 1',
  'Altı kanatlı eksenel fan; hızı yoğuşma basıncını tutan sürücüden gelir.':
    'Six-blade axial fan; its speed comes from the drive that holds the condensing pressure.',
  'Fan 2':
    'Fan 2',
  'Fan 3':
    'Fan 3',
  'Fan 4':
    'Fan 4',
  'Fan 5':
    'Fan 5',
  'Fan 6':
    'Fan 6',
  'Fan 7':
    'Fan 7',
  'Fan 8':
    'Fan 8',
  'Fan 9':
    'Fan 9',
  'Fan 10':
    'Fan 10',
  'Fan 11':
    'Fan 11',
  'Fan 12':
    'Fan 12',
  'Fan 13':
    'Fan 13',
  'Fan 14':
    'Fan 14',
  'Fan 15':
    'Fan 15',
  'Fan 16':
    'Fan 16',
  'Fan 17':
    'Fan 17',
  'Fan 18':
    'Fan 18',
  'Fan 19':
    'Fan 19',
  'Fan 20':
    'Fan 20',
  'Fan 21':
    'Fan 21',
  'Fan 22':
    'Fan 22',
  'Fan 23':
    'Fan 23',
  'Fan 24':
    'Fan 24',
  'Fan 25':
    'Fan 25',
  'Fan 26':
    'Fan 26',
  'Fan 27':
    'Fan 27',
  'Fan 28':
    'Fan 28',
  'Fan 29':
    'Fan 29',
  'Fan 30':
    'Fan 30',
  'Fan 31':
    'Fan 31',
  'Fan 32':
    'Fan 32',
  'Fan 33':
    'Fan 33',
  'Fan 34':
    'Fan 34',
  'Fan 35':
    'Fan 35',
  'Fan 36':
    'Fan 36',
  'Buharlaştırıcı I':
    'Vaporizer I',
  'Ön ısıtıcı IA':
    'Preheater IA',
  'Ön ısıtıcı IB':
    'Preheater IB',
  'Buharlaştırıcı II':
    'Vaporizer II',
  'Ön ısıtıcı II':
    'Preheater II',
  'Kanal ve kapak':
    'Channel and cover',
  'Üst platform':
    'Upper platform',
  '3002 düz paslanmaz boru, tek geçiş, 14 m; ısı yüzeyi ~2515 m². Brine boruların içinden geçer: 154,9 -> 125,3 °C, 681 kPa, 209,7 kg/s (+ ayırıcı buharı 3,6 kg/s). Görünen her boru 12 boruyu temsil eder.':
    '3002 plain stainless tubes, single pass, 14 m; heat surface ~2515 m². Brine flows inside the tubes: 154.9 -> 125.3 °C, 681 kPa, 209.7 kg/s (+ separator steam 3.6 kg/s). Each tube shown represents 12 tubes.',
  'Giriş kanalı':
    'Inlet channel',
  'Brine giriş kanalı (TEMA A tipi): flanşlı gövde ve üstte brine nozulu. Kapak sökülünce boru ağızları temizlik için açığa çıkar.':
    'Brine inlet channel (TEMA A type): flanged shell with a brine nozzle on top. With the cover removed the tube ends are open for cleaning.',
  'Kanallar':
    'Channels',
  'Çıkış kanalı':
    'Outlet channel',
  'Brine çıkış kanalı (TEMA A tipi): flanşlı gövde ve üstte brine nozulu. Kapak sökülünce boru ağızları temizlik için açığa çıkar.':
    'Brine outlet channel (TEMA A type): flanged shell with a brine nozzle on top. With the cover removed the tube ends are open for cleaning.',
  'Kanal kapağı (giriş)':
    'Channel cover (inlet)',
  'Cıvatalı düz kapak; mafsallı askı kolu (davit) kapağı sökümde taşır.':
    'Bolted flat cover; a hinged davit arm carries the cover when it is removed.',
  'Kanal kapağı (çıkış)':
    'Channel cover (outlet)',
  'Dağıtıcı ve damla tutucu':
    'Distributor and demister',
  'Pentan girişi demetin altındaki delikli dağıtıcı boruya beslenir; buhar, nozulun altındaki tel örgü damla tutucudan sıvı damlacıklarını bırakarak çıkar.':
    'The pentane inlet feeds a perforated distributor pipe under the bundle; vapour leaves through the wire-mesh demister under the nozzle, dropping its liquid droplets.',
  'İç donanım':
    'Internals',
  'Seviye köprüsü':
    'Level bridge',
  'Gövdedeki pentan seviyesini ölçen köprü: manyetik seviye göstergesi (turuncu bayrak) ve üstte kılavuzlu dalga radar transmitteri.':
    'Bridge measuring the pentane level in the shell: magnetic level gauge (orange flag) and a guided-wave radar transmitter on top.',
  'Pentan nozulları':
    'Pentane nozzles',
  'Pentan giriş ve çıkış nozulları, üstte buhar çıkışı (DN500); basınç transmitterleri, alttan drenaj.':
    'Pentane inlet and outlet nozzles, vapour outlet on top (DN500); pressure transmitters, drain at the bottom.',
  'Nozullar':
    'Nozzles',
  'Emniyet ventillerine ve buhar nozuluna erişim platformu; korkuluklu, kafesli sabit merdiven.':
    'Access platform to the relief valves and the vapour nozzle; fixed caged ladder with handrails.',
  'Emniyet ventilleri':
    'Relief valves',
  'İki yay yüklü pentan emniyet ventili; çıkışları yukarı, güvenli yüksekliğe boşaltır (VARSAYIM).':
    'Two spring-loaded pentane relief valves; their outlets discharge upward to a safe height (ASSUMED).',
  'Emniyet':
    'Relief',
  'Mesnetler':
    'Supports',
  'İki çelik semer: -x ucundaki sabit (ankrajlı), öbürü teflon altlıkla kayar; beton kaideler üstünde.':
    'Two steel saddles: the one at the -x end is fixed (anchored), the other slides on a Teflon pad; on concrete plinths.',
  'Karbon çelik gövde, Ø2.42 m, taş yünü ve alüminyum kaplama altında; pentan bu tarafta kaynar. Pentan: 101,1 -> 131,8 °C, 1141 kPa, 98,7 kg/s. Sabit ayna plakaları ısıl uzamayı gövdedeki körük genleşme parçasına bırakır.':
    'Carbon steel shell, Ø2.42 m, under rock wool and aluminium cladding; the pentane boils on this side. Pentane: 101.1 -> 131.8 °C, 1141 kPa, 98.7 kg/s. The fixed tubesheets leave thermal expansion to the bellows expansion joint in the shell.',
  'Ayna plakaları':
    'Tubesheets',
  'Boruların mandrinlendiği iki sabit ayna plakası; dış kenarları gövde ile kanal flanşları arasında görünür. 3002 boru, Ø19,05 mm paslanmaz çelik.':
    'Two fixed tubesheets with the tubes rolled in; their outer edges are visible between the shell and channel flanges. 3002 tubes, Ø19.05 mm stainless steel.',
  '1571 düz paslanmaz boru, tek geçiş, 9 m; ısı yüzeyi ~846 m². Brine boruların içinden geçer: 103,5 -> 94,7 °C, 590 kPa, 139,8 kg/s. Görünen her boru 6 boruyu temsil eder.':
    '1571 plain stainless tubes, single pass, 9 m; heat surface ~846 m². Brine flows inside the tubes: 103.5 -> 94.7 °C, 590 kPa, 139.8 kg/s. Each tube shown represents 6 tubes.',
  'Ön ısıtıcı I':
    'Preheater I',
  'Çarpma plakası':
    'Impingement plate',
  'Pentan girişinin altındaki çarpma plakası, giren sıvının boruları aşındırmasını önler.':
    'The impingement plate under the pentane inlet stops the incoming liquid from eroding the tubes.',
  'Pentan giriş ve çıkış nozulları; basınç transmitterleri, alttan drenaj.':
    'Pentane inlet and outlet nozzles; pressure transmitters, drain at the bottom.',
  'Sıvı dolu gövdenin ısıl genleşme emniyet ventili.':
    'Thermal expansion relief valve of the liquid-filled shell.',
  'Karbon çelik gövde, Ø1.18 m, taş yünü ve alüminyum kaplama altında; pentan bu tarafta ısınır. Pentan: 85,0 -> 101,1 °C, 1305 kPa, 98,7 kg/s. Sabit ayna plakaları ısıl uzamayı gövdedeki körük genleşme parçasına bırakır.':
    'Carbon steel shell, Ø1.18 m, under rock wool and aluminium cladding; the pentane is heated on this side. Pentane: 85.0 -> 101.1 °C, 1305 kPa, 98.7 kg/s. The fixed tubesheets leave thermal expansion to the bellows expansion joint in the shell.',
  'Boruların mandrinlendiği iki sabit ayna plakası; dış kenarları gövde ile kanal flanşları arasında görünür. 1571 boru, Ø19,05 mm paslanmaz çelik.':
    'Two fixed tubesheets with the tubes rolled in; their outer edges are visible between the shell and channel flanges. 1571 tubes, Ø19.05 mm stainless steel.',
  '1571 düz paslanmaz boru, tek geçiş, 9 m; ısı yüzeyi ~846 m². Brine boruların içinden geçer: 94,7 -> 85,9 °C, 540 kPa, 139,8 kg/s. Görünen her boru 6 boruyu temsil eder.':
    '1571 plain stainless tubes, single pass, 9 m; heat surface ~846 m². Brine flows inside the tubes: 94.7 -> 85.9 °C, 540 kPa, 139.8 kg/s. Each tube shown represents 6 tubes.',
  'Karbon çelik gövde, Ø1.18 m, taş yünü ve alüminyum kaplama altında; pentan bu tarafta ısınır. Pentan: 68,8 -> 85,0 °C, 1305 kPa, 98,7 kg/s. Sabit ayna plakaları ısıl uzamayı gövdedeki körük genleşme parçasına bırakır.':
    'Carbon steel shell, Ø1.18 m, under rock wool and aluminium cladding; the pentane is heated on this side. Pentane: 68.8 -> 85.0 °C, 1305 kPa, 98.7 kg/s. The fixed tubesheets leave thermal expansion to the bellows expansion joint in the shell.',
  'IA-IB bağlantı hatları':
    'IA-IB connecting lines',
  'Brine IA çıkış kanalından IB giriş kanalına üstten geçer; pentan ters yönde, IB\'den IA\'ya yandan akar (seri, karşı akış).':
    'Brine passes over the top from the IA outlet channel to the IB inlet channel; the pentane flows the opposite way, from IB to IA at the side (series, counterflow).',
  '2707 düz paslanmaz boru, tek geçiş, 12 m; ısı yüzeyi ~1944 m². Brine boruların içinden geçer: 125,3 -> 103,5 °C, 670 kPa, 209,7 kg/s; gaz ve buhar çıkışı tahliye bacasına. Görünen her boru 11 boruyu temsil eder.':
    '2707 plain stainless tubes, single pass, 12 m; heat surface ~1944 m². Brine flows inside the tubes: 125.3 -> 103.5 °C, 670 kPa, 209.7 kg/s; gas and vapour outlet to the vent stack. Each tube shown represents 11 tubes.',
  'Karbon çelik gövde, Ø2.22 m, taş yünü ve alüminyum kaplama altında; pentan bu tarafta kaynar. Pentan: 86,9 -> 101,9 °C, 626 kPa, 62,6 kg/s. Sabit ayna plakaları ısıl uzamayı gövdedeki körük genleşme parçasına bırakır.':
    'Carbon steel shell, Ø2.22 m, under rock wool and aluminium cladding; the pentane boils on this side. Pentane: 86.9 -> 101.9 °C, 626 kPa, 62.6 kg/s. The fixed tubesheets leave thermal expansion to the bellows expansion joint in the shell.',
  'Boruların mandrinlendiği iki sabit ayna plakası; dış kenarları gövde ile kanal flanşları arasında görünür. 2707 boru, Ø19,05 mm paslanmaz çelik.':
    'Two fixed tubesheets with the tubes rolled in; their outer edges are visible between the shell and channel flanges. 2707 tubes, Ø19.05 mm stainless steel.',
  '1077 düz paslanmaz boru, tek geçiş, 7 m; ısı yüzeyi ~451 m². Brine boruların içinden geçer: 99,1 -> 78,8 °C, 610 kPa, 69,9 kg/s. Görünen her boru 4 boruyu temsil eder.':
    '1077 plain stainless tubes, single pass, 7 m; heat surface ~451 m². Brine flows inside the tubes: 99.1 -> 78.8 °C, 610 kPa, 69.9 kg/s. Each tube shown represents 4 tubes.',
  'Karbon çelik gövde, Ø1.00 m, taş yünü ve alüminyum kaplama altında; pentan bu tarafta ısınır. Pentan: 52,2 -> 86,9 °C, 745 kPa, 62,6 kg/s. Sabit ayna plakaları ısıl uzamayı gövdedeki körük genleşme parçasına bırakır.':
    'Carbon steel shell, Ø1.00 m, under rock wool and aluminium cladding; the pentane is heated on this side. Pentane: 52.2 -> 86.9 °C, 745 kPa, 62.6 kg/s. The fixed tubesheets leave thermal expansion to the bellows expansion joint in the shell.',
  'Boruların mandrinlendiği iki sabit ayna plakası; dış kenarları gövde ile kanal flanşları arasında görünür. 1077 boru, Ø19,05 mm paslanmaz çelik.':
    'Two fixed tubesheets with the tubes rolled in; their outer edges are visible between the shell and channel flanges. 1077 tubes, Ø19.05 mm stainless steel.',
  'Besleme pompaları':
    'Feed pumps',
  'Can kesiti':
    'Can section',
  'Motor':
    'Motor',
  'Zemin kesiti':
    'Ground cut',
  '7 kademe':
    '7 stages',
  '7 kademeli difüzörlü gövde, 1480 dev/dk; kademe başına ~29 m basma yüksekliği. Kesitte yarısı açık.':
    '7-stage diffuser casing, 1480 rpm; ~29 m head per stage. Half open in the section.',
  'Kademe I':
    'Level I',
  'Besleme pompası 1a':
    'Feed pump 1a',
  'Emme tankı (can)':
    'Suction tank (can)',
  'Ø762 mm, flanştan 6.5 m aşağı. Kondensat yandaki nozuldan girer, can boyunca dibe iner ve emme ağzından ilk kademeye girer: ilk kademe zeminin metrelerce altında olduğu için doymuş pentan buharlaşmadan pompaya ulaşır (NPSH).':
    'Ø762 mm, 6.5 m below the flange. Condensate enters through the side nozzle, runs down the can to the bottom and enters the first stage through the suction bell: because the first stage is metres below ground, saturated pentane reaches the pump without flashing (NPSH).',
  'Pompa':
    'Pump',
  'Kolon borusu ve mil':
    'Column pipe and shaft',
  'Kademelerden çıkan sıvıyı başlığa taşıyan flanşlı kolon; içindeki ara mil, pompalanan pentanla yağlanan grafit yataklarda döner.':
    'Flanged column carrying the liquid from the stages to the head; the line shaft inside runs in graphite bearings lubricated by the pumped pentane.',
  'Ara parçalı kaplin':
    'Spacer coupling',
  'Motor ve pompa milini bağlayan ara parçalı kaplin: salmastra, motor sökülmeden değişir.':
    'Spacer coupling joining the motor and pump shafts: the seal can be replaced without removing the motor.',
  'Tahrik':
    'Drive',
  'Temel ve taban plakası':
    'Foundation and base plate',
  'Beton kaide ve ankrajlı taban plakası; emme tankı (can) kaidenin içinden zemine iner.':
    'Concrete plinth and anchored base plate; the suction tank (can) descends through the plinth into the ground.',
  'Temel':
    'Foundation',
  'Kaplin muhafazası':
    'Coupling guard',
  'Sehpa pencerelerinde delikli sac muhafaza.':
    'Perforated sheet guard in the pedestal windows.',
  'Basma başlığı':
    'Discharge head',
  'Kolonu taşıyan ve basmayı yana çeviren döküm başlık; can flanşına cıvatalı.':
    'Cast head carrying the column and turning the discharge sideways; bolted to the can flange.',
  'Çarklar':
    'Impellers',
  'Kapalı çarklar, Ø420 mm.':
    'Closed impellers, Ø420 mm.',
  'Havalık ve ölçüm':
    'Vent and instrumentation',
  'Can tepesinden tankın buhar boşluğuna havalık (ilk dolumda can gazdan arındırılır); motor yataklarında titreşim sensörleri.':
    'Vent from the can top to the tank\'s vapour space (the can is purged of gas at first fill); vibration sensors on the motor bearings.',
  'Enstrüman':
    'Instrumentation',
  'Motor 500 kW':
    'Motor 500 kW',
  'Dikey flanşlı asenkron motor, 500 kW, 1480 dev/dk (6,3 kV, VARSAYIM). Durum tablosundaki mil gücü 450 kW.':
    'Vertical flanged induction motor, 500 kW, 1480 rpm (6.3 kV, ASSUMED). Shaft power in the status table is 450 kW.',
  'Emme ve basma nozulları':
    'Suction and discharge nozzles',
  'Emme DN300 canın yanında, basma DN240 gövde başlığında; ikisinde de manometre.':
    'Suction DN300 beside the can, discharge DN240 on the casing head; pressure gauge on both.',
  'Çift mekanik salmastra ve bariyer kabı':
    'Double mechanical seal and barrier pot',
  'Pentan tarafında çift mekanik salmastra; aradaki bariyer yağı basınçsız bir kaptan beslenir (API 682 plan 52). Kabın seviye ve basınç anahtarları sızıntıyı haber verir.':
    'Double mechanical seal on the pentane side; the barrier oil between them is fed from an unpressurised pot (API 682 plan 52). The pot\'s level and pressure switches report a leak.',
  'Motor sehpası':
    'Motor stool',
  'Başlıkla motor arasındaki pencereli sehpa; salmastra ve kaplin bu pencerelerden sökülür.':
    'Windowed stool between the head and the motor; the seal and coupling are removed through these windows.',
  '4 kademe':
    '4 stages',
  '4 kademeli difüzörlü gövde, 1480 dev/dk; kademe başına ~25 m basma yüksekliği. Kesitte yarısı açık.':
    '4-stage diffuser casing, 1480 rpm; ~25 m head per stage. Half open in the section.',
  'Kademe II':
    'Level II',
  'Besleme pompası 2a':
    'Feed pump 2a',
  'Ø610 mm, flanştan 5.2 m aşağı. Kondensat yandaki nozuldan girer, can boyunca dibe iner ve emme ağzından ilk kademeye girer: ilk kademe zeminin metrelerce altında olduğu için doymuş pentan buharlaşmadan pompaya ulaşır (NPSH).':
    'Ø610 mm, 5.2 m below the flange. Condensate enters through the side nozzle, runs down the can to the bottom and enters the first stage through the suction bell: because the first stage is metres below ground, saturated pentane reaches the pump without flashing (NPSH).',
  'Kapalı çarklar, Ø360 mm.':
    'Closed impellers, Ø360 mm.',
  'Motor 160 kW':
    'Motor 160 kW',
  'Dikey flanşlı asenkron motor, 160 kW, 1480 dev/dk (400 V, VARSAYIM). Durum tablosundaki mil gücü 140 kW.':
    'Vertical flanged induction motor, 160 kW, 1480 rpm (400 V, ASSUMED). Shaft power in the status table is 140 kW.',
  'Gaz tahliyesi':
    'Gas vent',
  'Tahliye':
    'Vent',
  'İçi':
    'Interior',
  'Boru ucu':
    'Pipe end',
  'Zemin':
    'Ground',
  'Basınç, sıcaklık, seviye camı':
    'Pressure, temperature, level glass',
  'Basınç transmitteri kontrol vanasını sürer (gövde basıncını sabit tutar); sıcaklık; kaptaki suyu gösteren seviye camı.':
    'The pressure transmitter drives the control valve (keeps shell pressure constant); temperature; level glass showing the water in the vessel.',
  'Tahliye kabı':
    'Vent vessel',
  'Buharlaştırıcı II\'nin tahliye nozuluna bağlı dikey kap, Ø0.7 m. Yoğuşmayan gazlar (%96\'dan fazlası CO₂; Mis-1\'de 12-22 t/h) ve az bir buhar buradan çıkar; yoğuşan su gövdeye geri akar.':
    'Vertical vessel, Ø0.7 m, connected to Vaporizer II\'s vent nozzle. Non-condensable gases (more than 96% CO₂; 12-22 t/h at Mis-1) and a little steam leave here; condensed water flows back to the shell.',
  'Kap kesiti ve demister':
    'Vessel section and demister',
  'Kesitte: kabın uzak yarısı; üstte gazın taşıdığı damlaları tutan tel örgü demister, altta suyun gövdeye döndüğü boyun.':
    'Section: the far half of the vessel; a wire-mesh demister on top holds back droplets carried by the gas, the neck at the bottom is where water returns to the shell.',
  'Tahliye borusu':
    'Vent pipe',
  'DN300 dikey boru, açık ucu zeminden ~10 m kotta; CO₂ havadan ağır olduğu için gaz yükseğe ve hızla (~49 m/s) atılır. Alt ucunda drenaj; kaba iki kelepçeyle tutturulmuş.':
    'DN300 vertical pipe, open end ~10 m above ground; because CO₂ is heavier than air the gas is discharged high and fast (~49 m/s). Drain at the lower end; attached to the vessel with two clamps.',
  'Kontrol vanası, vanalar ve baypas':
    'Control valve, valves and bypass',
  'DN150 çıkışta sürgülü vana ve basınç kontrol vanası; bakımda elle kullanılan baypas vanası.':
    'Gate valve and pressure control valve on the DN150 outlet; hand-operated bypass valve for maintenance.',
  'n-Pentan deposu':
    'n-Pentane storage',
  'Depo':
    'Storage',
  'Üst vanalar':
    'Top valves',
  'Dolum noktası':
    'Filling point',
  'Yangın':
    'Fire',
  'Su baskın (deluge) sistemi':
    'Deluge system',
  'Alev dedektörü yangın görünce baskın vanası açılır; tankın üst yarısındaki iki püskürtme borusu gövdeyi suyla örter, ısınıp basınçlanmasını önler.':
    'When the flame detector sees a fire the deluge valve opens; two spray pipes on the upper half of the tank cover the shell with water, preventing it from heating up and pressurising.',
  'n-Pentan tankı':
    'n-Pentane tank',
  'Gaz ve alev dedektörleri, yangın monitörü':
    'Gas and flame detectors, fire monitor',
  'Pentan havadan ağır: gaz dedektörleri yere yakın; direkteki alev dedektörü baskın vanasını tetikler; elle kullanılan yangın suyu monitörü.':
    'Pentane is heavier than air: gas detectors near the ground; the flame detector on the mast triggers the deluge valve; hand-operated fire-water monitor.',
  'Sıvı n-pentan ve daldırma borusu':
    'Liquid n-pentane and dip pipe',
  'Kesitte: sıvı pentan (%40 dolu, ~16 m³ ~ 10 t) ve üstünde doymuş buharı; takviye çıkışının daldırma borusu tabana iner, dolum alttan girer.':
    'Section: liquid pentane (40% full, ~16 m³ ~ 10 t) with its saturated vapour above; the dip pipe of the make-up outlet reaches the bottom, the fill enters from below.',
  'Nozullar, emniyet ventilleri ve göstergeler':
    'Nozzles, relief valves and gauges',
  'Üstte: takviye çıkışı (daldırma borusu), adam deliği, iki emniyet ventili (önlerinde patlama diski, arada manometre) ve ortak tahliye borusu, basınç ve sıcaklık; altta: dolum (4") ve drenaj; yanda manyetik seviye göstergesi.':
    'Top: make-up outlet (dip pipe), manway, two relief valves (rupture disc in front of each, pressure gauge between) and common vent pipe, pressure and temperature; bottom: fill (4") and drain; side: magnetic level gauge.',
  'Eyerler':
    'Saddles',
  'Çelik eyerler; biri sabit, biri genleşme için kayar (oval delikli).':
    'Steel saddles; one fixed, one sliding for expansion (slotted holes).',
  'Basınçlı tank gövdesi':
    'Pressure vessel shell',
  'Yatay basınçlı tank (bullet), Ø2.8 m, 7.8 m boy, ~45 m³; karbon çelik, 8,3 barg / 120 °C tasarım; güneşi yansıtsın diye beyaz boyalı. Çevrimin bakımda boşaltılan pentanı da buraya alınır.':
    'Horizontal pressure vessel (bullet), Ø2.8 m, 7.8 m long, ~45 m³; carbon steel, 8.3 barg / 120 °C design; painted white to reflect the sun. Pentane drained from the cycle for maintenance is also taken in here.',
  'Kesitte: gövdenin ve başlıkların uzak yarısı.':
    'Section: the far half of the shell and heads.',
  'Döşeme, kenar setleri ve kaideler':
    'Slab, bund walls and plinths',
  'Beton döşeme ve 25 cm kenar seti (dökülmede pentan dışarı yayılmaz); iki eyer kaidesi; topraklama.':
    'Concrete slab and 25 cm bund wall (spilled pentane does not spread outside); two saddle plinths; earthing.',
  'Üst yürüme yolu ve merdiven':
    'Upper walkway and ladder',
  'Vanalara erişim için tank üstünde ızgara yol; kafesli merdiven.':
    'Grating walkway on top of the tank for access to the valves; caged ladder.',
  'Tanker boşaltma noktası':
    'Tanker unloading point',
  'Tanker hortumu 4" kuru kaplinle bağlanır; küresel vana ve çek valf; tanker önce topraklama makarasıyla topraklanır; acil durdurma butonu. Yılda yaklaşık bir dolum.':
    'The tanker hose connects with a 4" dry coupling; ball valve and check valve; the tanker is earthed first with an earthing reel; emergency stop button. About one fill a year.',
  'Dolum':
    'Filling',
  'Dolum hattı':
    'Fill line',
  'Boşaltma noktasından tankın altındaki dolum nozuluna 4" hat.':
    '4" line from the unloading point to the fill nozzle under the tank.',
  'Kondensat tankları':
    'Condensate tanks',
  'Tanklar':
    'Tanks',
  'Üst nozullar':
    'Upper nozzles',
  'Seviye göstergesi ve transmitteri':
    'Level gauge and transmitter',
  'Manyetik seviye göstergesi (turuncu bayrak) ve dalga kılavuzlu radar transmitter; düşük seviye anahtarı besleme pompalarını kavitasyondan korumak için durdurur. Seviye, kondensere ne kadar pentan biriktiğini de gösterir.':
    'Magnetic level gauge (orange flag) and guided-wave radar transmitter; the low-level switch stops the feed pumps to protect them from cavitation. The level also shows how much pentane has accumulated in the condenser.',
  'Kondensat tankı I':
    'Condensate tank I',
  'Nozullar, emniyet ventili, drenaj':
    'Nozzles, relief valve, drain',
  'Üstte: kondensat girişi, takviye girişi, emniyet ventili (yukarı boşaltır), basınç ve sıcaklık; altta: pompa emiş çıkışı ve drenaj vanası.':
    'Top: condensate inlet, make-up inlet, relief valve (discharges upward), pressure and temperature; bottom: pump suction outlet and drain valve.',
  'Eyerler ve kaideler':
    'Saddles and plinths',
  'İki beton kaide üstünde çelik eyer; biri kayar (ısıl genleşme).':
    'Steel saddles on two concrete plinths; one slides (thermal expansion).',
  'Tank gövdesi':
    'Tank shell',
  'Yatay kondensat tankı, Ø1.6 m x 6.0 m, ~12 m³; kondenserden yerçekimiyle akan sıvı pentanı toplar, besleme pompaları buradan emer. Düşük seviyesi pompaların emme basıncını (NPSH) belirler.':
    'Horizontal condensate tank, Ø1.6 m x 6.0 m, ~12 m³; collects the liquid pentane flowing by gravity from the condenser, and the feed pumps draw from it. Its low level sets the pumps\' suction pressure (NPSH).',
  'Sıvı pentan, giriş bölmesi, girdap kırıcı':
    'Liquid pentane, inlet baffle, vortex breaker',
  'Kesitte: sıvı pentan (%50, ~6 m³). Kondensat daldırma borusuyla girer ve bir bölme levhasına çarpar (yüzey çalkalanmaz); çıkışın üstündeki çapraz levhalar girdabı kırar, pompa buhar yutmaz.':
    'Section: liquid pentane (50%, ~6 m³). Condensate enters through a dip pipe and hits a baffle plate (the surface is not churned); cross plates above the outlet break the vortex so the pump does not ingest vapour.',
  'Kondensat tankı II':
    'Condensate tank II',
  'Reküperatör I':
    'Recuperator I',
  'Serpantinler':
    'Coils',
  'Adam delikleri':
    'Manways',
  'Ø3.2 m çelik gövde, iki ucunda kanal geçiş konileri; türbin I egzozu +a ucundan girer, kondensere -a ucundan çıkar. Tam vakuma göre takviye halkaları.':
    'Ø3.2 m steel shell, duct transition cones at both ends; turbine I exhaust enters at the +a end and leaves to the condenser at the -a end. Stiffening rings for full vacuum.',
  'Kanatlı boru serpantinleri':
    'Finned tube coils',
  '4 serpantin x 13 sıra x 25 boru; 1 in boru, 57 mm alüminyum kanat, ~4776 m² kanatlı yüzey. Buhar boruların arasından geçer, sıvı borularda; serpantinler sıvı tarafında seri, buhara karşı akışta.':
    '4 coils x 13 rows x 25 tubes; 1 in tube, 57 mm aluminium fin, ~4776 m² finned surface. Vapour passes between the tubes, liquid in the tubes; the coils are in series on the liquid side, in counterflow to the vapour.',
  'Başlıklar ve geçişler':
    'Headers and crossovers',
  'Her serpantinin iki yanında kutu başlık (tapalı); bir serpantinin çıkışı geçiş borusuyla sonrakinin girişine bağlanır.':
    'Box header (plugged) on both sides of each coil; the outlet of one coil is connected to the inlet of the next by a crossover pipe.',
  'Ölçüm ve emniyet':
    'Instrumentation and relief',
  'Buhar giriş/çıkış sıcaklığı, serpantinler boyunca fark basıncı (kirlenme izlemesi), sıvı giriş/çıkış sıcaklığı; gövdede yangın durumu emniyet ventili.':
    'Vapour inlet/outlet temperature, differential pressure across the coils (fouling monitoring), liquid inlet/outlet temperature; fire-case relief valve on the shell.',
  'İki Ø600 adam deliği, serpantin aralarına bakar; kör flanşlı, mafsallı taşıma kollu.':
    'Two Ø600 manways, looking between the coils; blind flanges, hinged carrying arm.',
  'Buhar girişi ve çıkışı DN1200 (kanal flanşları); sıvı giriş ve çıkışı üstte, ilk ve son serpantinin başlığına iner. Altta drenaj, üstte havalık.':
    'Vapour inlet and outlet DN1200 (channel flanges); liquid inlet and outlet on top, descending to the header of the first and last coil. Drain at the bottom, vent on top.',
  'İki çelik semer: -a ucundaki sabit, türbin tarafındaki teflon altlıkla kayar (egzoz kanalının ısıl uzaması); beton kaideler üstünde.':
    'Two steel saddles: the one at the -a end is fixed, the one on the turbine side slides on a Teflon pad (thermal expansion of the exhaust duct); on concrete plinths.',
  'Sızdırmazlık ve dağıtım levhaları':
    'Sealing and distribution plates',
  'Serpantin yüzü çevresindeki levhalar buharı borulardan geçmeye zorlar; giriş konisinin sonundaki delikli levha buharı yüze yayar.':
    'Plates around the coil face force the vapour through the tubes; a perforated plate at the end of the inlet cone spreads the vapour over the face.',
  'Kanal uçları':
    'Duct ends',
  'Reenjeksiyon pompaları':
    'Reinjection pumps',
  'Pompa grubu':
    'Pump set',
  'Çark':
    'Impeller',
  'Armatürler':
    'Fittings',
  'Kaide ve şase':
    'Plinth and baseplate',
  'Beton kaide üstünde harçlı çelik şase; pompa gövdesi eksen hizasından (centreline) taşınır, motor ayar pullarıyla hizalanır.':
    'Grouted steel baseplate on a concrete plinth; the pump casing is carried from the centreline, the motor is aligned with shims.',
  'Reenjeksiyon pompası A':
    'Reinjection pump A',
  'Rulman yatağı':
    'Bearing housing',
  'Yağ banyolu rulman yatağı: pompa tarafında silindirik, kaplin tarafında çift eğik bilyalı rulman; sabit seviyeli yağdanlık, titreşim ve sıcaklık sensörleri.':
    'Oil-bath bearing housing: cylindrical roller bearing on the pump side, duplex angular-contact ball bearing on the coupling side; constant-level oiler, vibration and temperature sensors.',
  'Pompa gövdesi (salyangoz)':
    'Pump casing (volute)',
  'Tek kademeli, uçtan emişli, eksenden taşınan (API 610 OH2) dupleks paslanmaz gövde; emme DN250 +a ucunda, basma DN200 tepede. ~390 m³/sa, ~143 m.':
    'Single-stage, end-suction, centreline-mounted (API 610 OH2) duplex stainless casing; suction DN250 at the +a end, discharge DN200 on top. ~390 m³/h, ~143 m.',
  'Gövde ve yatak kesiti':
    'Casing and bearing section',
  'Kesitte: salyangozun ve emme kapağının yarısı, çarkın etrafındaki boşluk; rulman yatağının yarısı ve yağ banyosu.':
    'Section: half of the volute and suction cover, the clearance around the impeller; half of the bearing housing and the oil bath.',
  'Sarı saç muhafaza: dönen kaplini kapatır.':
    'Yellow sheet-metal guard: covers the rotating coupling.',
  'Kapalı çark, Ø330 mm, 6 geriye eğik kanat, süper dupleks; 2980 d/dk.':
    'Closed impeller, Ø330 mm, 6 backward-curved vanes, super duplex; 2980 rpm.',
  'Döner grup':
    'Rotating assembly',
  'Elektrik motoru (250 kW)':
    'Electric motor (250 kW)',
  '250 kW, 2 kutuplu, 690 V asenkron motor; MCC\'deki frekans konvertöründen beslenir, debiyi kuyunun aldığına göre ayarlar.':
    '250 kW, 2-pole, 690 V induction motor; fed from the frequency converter in the MCC, adjusts the flow to what the well accepts.',
  'Mekanik salmastra':
    'Mechanical seal',
  'Kartuş tipi mekanik salmastra; basmadan alınan yıkama hattı (API 682 plan 11) salmastra yüzlerini temiz ve soğuk tutar.':
    'Cartridge-type mechanical seal; the flush line taken from the discharge (API 682 plan 11) keeps the seal faces clean and cool.',
  'Mil, rulmanlar ve salmastra yüzleri':
    'Shaft, bearings and seal faces',
  'Paslanmaz mil; iki rulman yatağı, salmastranın döner ve sabit yüzleri; aralıklı (spacer) kaplin.':
    'Stainless shaft; two bearing housings, the rotating and stationary faces of the seal; spacer coupling.',
  'Emme ve basma armatürleri':
    'Suction and discharge fittings',
  'Emmede redüksiyon, sürgülü vana ve sepet filtre (kum ve kabuk parçaları); basmada redüksiyon, çift klapeli çek valf ve sürgülü vana; her iki tarafta manometre.':
    'On suction: reducer, gate valve and basket strainer (sand and scale fragments); on discharge: reducer, dual-plate check valve and gate valve; pressure gauge on both sides.',
  'Reenjeksiyon pompası B':
    'Reinjection pump B',
  'Reenjeksiyon pompası C':
    'Reinjection pump C',
  'Emme ve basma kolektörleri':
    'Suction and discharge headers',
  'Ön ısıtıcılardan gelen brine emme kolektörüyle üç pompaya dağılır; basma kolektörü pompaların üstünden reenjeksiyon hattına iner.':
    'Brine from the preheaters is distributed to the three pumps by the suction header; the discharge header descends above the pumps to the reinjection line.',
  'Kolektörler':
    'Headers',
  'Üretim kuyusu':
    'Production well',
  'Kuyu sahası':
    'Well field',
  'Bodrum':
    'Cellar',
  'Muhafazalar':
    'Casings',
  'Seperatör':
    'Separator',
  'İnhibitör':
    'Inhibitor',
  'Muhafaza başlıkları ve genleşme makarası':
    'Casing heads and expansion spool',
  '21 1/4" 2M başlık 20" muhafazada, 13 5/8" 3M başlık 13 3/8" muhafazada; üstte genleşme makarası: 9 5/8" üretim muhafazası ısınınca içinde uzayabilir. Yan çıkışlar halka (annulus) vanalarıdır.':
    '21 1/4" 2M head on the 20" casing, 13 5/8" 3M head on the 13 3/8" casing; expansion spool on top: the 9 5/8" production casing can lengthen inside it as it heats. The side outlets are annulus valves.',
  'Muhafaza boruları':
    'Casing strings',
  'Kesitte: 20" (~200 m), 13 3/8" (~700 m), 9 5/8" üretim muhafazası (~2000 m) ve aralarındaki çimento; en içte inhibitör kılcalı. Altta 7" yarıklı liner (~2500 m) üretim zonuna iner.':
    'Section: 20" (~200 m), 13 3/8" (~700 m), 9 5/8" production casing (~2000 m) and the cement between them; the inhibitor capillary innermost. At the bottom a 7" slotted liner (~2500 m) descends into the production zone.',
  'Kuyu':
    'Well',
  'Kuyu bodrumu (cellar)':
    'Well cellar',
  'Betonarme bodrum, 2.6 x 2.6 m, 1.8 m derin; muhafaza borularının başları bodrum tabanında, vanalar zemin seviyesinden ulaşılır. Çevresinde korkuluk.':
    'Reinforced concrete cellar, 2.6 x 2.6 m, 1.8 m deep; the casing heads are at the cellar floor, the valves reachable from ground level. Handrail around it.',
  'Akış haçı, kanat vanası ve şok':
    'Flow cross, wing valve and choke',
  'Haçın +a kolu kanat (işletme) vanasına ve açılı şoka gider: kuyunun debisi burada kısılır. -a kolu kuyu öldürme hattı, üstte loglama için tepe vanası. Kuyu başı basınç ve sıcaklık ölçümü haçta.':
    'The +a arm of the cross goes to the wing (production) valve and the angled choke: the well\'s flow is throttled here. The -a arm is the well kill line, with a top valve above for logging. Wellhead pressure and temperature measurement on the cross.',
  'Sürgü ve mil':
    'Gate and stem',
  'Gövde içindeki paralel sürgü ve yükselen mil (açık konumda).':
    'Parallel gate inside the body and rising stem (open position).',
  'Ana vana (11")':
    'Master valve (11")',
  'Kuyuyu kapatan ana sürgülü vana; kuyu ömrü boyunca açık durur, işletmede kanat vanası kullanılır.':
    'Main gate valve that shuts the well; stays open for the well\'s life, the wing valve is used in operation.',
  'Tepe vanası ve kapak':
    'Top valve and cap',
  'Loglama ve kuyu içi ölçüm için tepe (swab) vanası; kapaktaki salmastra, inhibitör kılcal hattını (1/4") kuyuya sızdırmadan sokar.':
    'Top (swab) valve for logging and downhole measurement; the seal in the cap lets the inhibitor capillary line (1/4") enter the well without leaking.',
  'Giriş elemanı, girdap kırıcı ve damla tutucu':
    'Inlet element, vortex breaker and demister',
  'İçeride: girişteki teğetsel kılavuz akışı döndürür; dipte girdap kırıcı, tepede tel örgü damla tutucu buhardan brine damlalarını ayırır.':
    'Inside: the tangential guide at the inlet spins the flow; vortex breaker at the bottom, wire-mesh demister at the top separates brine droplets from the vapour.',
  'Ayaklar':
    'Legs',
  'Dört boru ayak, beton kaideler üstünde.':
    'Four pipe legs on concrete plinths.',
  'Nozullar ve kontrol vanaları':
    'Nozzles and control valves',
  'Teğetsel iki fazlı giriş; dipte brine çıkışı ve seviye kontrol vanası, tepede buhar çıkışı ve basınç kontrol vanası; seviye köprüsü ve emniyet ventili.':
    'Tangential two-phase inlet; brine outlet and level control valve at the bottom, vapour outlet and pressure control valve at the top; level bridge and relief valve.',
  'Emniyet ventili ve buhar nozuluna erişim; kafesli merdiven.':
    'Access to the relief valve and vapour nozzle; caged ladder.',
  'Seperatör gövdesi':
    'Separator shell',
  'Dikey seperatör, Ø2.0 m: iki fazlı akış teğetsel girişte döner, brine dibe çöker ve tesise gider; buhar ve CO2 tepeden çıkar. Kuyu başı basıncı (7-9 bar) burada tutulur.':
    'Vertical separator, Ø2.0 m: the two-phase flow spins at the tangential inlet, the brine settles to the bottom and goes to the plant; steam and CO2 leave from the top. Wellhead pressure (7-9 bar) is held here.',
  'Tahliye susturucusu':
    'Vent silencer',
  'Beton gövdeli, taş dolgulu susturucu: devreye alma, kuyu testi ve arıza anında seperatör buharı buraya boşaltılır.':
    'Concrete-shell silencer with stone fill: separator steam is discharged here during commissioning, well testing and upsets.',
  'Susturucu':
    'Silencer',
  'İnhibitör dozaj ünitesi':
    'Inhibitor dosing unit',
  'Kimyasal tankı (taşma havuzlu) ve dozaj pompası; inhibitör kılcal hattan kuyu içine, flaş derinliğinin altına basılır (~1,2 L/sa).':
    'Chemical tank (with overflow bund) and dosing pump; inhibitor is pumped down the capillary into the well, below the flash depth (~1.2 L/h).',
  'İnhibitör ünitesi':
    'Inhibitor unit',
  'Saha panosu (RTU)':
    'Field panel (RTU)',
  'Kuyu başı basınç/sıcaklık, seperatör seviye/basınç ve inhibitör debisi buradan kontrol odasına gider; anten direği.':
    'Wellhead pressure/temperature, separator level/pressure and inhibitor flow go from here to the control room; antenna mast.',
  'Saha panosu':
    'Field panel',
  'Pad hatları':
    'Pad lines',
  'Kuyudan seperatöre iki fazlı akış hattı, seperatörden tesise brine hattı, buhar hattı ve inhibitör kılcalı.':
    'Two-phase flow line from the well to the separator, brine line from the separator to the plant, steam line and inhibitor capillary.',
  'Süreç ekipmanı':
    'Process equipment',
  'Sahada gör':
    'Show on the site',
  'Ekipman yükleniyor…':
    'Loading the equipment…',
  'Rezervuardaki brine\'ı yüzeye getiren üretim kuyusu: kuyu başı vanaları, bodrum, muhafaza boruları ve seperatör. Üç kuyu aynı düzende; model Kuyu 1\'i gösterir.':
    'The production well bringing the brine up from the reservoir: wellhead valves, cellar, casings and separator. The three wells share this layout; the model shows Well 1.',
  'Brine\'ın ısısını n-pentana veren eşanjörler: her kademede bir buharlaştırıcı ve ön ısıtıcılar. Brine buharlaştırıcılardan sonra ön ısıtıcılardan geçip reenjeksiyona gider.':
    'The heat exchangers passing the brine\'s heat to the n-pentane: a vaporizer and preheaters on each level. The brine runs through the vaporizers, then the preheaters, and on to reinjection.',
  'Türbin I egzozunun kalan ısısını kondensere giden buhardan alıp eşanjörlere dönen sıvı pentana veren reküperatör.':
    'The recuperator: it takes the heat left in turbine I\'s exhaust vapour on its way to the condenser and gives it to the liquid pentane going back to the exchangers.',
  'Kademe II\'nin hava soğutmalı kondenseri: türbin egzozu eğik boru demetlerinde yoğuşur, altındaki fanlar dış havayı demetlerden geçirir. Fanlar ölçülen fan hızıyla döner.':
    'The air-cooled condenser of level II: the turbine exhaust condenses in the sloped tube bundles while the fans below draw outside air through them. The fans turn at the measured fan speed.',
  'Kondenserlerden gelen sıvı pentanın toplandığı iki tank; besleme pompaları emişini buradan alır. Tank II açık kesitlidir.':
    'The two tanks collecting the liquid pentane from the condensers; the feed pumps take their suction here. Tank II is shown cut open.',
  'Sıvı pentanı kademe basıncına çıkaran dikey çok kademeli (can tipi) besleme pompaları; her kademenin çalışan pompası gösterilir.':
    'The vertical multistage (can type) feed pumps raising the liquid pentane to the level pressure; the running pump of each level is shown.',
  'Çevrimde biriken yoğuşmayan gazların atıldığı tahliye: buharlaştırıcı II üstündeki kap, kontrol vanası ve boru ucu.':
    'The vent for the non-condensable gases that build up in the cycle: the pot on top of vaporizer II, the control valve and the pipe end.',
  'Çevrimin akışkanını saklayan ve eksilen pentanı tamamlayan depo; tanker dolum noktası ve yangın sistemiyle.':
    'The store holding the cycle\'s working fluid and making up lost pentane, with the tanker unloading point and the fire system.',
  'Eşanjörlerden çıkan soğumuş brine\'ı reenjeksiyon kuyularına basan üç santrifüj pompa.':
    'The three centrifugal pumps sending the cooled brine from the exchangers to the reinjection wells.',
  // The auxiliary yard (equipment.ts, auxiliaries.glb).
  'Yardımcı saha':
    'Auxiliary yard',
  'Yangın suyu':
    'Fire water',
  'Yangın pompaları':
    'Fire pumps',
  'Elektrik binası':
    'Electrical building',
  'Dizel jeneratör':
    'Diesel generator',
  'Pentan geri kazanım':
    'Pentane recovery',
  'Merdiven, çatı korkuluğu, seviye göstergesi':
    'Ladder, roof railing, level gauge',
  'Kafesli merdiven ve çatı kenarı korkuluğu; şamandıralı seviye göstergesi panosu.':
    'Caged ladder and roof-edge railing; float level gauge board.',
  'Halka temel':
    'Ring foundation',
  'Betonarme halka temel ve kumlu dolgu; tank tabanı bunun üstüne kaynaklı.':
    'Reinforced concrete ring foundation with sand fill; the tank bottom is welded on top.',
  'Tank gövdesi ve çatı':
    'Tank shell and roof',
  'Kaynaklı çelik tank, Ø10 x 8 m, ~628 m³ yangın suyu; konik çatı, havalandırma, taşma borusu.':
    'Welded steel tank, Ø10 x 8 m, ~628 m³ of fire water; cone roof, vent, overflow pipe.',
  'Kesit: su':
    'Section: water',
  'Kesitte: tankın uzak yarısı ve su (%85 dolu).':
    'In the section: the tank\'s far half and the water (85% full).',
  'Dizel egzozu ve yakıt':
    'Diesel exhaust and fuel',
  'Çatıdan çıkan egzoz susturucusu; dışarıda yakıt doldurma ağzı.':
    'The exhaust silencer through the roof; the fuel fill point outside.',
  'Dizel':
    'Diesel',
  'Pompa binası':
    'Pump house',
  'Çelik kaplı pompa odası: kapı, havalandırma panjurları, çatıdan dizel egzozu.':
    'Steel-clad pump room: door, ventilation louvres, diesel exhaust through the roof.',
  'Bina':
    'Building',
  'Dizel yangın pompası (~230 kW motor, yatay ayrık gövdeli pompa) ve basıncı tutan elektrikli jokey pompası; kumanda panoları; günlük yakıt tankı.':
    'The diesel fire pump (~230 kW engine, horizontal split-case pump) and the electric jockey pump holding the pressure; control panels; day fuel tank.',
  'Beton döşeme.':
    'Concrete slab.',
  'Tank emişi ve ring hattı':
    'Tank suction and ring main',
  'Tanktan pompa binasına emiş hattı (sürgülü vana); pompa çıkışı toprak altındaki yangın ring hattına iner.':
    'The suction line from the tank to the pump house (gate valve); the pump discharge goes down to the buried fire ring main.',
  'Boru':
    'Pipe',
  'Merdivenler ve sahanlıklar':
    'Stairs and landings',
  'Kapılara basamak ve korkuluklu sahanlık.':
    'Steps and railed landings at the doors.',
  'Çelik kaplı elektrik binası: MCC, fan ve pompa sürücüleri, AG pano, UPS ve aküler; FM-200 gazlı söndürme; klimalar.':
    'Steel-clad electrical building: MCC, fan and pump drives, LV switchboard, UPS and batteries; FM-200 gas suppression; air conditioning.',
  'Klima dış üniteleri':
    'Air-conditioning outdoor units',
  'Pano odasını soğutan split klimaların dış üniteleri.':
    'The outdoor units of the split air conditioners cooling the switch room.',
  'MCC, sürücüler, AG pano, UPS':
    'MCC, drives, LV switchboard, UPS',
  'Kesitte: motor kontrol merkezi, kondenser fanlarının ve pompaların hız sürücüleri, AG dağıtım panosu, UPS ve akü rafı, FM-200 tüpleri.':
    'In the section: the motor control centre, the speed drives of the condenser fans and pumps, the LV distribution board, the UPS and battery rack, the FM-200 cylinders.',
  'Kaide ve kablo bodrumu':
    'Plinth and cable basement',
  'Yükseltilmiş döşeme: kablolar alttan, kablo kanallarından girer.':
    'Raised floor: the cables come in from below through the cable trenches.',
  'Kablo kanalları':
    'Cable trenches',
  'Türbin-jeneratör ve sahaya giden kablo kanalları, beton kapaklı.':
    'Cable trenches to the turbine-generator and the site, with concrete covers.',
  'İç ihtiyaç trafosu':
    'Auxiliary transformer',
  'Yağ havuzu':
    'Oil pit',
  'Trafo altında çakıllı yağ toplama havuzu ve kenar seti.':
    'The gravel-filled oil collection pit and kerb under the transformer.',
  '2,5 MVA, 13,8/0,69 kV yağlı trafo: jeneratör barasından santralin fan, pompa ve yardımcılarını besler.':
    '2.5 MVA, 13.8/0.69 kV oil-filled transformer: it feeds the plant\'s fans, pumps and auxiliaries from the generator bus.',
  'Kaide ve yakıt tankı':
    'Plinth and fuel tank',
  'Beton kaide; konteynerin altında çift cidarlı ana yakıt tankı.':
    'Concrete plinth; the double-walled main fuel tank under the container.',
  'Ses yalıtımlı konteyner':
    'Soundproof container',
  '~500 kW acil durum dizel jeneratörü, ses yalıtımlı konteynerde: şebeke kesilince türbin yağlama, kontrol ve aydınlatmayı besler, santrali güvenle durdurur.':
    'A ~500 kW emergency diesel generator in a soundproof container: when the grid is lost it feeds the turbine lube oil, controls and lighting and brings the plant to a safe stop.',
  'Konteyner':
    'Container',
  'Egzoz susturucusu':
    'Exhaust silencer',
  'Konteyner üstünde yağmur kapaklı egzoz susturucusu.':
    'The exhaust silencer with a rain cap on top of the container.',
  'Motor ve alternatör':
    'Engine and alternator',
  'Kesitte: dizel motor, alternatör ve radyatör ortak şasede.':
    'In the section: the diesel engine, alternator and radiator on a common skid.',
  'Sundurma':
    'Shelter',
  'Beton döşeme, çelik dikmeler ve hafif çatı.':
    'Concrete slab, steel posts and a light roof.',
  'Vidalı kompresörler':
    'Screw compressors',
  'İki paket vidalı kompresör (biri çalışır biri yedek): vanaların aktüatörleri ve kontrol için kuru, yağsız hava.':
    'Two packaged screw compressors (one running, one standby): dry, oil-free air for the valve actuators and controls.',
  'Kurutucu ve hava tankı':
    'Dryer and air receiver',
  'İki kuleli adsorpsiyonlu kurutucu (biri kurutur, öbürü rejenere olur), filtreler ve 2 m³ dikey hava tankı; emniyet ventili.':
    'A twin-tower adsorption dryer (one dries while the other regenerates), filters and a 2 m³ vertical air receiver; relief valve.',
  'Kurutucu':
    'Dryer',
  'Hava hattı':
    'Air line',
  'Kompresörlerden tanka, tanktan kablo-boru kanalına inen hava hattı.':
    'The air line from the compressors to the receiver and from the receiver down into the cable and pipe trench.',
  'Azot tüpleri':
    'Nitrogen cylinders',
  'Süpürme için 12 azot tüpü, ortak manifold ve regülatör; kafesli raf.':
    '12 nitrogen cylinders for purging, a common manifold and regulator; caged rack.',
  'Azot':
    'Nitrogen',
  'Vakum skidi':
    'Vacuum skid',
  'Bakımda açılacak bölüm önce depoya boşaltılır; kalan pentan buharını vakum pompası çeker, ayırıcı ve soğutucu yoğuşturup depoya döndürür, aktif karbon kalanı tutar (%95\'ten fazla). Ardından bölüm azotla %20 LEL altına süpürülür.':
    'A section to be opened for maintenance is first drained to the store; the vacuum pump draws off the remaining pentane vapour, the separator and cooler condense it back to the store and activated carbon holds the rest (over 95%). The section is then purged with nitrogen to below 20% LEL.',
  'Skid':
    'Skid',
  'Yangın hidrantları':
    'Fire hydrants',
  'Toprak altındaki ring hattına bağlı sütun hidrantlar; her birinde iki hortum ağzı.':
    'Pillar hydrants on the buried ring main, each with two hose outlets.',
  'Hidrant':
    'Hydrant',
  'Güney çit boyundaki yardımcı saha: yangın suyu tankı, pompa binası ve hidrantlar; elektrik binası, iç ihtiyaç trafosu ve dizel jeneratör; basınçlı hava kompresörleri ve pentan deposunun yanındaki buhar geri kazanım ünitesi.':
    'The auxiliary yard along the south fence: the fire water tank, pump house and hydrants; the electrical building, auxiliary transformer and diesel generator; the compressed-air compressors and the vapour recovery unit beside the pentane store.',
  // The ORC cycle (cycle.ts, cycle.glb).
  'Brine kolektörü':
    'Brine header',
  'Ön ısıtıcılar':
    'Preheaters',
  'Reküperatör II':
    'Recuperator II',
  'Kondenser I':
    'Condenser I',
  'Tüm çevrim':
    'The whole cycle',
  'Etkileşimli 3B ORC çevrimi':
    'Interactive 3D ORC cycle',
  'Sıcak brine':
    'Hot brine',
  'Soğumuş brine':
    'Cooled brine',
  'Pentan buharı':
    'Pentane vapour',
  'Sıvı pentan':
    'Liquid pentane',
  'ORC çevrimi':
    'ORC cycle',
  'ORC çevriminin 3B modeli açılamadı. Ölçümler sağdaki listede.':
    'The ORC cycle\'s 3D model could not be opened. The readings are in the list on the right.',
  'Akış hızı ölçülen debiyle orantılıdır; yerleşim sahadaki gerçek düzen değil, akış sırasıdır.':
    'The flow\'s pace follows the measured flow rate; the layout is the flow order, not the real arrangement on site.',
  'Mis-1 iki kademeli ikili çevrimi: brine iki buharlaştırıcı ve ön ısıtıcılardan geçip reenjekte edilir; her kademenin pentanı kendi türbin, reküperatör ve hava soğutmalı kondenserinden döner. Ekipman temsilîdir.':
    'Mis-1\'s two-level binary cycle: the brine passes both vaporizers and the preheaters and is reinjected; each level\'s pentane returns through its own turbine, recuperator and air-cooled condenser. The equipment is representative.',
  // The pipe rack and turbine canopy (equipment.ts, steelwork.glb).
  'Boru rafı ve sundurma':
    'Pipe rack and canopy',
  'Boru rafı':
    'Pipe rack',
  'Sabitleme açıklığı':
    'Anchor bay',
  'Gezer vinç':
    'Overhead crane',
  'Portal çerçeveler':
    'Portal frames',
  'Her 8 m\'de bir portal: HEB300 dikmeler, boru seviyesi kirişi, kablo tavası kirişi, köşe dikmeleri.':
    'A portal every 8 m: HEB300 posts, the pipe-level beam, the cable-tray beam, knee braces.',
  'Çelik':
    'Steel',
  'Kaideler ve ankrajlar':
    'Plinths and anchors',
  'Her dikme altında beton kaide, taban plakası, ankraj civataları.':
    'A concrete plinth, base plate and anchor bolts under every post.',
  'Boyuna bağlantılar ve çaprazlar':
    'Longitudinal ties and bracing',
  'Portalları boyuna bağlayan kirişler; sabitleme açıklıklarında düşey ve yatay çaprazlar boruların sabitleme ve sürtünme yüklerini taşır.':
    'Beams tying the portals lengthwise; in the anchor bays vertical and horizontal bracing carries the pipes\' anchor and friction loads.',
  'İki 600 mm merdiven tipi kablo tavası: elektrik binasından kondenser fanlarına, pompalara ve türbin-jeneratöre giden güç ve kumanda kabloları.':
    'Two 600 mm ladder cable trays: the power and control cables from the electrical building to the condenser fans, the pumps and the turbine-generator.',
  'Kablo':
    'Cable',
  'Örnek hatlar':
    'Sample lines',
  'Rafta yatan pentan buhar, sıvı ve takviye hatları (örnek).':
    'The pentane vapour, liquid and make-up lines lying on the rack (a sample).',
  'Boru kılavuzları':
    'Pipe guides',
  'Her portal kirişinde borunun iki yanında kılavuz köşebentleri: boru boyuna kayar, yana kaçmaz.':
    'Guide angles either side of the pipe on every portal beam: the pipe slides lengthwise but cannot move sideways.',
  'Destek':
    'Support',
  'Rüzgar çaprazları ve aşıklar':
    'Wind bracing and purlins',
  'Uç açıklıklarda çatı ve yan düzlem çaprazları; kirişlerin üstünde aşıklar.':
    'Roof and side bracing in the end bays; purlins over the rafters.',
  'Türbin sundurması':
    'Turbine canopy',
  'Kaideler':
    'Plinths',
  'Kolon kaideleri, taban plakaları, ankrajlar.':
    'Column plinths, base plates, anchors.',
  '6 portal çerçeve, 6 m arayla: HEB400 kolonlar, IPE500 kirişler, saçak köşelerinde guseler; kolonlarda vinç yolu konsolları.':
    '6 portal frames, 6 m apart: HEB400 columns, IPE500 rafters, haunches at the eaves; crane runway brackets on the columns.',
  'Aydınlatma ve merdiven':
    'Lighting and ladder',
  'Kirişlere asılı projektörler; vinç yoluna kafesli bakım merdiveni.':
    'Floodlights hung from the rafters; a caged maintenance ladder up to the crane runway.',
  'Çatı örtüsü':
    'Roof cladding',
  'Trapez sac çatı, mahya başlığı, saçak olukları ve iniş boruları; yanlar açık.':
    'Trapezoidal sheet roof, ridge cap, eaves gutters and downpipes; the sides are open.',
  'Çatı':
    'Roof',
  'Vinç yolu':
    'Crane runway',
  'Konsollar üstünde vinç yolu kirişleri ve raylar.':
    'The runway girders and rails on the brackets.',
  'Vinç':
    'Crane',
  'Gezer köprü vinç':
    'Overhead travelling crane',
  'Çift kirişli gezer köprü vinç (~20 t): türbin ve jeneratör revizyonda bununla sökülür; yürüyüş arabası, kanca bloğu, sarkıt kumanda.':
    'A double-girder overhead travelling crane (~20 t): the turbines and generator are lifted out with it at overhaul; trolley, hook block, pendant control.',
  'Boru rafı ve türbin sundurması: sahadaki boruları ve kablo tavalarını taşıyan çelik raf ile türbin-jeneratörün üstündeki açık yanlı sundurma ve gezer köprü vinci.':
    'The pipe rack and turbine canopy: the steel rack carrying the site\'s pipes and cable trays, and the open-sided canopy over the turbine-generator with its overhead crane.',
  // The sections of the ORC cycle and the set (cycle.ts, machine.ts).
  'Çevrim yatay kesilmiş: kapların, türbinlerin ve boruların içi görünür':
    'The cycle cut horizontally: the inside of the vessels, turbines and pipes in view',
  'Çevrim bütün':
    'The cycle whole',
  'Kaplar ve türbin gövdeleri açık: içleri yerinde; borular ve akış bütün':
    'The vessels and turbine casings open: their insides in place; the pipes and the flow whole',
  'Gövdeler açık: kademeler, yataklar, rotor ve stator yerinde, bütün':
    'The casings open: the stages, bearings, rotor and stator in place, whole',
}
