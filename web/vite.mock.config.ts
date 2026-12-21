// Development only: the portal on the in-memory API contract mock (no backend needed).
//   npx vite --config vite.mock.config.ts --port 5391
// Never used by `vite build`, so the mock cannot reach the production bundle.
import { defineConfig, mergeConfig } from 'vite'
import base from './vite.config'
import { contractMock } from './dev-mock/contract-mock'

export default mergeConfig(base, defineConfig({ plugins: [contractMock()] }))
