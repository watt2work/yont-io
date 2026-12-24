// Vite replaces this constant at build time. No URL or storage preference can switch editions.
export const demoBuild: boolean = import.meta.env.YONT_DEMO
export const repository = 'https://github.com/watt2work/yont-io'
export const installationGuide = (lang: string) =>
  lang === 'tr' ? repository + '/blob/main/README.tr.md' : repository + '#get-started'
