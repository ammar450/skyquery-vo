import { defineConfig, devices } from '@playwright/test'

/**
 * e2e/explore.spec.ts  — deterministic full stack: real frontend, FastAPI and PyVO, with a
 *                        SYNTHETIC TAP service (scripts/e2e_backend.py) instead of a real one.
 * e2e/live.spec.ts     — opt-in (E2E_LIVE=1): real FastAPI backend + real ESA Gaia TAP service.
 */
const live = process.env.E2E_LIVE === '1'

export default defineConfig({
  testDir: './e2e',
  timeout: live ? 240_000 : 30_000,
  fullyParallel: false,
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: live ? 'http://127.0.0.1:5173' : 'http://127.0.0.1:5174',
    trace: 'retain-on-failure',
    viewport: { width: 1440, height: 900 },
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 } } }],
  webServer: live
    ? [{ command: 'npx vite --host 127.0.0.1 --port 5173 --strictPort', url: 'http://127.0.0.1:5173', reuseExistingServer: true }]
    : [
        {
          command: `${process.env.PYTHON ?? (process.platform === 'win32' ? '..\\.venv\\Scripts\\python.exe' : '../.venv/bin/python')} ../scripts/e2e_backend.py --port 8001`,
          url: 'http://127.0.0.1:8001/health',
          reuseExistingServer: false,
          timeout: 60_000,
        },
        {
          // production build served by vite preview (avoids clashing with a running dev server)
          command: 'npx vite build --logLevel error && npx vite preview --host 127.0.0.1 --port 5174 --strictPort',
          url: 'http://127.0.0.1:5174',
          timeout: 120_000,
          env: { SKYQUERY_API_URL: 'http://127.0.0.1:8001' },
          reuseExistingServer: false,
          timeout: 60_000,
        },
      ],
})
