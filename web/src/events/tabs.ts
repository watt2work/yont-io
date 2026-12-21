import { Activity, Bell, Download, Mail, ScrollText, Table2 } from 'lucide-vue-next'

export const tabs = [
  ['events', 'Events', 'Events', Bell],
  ['summary', 'Summary table', 'Özet tablo', Table2],
  ['export', 'Export', 'Dışa aktar', Download],
  ['reports', 'Scheduled reports', 'Zamanlanmış raporlar', Mail],
  ['log', 'Watch log', 'İzleme günlüğü', ScrollText],
  ['hydro-models', 'Model shadow monitoring', 'Model gölge izleme', Activity],
  ['cfb-models', 'CFB model monitoring', 'CFB model izleme', Activity],
] as const
export type Tab = (typeof tabs)[number][0]
